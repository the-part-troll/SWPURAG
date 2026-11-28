"""Replay sealed questions through the unchanged ask CLI against two snapshots."""

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from swpurag.discover import CURRENT_MANIFESTS
from swpurag.evaluate import ArchiveCheck, read_json
from swpurag.hybrid_eval import locate
from swpurag.qa_eval import MODEL, SHANGHAI, citation_checks, indexed_samples
from swpurag.routing_eval import read_only_store


RECORDS = Path("samples/calendar-column")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_freeze(databases, *, promotion=False):
    frozen = read_json(RECORDS / "freeze.json")
    if promotion:
        repair = read_json(RECORDS / "promotion-freeze.json")
        for path, expected in repair["sha256_lf"].items():
            if hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest() != expected:
                raise ValueError(f"The frozen acceptance artifact changed: {path}")
    else:
        check = subprocess.run(["git", "diff", "--quiet", frozen["runtime_commit"], "--", "swpurag"])
        if check.returncode:
            raise ValueError("The production source differs from the frozen runtime commit")
    for label, path in databases.items():
        if digest(path) != frozen[f"{label}_db_sha256"]:
            raise ValueError(f"The frozen {label} snapshot has changed")
    questions_path = RECORDS / "unseen.json"
    if hashlib.sha256(questions_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != frozen["questions_sha256"]:
        raise ValueError("The frozen questions have changed")
    questions = read_json(questions_path)
    if len(questions) != frozen["questions"] or len({case["id"] for case in questions}) != len(questions):
        raise ValueError("Unexpected question count or duplicate IDs")
    # 封存的原判据保留原字节，仅应用实答前独立复核过的 HTML 段号映射。
    by_id = {case["id"]: case for case in questions}
    corrections = read_json(RECORDS / "locator-corrections.json")
    for correction in corrections["corrections"]:
        claim = by_id[correction["id"]]["required_claims"][correction["claim_index"] - 1]
        original, updated = correction["from"], correction["to"]
        if set(original) != {"sample", "paragraph"} or set(original) != set(updated) or original["sample"] != updated["sample"]:
            raise ValueError("A correction must only change an HTML paragraph number within its original source")
        claim["evidence"][claim["evidence"].index(original)] = updated
    if promotion:
        questions.extend(read_json(RECORDS / "promotion-acceptance.json"))
    return questions


def first_response(question, db=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", SWPURAG_MODEL=MODEL)
    args = [sys.executable, "-B", "-m", "swpurag"]
    if db is not None:
        args.extend(("--db", str(db)))
    args.extend(("ask", question, "--json"))
    started = datetime.now(SHANGHAI).isoformat(timespec="seconds")
    start = perf_counter()
    try:
        process = subprocess.run(args, encoding="utf-8", capture_output=True, env=env, timeout=180)
    except subprocess.TimeoutExpired as error:
        return dict(started_at=started, elapsed_ms=round((perf_counter() - start) * 1000, 3), result=None,
                    error="timeout", stdout=(error.stdout or b"").decode("utf-8", "replace"),
                    stderr=(error.stderr or b"").decode("utf-8", "replace"))
    elapsed_ms = round((perf_counter() - start) * 1000, 3)
    entry = dict(started_at=started, elapsed_ms=elapsed_ms, returncode=process.returncode, stderr=process.stderr)
    try:
        return dict(entry, result=json.loads(process.stdout))
    except json.JSONDecodeError:
        return dict(entry, result=None, error="invalid_cli_json", stdout=process.stdout)


def matches_original(row, spec, samples):
    if locate(row, spec, samples):
        return True
    # PDF 合并单元格保留实际出处行，专业行可通过继承该单元格的方向块回查。
    locator = row["locator"]
    return (set(spec) == {"sample", "page", "table", "row"}
            and row["url"] == samples[spec["sample"]] and locator.get("kind") == "pdf"
            and locator["page"] == spec["page"] and locator["table"] == spec["table"]
            and any(cell["page"] == spec["page"] and cell["row"] == spec["row"]
                    for cell in locator["cells"].values()))


def evidence_coverage(case, evidence, archive):
    samples = indexed_samples(archive)
    refs = [spec for claim in case["required_claims"] for spec in claim["evidence"]]
    return [dict(evidence=spec, ranks=[row["rank"] for row in evidence
                                      if row["rank"] is not None and matches_original(row, spec, samples)],
                 context_ids=[row["id"] for row in evidence if row["rank"] is None and matches_original(row, spec, samples)])
            for spec in refs]


def compare(databases, output, only=None, corpus=None, *, promotion=False, use_default=False):
    questions = verify_freeze(databases, promotion=promotion)
    if use_default and digest(Path("data/corpus.sqlite3")) != digest(databases["candidate"]):
        raise ValueError("The default database does not match the accepted candidate")
    if only is not None:
        questions = [case for case in questions if case["id"] in only]
        if {case["id"] for case in questions} != set(only):
            raise ValueError("Unknown question ID")
    manifests = (*CURRENT_MANIFESTS[1:], RECORDS / "pages.json")
    archive = ArchiveCheck(Path("data"), extra_manifests=[(path, path.with_name("captures.json")) for path in manifests])
    samples = indexed_samples(archive)
    with read_only_store(databases["candidate"]) as store:
        rows = list(store.current_chunks())
        for case in questions:
            for claim in case["required_claims"]:
                for spec in claim["evidence"]:
                    matches = [row for row in rows if matches_original(row, spec, samples)]
                    if not matches or not all(archive.verify(row) for row in matches):
                        raise ValueError(f"Unverifiable frozen evidence in {case['id']}: {spec}")

    with output.open("x", encoding="utf-8", newline="\n") as stream:
        for index, case in enumerate(questions):
            # Alternate the order to reduce the effect of a service outage on one corpus.
            order = (corpus,) if corpus else tuple(databases)
            if index % 2:
                order = tuple(reversed(order))
            for label in order:
                entry = first_response(case["question"], None if use_default else databases[label])
                result = entry["result"] or {}
                hits = result.get("evidence", [])
                if sum(row["rank"] is not None for row in hits) > 5:
                    raise ValueError("The default ask budget exceeded Top 5")
                coverage = evidence_coverage(case, hits, archive)
                record = dict(id=case["id"], corpus="default" if use_default else label,
                              question=case["question"], requested_model=MODEL,
                              top_k=5, required_evidence=coverage,
                              all_required_found=all(ref["ranks"] for ref in coverage) if result and coverage else None,
                              returned_evidence_verified=all(archive.verify(row) for row in hits) if result else None,
                              citation_checks=citation_checks(result, archive) if result else [], **entry)
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                stream.flush()
                print(case["id"], label, result.get("status", entry.get("error")), entry["elapsed_ms"], flush=True)
    verify_freeze(databases, promotion=promotion)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--only", nargs="+", help="explicit retry subset; use a separate output file")
    parser.add_argument("--corpus", choices=("baseline", "candidate"), help="limit a retry to one snapshot")
    parser.add_argument("--promotion", action="store_true", help="use the original rubric plus U03/U04 promotion controls")
    parser.add_argument("--use-default", action="store_true", help="test ask without --db after the candidate is promoted")
    args = parser.parse_args()
    if args.use_default and not (args.promotion and args.corpus == "candidate" and args.only):
        parser.error("--use-default requires --promotion, --corpus candidate and --only")
    compare({"baseline": args.baseline, "candidate": args.candidate}, args.output, args.only, args.corpus,
            promotion=args.promotion, use_default=args.use_default)


if __name__ == "__main__":
    main()
