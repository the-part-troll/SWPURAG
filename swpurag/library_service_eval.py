"""Record default ask and retrieval for the library service acceptance questions."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path

from .mixed_eval import ask_case, trace_case
from .qa_eval import DB, MODEL, SHANGHAI, SUITE, corpus_digest, load_freeze, qa_archive, read_json
from .routing_eval import read_only_store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("retrieve", "ask"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()

    frozen, baseline = load_freeze(SUITE)
    l1 = read_json(Path("samples/library-eval.json"))["questions"][0]
    l1 = dict(id=l1["id"], question=l1["question"], expected_status="answered", required_claims=[
        dict(evidence=[dict(sample="library-chengdu-hours", paragraph=1)])])
    new = read_json(Path("samples/library-service-acceptance.json"))
    if args.only:
        questions = [case for case in frozen + [l1] + new if case["id"] in args.only]
        if {case["id"] for case in questions} != set(args.only):
            parser.error("Unknown case ID")
    else:
        questions = [case for case in frozen if case["id"] in {"QL02", "QL03", "QL04"}] + [l1] + new

    archive = qa_archive()
    if args.action == "ask":
        os.environ["SWPURAG_MODEL"] = MODEL
    with read_only_store(DB) as store, args.output.open("x", encoding="utf-8", newline="\n") as stream:
        for case in questions:
            started = datetime.now(SHANGHAI).isoformat(timespec="seconds")
            record = ask_case(case, archive) if args.action == "ask" else trace_case(store, case, archive)
            stream.write(json.dumps(dict(record, recorded_at=started), ensure_ascii=False) + "\n")
            stream.flush()
            print(case["id"], record.get("result", {}).get("status", list(record.get("routes", {}))), flush=True)
    if corpus_digest() != baseline["corpus_sha256"]:
        raise ValueError("The default database changed during evaluation")


if __name__ == "__main__":
    main()
