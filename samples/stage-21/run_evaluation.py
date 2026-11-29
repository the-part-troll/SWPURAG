"""Evaluate the sealed 21-document benchmark without changing runtime ranking or answers."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import subprocess
from time import perf_counter

from swpurag.answer import prepare_retrieval
from swpurag.embeddings import RRF_DEPTH, RRF_K, VectorIndex, build_index, digest_file, fuse
from swpurag.hybrid_eval import LIMIT, METHODS, locate, view_hit
from swpurag.qa_eval import DB, corpus_digest, indexed_samples, qa_archive, read_json
from swpurag.routing_eval import read_only_store


HERE = Path("samples/stage-21")


def load_sealed():
    sealed = read_json(HERE / "seal.json")
    path = HERE / "acceptance.json"
    digest = sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if digest != sealed["acceptance_sha256_lf"] or corpus_digest() != sealed["corpus_sha256"]:
        raise ValueError("The sealed questions or default database have changed")
    subprocess.run(["git", "diff", "--exit-code", sealed["baseline_commit"], "--", "swpurag"], check=True)
    cases = read_json(path)
    if len(cases) != sealed["questions"] or [case["id"] for case in cases] != [f"P{i:02}" for i in range(1, 25)]:
        raise ValueError("Expected exactly P01–P24 in seal order")
    if len({case["question"] for case in cases}) != len(cases):
        raise ValueError("Question texts must be distinct")
    return sealed, cases


def validate_cases(cases, rows, archive, samples):
    expected = {"full": {"answered"}, "partial": {"insufficient", "clarify"},
                "insufficient": {"insufficient"}, "clarify": {"clarify"}}
    for case in cases:
        if case["expected_status"] not in expected[case["answerability"]]:
            raise ValueError(f"Inconsistent status for {case['id']}")
        if bool(case["required_gap"]) != (case["answerability"] != "full"):
            raise ValueError(f"Inconsistent gap label for {case['id']}")
        claims = case["required_claims"]
        if case["answerability"] in {"full", "partial"} and not claims:
            raise ValueError(f"Missing required claims for {case['id']}")
        if any(not claim["evidence"] for claim in claims):
            raise ValueError(f"Missing claim evidence for {case['id']}")
        refs = [ref for claim in claims for ref in claim["evidence"]] + case["wrong_scope"]
        for ref in refs:
            hits = [row for row in rows if locate(row, ref, samples)]
            if len(hits) != 1 or not archive.verify(hits[0]):
                raise ValueError(f"Unverifiable source locator {case['id']}: {ref} ({len(hits)} matches)")


def named_batches(batches):
    counts = Counter()
    result = {}
    for batch in batches:
        key = batch["topic"], batch["stage"], batch["query"]
        counts[key] += 1
        result[(*key, counts[key])] = batch["candidate_ids"]
    return result


def compare_batches(reference, actual):
    old, new = (named_batches(batches) for batches in (reference, actual))
    changes = []
    for key in dict.fromkeys((*old, *new)):
        before, after = old.get(key), new.get(key)
        if before == after:
            continue
        changes.append({"topic": key[0], "stage": key[1], "query": key[2], "occurrence": key[3],
                        "lexical_present": before is not None, "method_present": after is not None,
                        "only_lexical": sorted(set(before or ()) - set(after or ())),
                        "only_method": sorted(set(after or ()) - set(before or ())),
                        "order_only": before is not None and after is not None and set(before) == set(after)})
    return {"same_ordered_batches": list(old.items()) == list(new.items()), "changes": changes}


def ranking_record(case, method, evidence, topics, scopes, trace, elapsed, rows, archive, samples, by_url):
    hits = [row for row in evidence if row["rank"] is not None]
    if len(hits) > LIMIT or not all(archive.verify(row) for row in evidence):
        raise ValueError(f"Top 5 or archive check failed for {case['id']} {method}")
    candidate_ids = {key for batch in trace["batches"] for key in batch["candidate_ids"]}
    required = []
    for claim in case["required_claims"]:
        refs = []
        for spec in claim["evidence"]:
            refs.append({"spec": spec, "candidates": [key for key in sorted(candidate_ids) if locate(rows[key], spec, samples)],
                         "ranks": [row["rank"] for row in hits if locate(row, spec, samples)],
                         "context_ids": [row["id"] for row in evidence if row["rank"] is None and locate(row, spec, samples)]})
        required.append(refs)
    wrong = [row["rank"] for row in hits if any(locate(row, spec, samples) for spec in case["wrong_scope"])]
    refs = [item for group in required for item in group]
    return {"id": case["id"], "category": case["category"], "question": case["question"], "method": method,
            "answerability": case["answerability"], "elapsed_ms": round(elapsed, 3),
            "candidate_count": len(candidate_ids), "topics": topics, "scopes": scopes, "required": required,
            "any_required": any(ref["ranks"] for ref in refs) if refs else None,
            "all_required": all(ref["ranks"] for ref in refs) if refs else None,
            "wrong_scope_ranks": wrong, "batches": trace["batches"],
            "top5": [view_hit(row, by_url) for row in hits],
            "context": [view_hit(row, by_url) for row in evidence if row["rank"] is None]}


def run_rank(store, cases, rows, archive, samples, args):
    by_url = {url: sample for sample, url in samples.items()}
    by_id = {row["chunk_id"]: row for row in rows}
    index = VectorIndex(rows, args.model_dir, args.index)
    index.encoder.encode(["本地索引预热"])
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        for i, case in enumerate(cases):
            results = {}
            offset = i % len(METHODS)
            for method in METHODS[offset:] + METHODS[:offset]:
                trace = {}
                vector = index.scorer()

                def rank(query, candidates, limit, lexical):
                    if method == "vector":
                        return vector(query, candidates, limit)
                    return fuse(lexical(RRF_DEPTH), vector(query, candidates, RRF_DEPTH), limit, k=RRF_K)

                start = perf_counter()
                evidence, topics, scopes = prepare_retrieval(store, case["question"], limit=LIMIT, trace=trace,
                                                             ranker=None if method == "lexical" else rank)
                elapsed = (perf_counter() - start) * 1000
                results[method] = ranking_record(case, method, evidence, topics, scopes, trace, elapsed,
                                                 by_id, archive, samples, by_url)
            for method in METHODS:
                record = results[method]
                record["candidate_comparison"] = compare_batches(results["lexical"]["batches"], record["batches"])
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            print(case["id"], *(str(results[method]["all_required"]) for method in METHODS), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("ask", "retry", "build", "rank", "validate"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--index", type=Path)
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()
    if args.mode in {"ask", "retry", "rank"} and args.output is None:
        parser.error("use --output with ask, retry or rank")
    if args.mode in {"build", "rank"} and not (args.model_dir and args.index):
        parser.error("use --model-dir and --index with build or rank")
    if (args.mode == "retry") != bool(args.only):
        parser.error("specify --only for retry, and run the entire suite for ask or rank")
    sealed, cases = load_sealed()
    archive = qa_archive()
    samples = indexed_samples(archive)
    with read_only_store(DB) as store:
        rows = sorted(store.current_chunks(), key=lambda row: row["chunk_id"])
        if (store.stats()["documents"], len(rows)) != (21, 833):
            raise ValueError("Expected 21 documents and 833 current blocks")
        validate_cases(cases, rows, archive, samples)
        if args.mode == "build":
            print(json.dumps({**build_index(rows, args.model_dir, args.index), "index_sha256": digest_file(args.index)}))
        elif args.mode == "rank":
            run_rank(store, cases, rows, archive, samples, args)
    if args.mode in {"ask", "retry"}:
        runner = import_module("samples.answer-gaps.run_evaluation")
        runner.record_cases(cases, args.mode, args.output, sealed, args.only)
    load_sealed()
    print("Seal and original source positions verified.")


if __name__ == "__main__":
    main()
