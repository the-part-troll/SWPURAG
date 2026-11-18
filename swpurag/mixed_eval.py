"""Observe default ask inputs and evidence while replaying the frozen mixed questions."""

import argparse
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
import json
import os
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

from . import answer
from .__main__ import main as cli_main
from .qa_eval import (
    DB, SHANGHAI, citation_checks, corpus_digest, indexed_samples, qa_archive, read_json, support_stages,
)
from .library_update_eval import apply_t01_rubric
from .routing_eval import read_only_store


def cases(collections):
    if collections:
        return read_json(Path("samples/ql06-acceptance.json")) + read_json(Path("samples/ql06-classification-acceptance.json"))
    questions = read_json(Path("samples/qa-independent/mixed.json")) + read_json(Path("samples/qm-boundary-acceptance.json"))
    h07 = next(row for row in read_json(Path("samples/hybrid-admissions.json")) if row["id"] == "H07")
    questions.append(dict(id=h07["id"], question=h07["question"], expected_status="insufficient",
                          required_claims=[dict(evidence=group["alternatives"]) for group in h07["required"]]))
    return questions


def trace_case(store, case, archive):
    trace = {}
    evidence, routes, scopes = answer.prepare_retrieval(store, case["question"], "scoped", 5, trace=trace)
    refs = [(i, spec) for i, claim in enumerate(case["required_claims"], 1) for spec in claim["evidence"]]
    # 本轮要求复试日期缺口也须提供查询指引的正式引文。
    if "复试" in case["question"] and case["expected_status"] == "insufficient":
        spec = {"sample": "masters-admissions-charter-2027", "paragraph": 86}
        if spec not in [evidence for _, evidence in refs]:
            refs.append((None, spec))
    checks = support_stages(refs, list(store.current_chunks()), indexed_samples(archive), trace, evidence)
    return dict(id=case["id"], question=case["question"], evidence=evidence, routes=routes, scopes=scopes,
                trace=trace, support_stages=checks)


def ask_case(case, archive):
    inputs = []
    actual_request = answer.request_model

    def observe(question, evidence, prompt, subquestions=(), query_scope=None):
        # 只记录真实请求，不替换问句、路由、证据或模型响应。
        record = dict(question=question, evidence=evidence, prompt=prompt,
                      subquestions=subquestions, query_scope=query_scope)
        inputs.append(record)
        try:
            model, response = actual_request(question, evidence, prompt, subquestions, query_scope)
        except answer.AnswerError as error:
            record["error"] = str(error)
            raise
        record["model"] = model
        record["response_before_validation"] = json.loads(json.dumps(response, ensure_ascii=False))
        return model, response

    output = StringIO()
    start = perf_counter()
    with (patch.object(sys, "argv", ["swpurag", "ask", case["question"], "--json"]),
          patch.object(answer, "request_model", side_effect=observe), redirect_stdout(output)):
        returncode = cli_main()
    elapsed_ms = round((perf_counter() - start) * 1000, 3)
    result = json.loads(output.getvalue())
    return dict(id=case["id"], question=case["question"], returncode=returncode, elapsed_ms=elapsed_ms,
                result=result, model_inputs=inputs, citation_checks=citation_checks(result, archive))


def score_regression(results, reference, output):
    rows = [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines()]
    prior = {row["id"]: row for row in (
        json.loads(line) for line in reference.read_text(encoding="utf-8").splitlines())}
    if len(rows) != len(prior) or len(rows) != 110 or {row["id"] for row in rows} != prior.keys():
        raise ValueError("Expected the same 110 frozen regression questions")
    updated = []
    changed = []
    for row in rows:
        old = prior[row["id"]]
        if row["id"] == "T01":
            row = apply_t01_rubric(row, read_json(Path("samples/library-update/t01-rubric.json")))
        if (row["question"] != old["question"] or row["expected_status"] != old["expected_status"]
                or not row["archived_top5_verified"] or len(row["top5"]) > 5):
            raise ValueError(f"Question, archive or budget differs for {row['id']}")
        if len(row["required_group_ranks"]) != len(old["required_group_ranks"]):
            raise ValueError(f"Required evidence labels differ for {row['id']}")
        if any(before and not after for before, after in zip(old["required_group_ranks"], row["required_group_ranks"])):
            raise ValueError(f"New required evidence miss for {row['id']}")
        if (row["wrong_scope_ranks"] or row["retrieval_status"] != old["retrieval_status"]
                or row["topic_statuses"] != old["topic_statuses"]):
            raise ValueError(f"New scope or state regression for {row['id']}")
        if row["top5"] != old["top5"]:
            changed.append(row["id"])
        updated.append(row)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        for row in updated:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = dict(records=len(updated), necessary_complete=sum(row["all_required"] is True for row in updated),
                   necessary_scored=sum(row["all_required"] is not None for row in updated),
                   new_required_misses=[], wrong_scope_hits=0, changed_evidence=changed,
                   previous_reference=str(reference))
    with output.with_suffix(".summary.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("retrieve", "ask", "regression"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--collections", action="store_true")
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--results", type=Path)
    parser.add_argument("--reference", type=Path, default=Path("reports/ql06-classification-regression-110-scored.jsonl"))
    args = parser.parse_args()
    if args.action == "regression":
        if args.results is None:
            parser.error("--results is required for regression scoring")
        score_regression(args.results, args.reference, args.output)
        return
    archive = qa_archive()
    questions = cases(args.collections)
    if args.only:
        questions = [case for case in questions if case["id"] in args.only]
        if {case["id"] for case in questions} != set(args.only):
            parser.error("Unknown case ID")
    if args.action == "ask":
        os.environ["SWPURAG_MODEL"] = "deepseek-flash"
    digest = corpus_digest()
    with read_only_store(DB) as store, args.output.open("x", encoding="utf-8", newline="\n") as output:
        for case in questions:
            recorded_at = datetime.now(SHANGHAI).isoformat(timespec="seconds")
            row = ask_case(case, archive) if args.action == "ask" else trace_case(store, case, archive)
            row["recorded_at"] = recorded_at
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            print(row["id"], row.get("result", {}).get("status", list(row.get("routes", {}))), flush=True)
    if digest != corpus_digest():
        raise ValueError("The default database changed during evaluation")


if __name__ == "__main__":
    main()
