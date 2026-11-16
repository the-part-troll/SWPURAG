"""Freeze independent QA labels and keep the first response from the default CLI."""

import argparse
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

from .answer import answer_question, evidence_with_context, normalize_quote, prepare_retrieval
from .discover import CURRENT_MANIFESTS
from .evaluate import ArchiveCheck, read_json
from .hybrid_eval import locate
from .routing_eval import read_only_store


SUITE = Path("samples/qa-independent")
DB = Path("data/corpus.sqlite3")
SETS = {"admissions": "QA", "library": "QL", "school-calendar": "QC", "mixed": "QM"}
MODEL = "deepseek-flash"
SHANGHAI = timezone(timedelta(hours=8))


def qa_archive():
    return ArchiveCheck(Path("data"), extra_manifests=[(path, path.with_name("captures.json"))
                                                        for path in CURRENT_MANIFESTS[1:]])


def indexed_samples(archive):
    return {row["id"]: row["url"] for row in archive.samples.values()}


def corpus_digest():
    return sha256(DB.read_bytes()).hexdigest()


def load_questions(directory):
    questions, digests = [], {}
    for name, prefix in SETS.items():
        path = directory / (name + ".json")
        raw = path.read_bytes().replace(b"\r\n", b"\n")
        digests[path.name] = sha256(raw).hexdigest()
        rows = read_json(path)
        if [row["id"] for row in rows] != [f"{prefix}{i:02}" for i in range(1, 7)]:
            raise ValueError(f"Expected six ordered {prefix} questions in {path}")
        questions.extend(rows)
    if len({row["question"] for row in questions}) != len(questions):
        raise ValueError("Questions must be distinct")
    return questions, digests


def load_freeze(directory):
    questions, hashes = load_questions(directory)
    record = read_json(directory / "freeze.json")
    if record["sha256_lf"] != hashes or record["corpus_sha256"] != corpus_digest():
        raise ValueError("A frozen question file or the default corpus has changed")
    return questions, record


def resolve_evidence(spec, rows, samples):
    matches = [row for row in rows if locate(row, spec, samples)]
    if len(matches) != 1:
        raise ValueError(f"Expected a unique current source span for {spec}, got {len(matches)}")
    return matches[0]


def freeze(directory, as_of):
    questions, hashes = load_questions(directory)
    archive = qa_archive()
    samples = indexed_samples(archive)
    with read_only_store(DB) as store:
        stats = store.stats()
        if (stats["documents"], stats["chunks"], stats["attempts"]) != (19, 828, 34):
            raise ValueError("This suite was designed for the 19-document default corpus")
        rows = list(store.current_chunks())
    for question in questions:
        expected = question["expected_status"]
        if expected not in {"answered", "insufficient", "clarify"}:
            raise ValueError(f"Unsupported expected status for {question['id']}")
        if (expected == "answered") != (not question["required_gap"]):
            raise ValueError(f"Question {question['id']} must mark required non-answer behavior")
        if expected == "answered" and not question["required_claims"]:
            raise ValueError(f"No required claim for {question['id']}")
        for claim in question["required_claims"]:
            if not claim["evidence"]:
                raise ValueError(f"Required claim is missing archived evidence for {question['id']}")
            for locator in claim["evidence"]:
                if not archive.verify(resolve_evidence(locator, rows, samples)):
                    raise ValueError(f"Cannot verify {question['id']} support {locator}")
    record = {"basis_date": as_of.isoformat(), "timezone": "Asia/Shanghai", "questions": len(questions),
              "corpus_sha256": corpus_digest(), "corpus": stats, "sha256_lf": hashes}
    with (directory / "freeze.json").open("x", encoding="utf-8", newline="\n") as output:
        json.dump(record, output, ensure_ascii=False, indent=2)
        output.write("\n")
    return record


def citation_checks(result, archive):
    evidence = {row["id"]: row for row in result["evidence"]}
    checks = []
    for i, claim in enumerate(result["claims"], 1):
        for citation in claim["citations"]:
            row = evidence.get(citation["id"])
            checks.append({"claim": i, "id": citation["id"],
                           "archive_verified": row is not None and archive.verify(row),
                           "quote_verified": row is not None and normalize_quote(citation["quote"])
                           in normalize_quote(row["text"])})
    return checks


def first_response(question, archive):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", SWPURAG_MODEL=MODEL)
    start = perf_counter()
    args = [sys.executable, "-B", "-m", "swpurag", "ask", question, "--json"]
    try:
        proc = subprocess.run(args, encoding="utf-8", capture_output=True, env=env, timeout=180)
    except subprocess.TimeoutExpired as error:
        # 超时也保留首次结果和已收到的输出，继续测下一题。
        return {"elapsed_ms": round((perf_counter() - start) * 1000, 3), "error": "timeout",
                "stdout": (error.stdout or b"").decode("utf-8", "replace"),
                "stderr": (error.stderr or b"").decode("utf-8", "replace"), "result": None}
    elapsed = round((perf_counter() - start) * 1000, 3)
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"elapsed_ms": elapsed, "returncode": proc.returncode, "error": "invalid_cli_json",
                "stdout": proc.stdout, "stderr": proc.stderr, "result": None}
    return {"elapsed_ms": elapsed, "returncode": proc.returncode, "stderr": proc.stderr,
            "result": result, "citation_checks": citation_checks(result, archive)}


def run(directory, output):
    questions, frozen = load_freeze(directory)
    archive = qa_archive()
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        for question in questions:
            started = datetime.now(SHANGHAI).isoformat(timespec="seconds")
            entry = first_response(question["question"], archive)
            row = dict(id=question["id"], question=question["question"], started_at=started,
                       basis_date=frozen["basis_date"], requested_model=MODEL, top_k=5, **entry)
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            result = row["result"] or {}
            print(row["id"], result.get("status", row.get("error", "")), row["elapsed_ms"], flush=True)
    if frozen["corpus_sha256"] != corpus_digest():
        raise ValueError("The default corpus changed during the run")


def support_stages(references, rows, samples, traces, supplied):
    supplied_ids = {row["chunk_id"]: row["rank"] for row in supplied}
    checks = []
    for index, spec in references:
        row = resolve_evidence(spec, rows, samples)
        key = row["chunk_id"]
        checks.append({"claim": index, "support": spec, "source_topic": row.get("topic") or "admissions",
                       "locator": row["locator"], "chunk_id": key,
                       "candidate_stages": [batch["stage"] for batch in traces["batches"]
                                            if key in batch["candidate_ids"]],
                       "supplied": key in supplied_ids, "rank": supplied_ids.get(key)})
    return checks


def diagnose(directory, plan_path, output):
    questions, _ = load_freeze(directory)
    by_id = {question["id"]: question for question in questions}
    plan = read_json(plan_path)
    ids = {entry["id"] for entry in plan}
    if not 1 <= len(plan) == len(ids) <= 4 or not ids <= by_id.keys():
        raise ValueError("Choose at most four distinct frozen questions for diagnosis")
    archive = qa_archive()
    samples = indexed_samples(archive)
    with read_only_store(DB) as store, output.open("x", encoding="utf-8", newline="\n") as stream:
        rows = list(store.current_chunks())
        for entry in plan:
            question = by_id[entry["id"]]
            text = question["question"]
            trace = {}
            supplied, routes, scopes = prepare_retrieval(store, text, "scoped", 5, trace=trace)
            refs = [(index, spec) for index, claim in enumerate(question["required_claims"], 1)
                    for spec in claim["evidence"]]
            # 也追查用于澄清和说明缺口的原文，这些定位不改变冻结题的事实计分。
            refs.extend((None, spec) for spec in entry.get("oracle", []) if spec not in [ref for _, ref in refs])
            result = dict(id=entry["id"], question=text, routes=routes, scopes=scopes,
                          trace=trace, support_stages=support_stages(refs, rows, samples, trace, supplied),
                          original_evidence=supplied, model_retry=None)
            if entry.get("oracle"):
                retry_routes = dict(routes, **entry.get("question_overrides", {}))
                retry_scopes = {topic: dict(scopes.get(topic, {}), **entry.get("scope_overrides", {}).get(topic, {}))
                                for topic in retry_routes}
                confirmed = [resolve_evidence(spec, rows, samples) for spec in entry["oracle"]]
                if len(confirmed) > 5 or not all(archive.verify(row) for row in confirmed):
                    raise ValueError(f"Unverified or over-budget manual evidence for {entry['id']}")
                hits = [dict(row, evidence_topic=row.get("topic") or "admissions") for row in confirmed]
                if {row["evidence_topic"] for row in hits} - retry_routes.keys():
                    raise ValueError(f"Specify the correct routed question for {entry['id']}")
                # 只替换检索返回的原文与显式记录的范围。使用原问答分支、模型和引文检查。
                prepared = evidence_with_context(store, hits), retry_routes, retry_scopes
                start = perf_counter()
                with (patch.dict(os.environ, {"SWPURAG_MODEL": MODEL}),
                      patch("swpurag.answer.prepare_retrieval", return_value=prepared)):
                    answer = answer_question(store, text, "scoped", 5)
                result["model_retry"] = {"model": MODEL, "routes": retry_routes, "scopes": retry_scopes,
                                         "elapsed_ms": round((perf_counter() - start) * 1000, 3), "result": answer,
                                         "citation_checks": citation_checks(answer, archive)}
            stream.write(json.dumps(result, ensure_ascii=False) + "\n")
            stream.flush()
            status = (result["model_retry"]["result"]["status"] if result["model_retry"] else "trace only")
            print(result["id"], status, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", type=Path, default=SUITE)
    modes = parser.add_subparsers(dest="mode", required=True)
    prepare = modes.add_parser("freeze")
    prepare.add_argument("--as-of", type=date.fromisoformat, required=True)
    ask = modes.add_parser("run")
    ask.add_argument("--output", required=True, type=Path)
    diagnostic = modes.add_parser("diagnose")
    diagnostic.add_argument("--plan", required=True, type=Path)
    diagnostic.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        print(json.dumps(freeze(args.suite, args.as_of), ensure_ascii=False, indent=2))
    elif args.mode == "run":
        run(args.suite, args.output)
    else:
        diagnose(args.suite, args.plan, args.output)


if __name__ == "__main__":
    main()
