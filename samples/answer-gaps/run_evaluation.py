"""Record lexical retrieval and real default ask on the frozen 21-document corpus."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from swpurag.answer import prepare_retrieval
from swpurag.qa_eval import DB, MODEL, SHANGHAI, corpus_digest, first_response, qa_archive, read_json
from swpurag.routing_eval import read_only_store


HERE = Path("samples/answer-gaps")
SOURCES = (
    ("samples/qa-independent/admissions.json", ("QA04", "QA05", "QA06")),
    ("samples/qa-independent/school-calendar.json", ("QC04",)),
    ("samples/qa-independent/mixed.json", ("QM06", "QM01", "QM05")),
    ("samples/hybrid-admissions.json", ("H07",)),
    ("samples/calendar-column/unseen.json", ("U03", "U04")),
)


def freeze_check():
    freeze = read_json(HERE / "freeze.json")
    if corpus_digest() != freeze["corpus_sha256"]:
        raise ValueError("Expected the frozen 21-document default database")
    paths = {**freeze["prior_sha256_lf"], str(HERE / "acceptance.json"): freeze["acceptance_sha256_lf"]}
    for filename, digest in paths.items():
        if sha256(Path(filename).read_bytes().replace(b"\r\n", b"\n")).hexdigest() != digest:
            raise ValueError(f"Frozen file changed: {filename}")
    return freeze


def questions_from_freeze():
    questions = []
    for filename, ids in SOURCES:
        rows = {row["id"]: row for row in read_json(Path(filename))}
        questions.extend(rows[id_] for id_ in ids)
    return questions + read_json(HERE / "acceptance.json")


def record_cases(questions, phase, output, freeze, only=None):
    if only is not None:
        questions = [case for case in questions if case["id"] in only]
        if {case["id"] for case in questions} != set(only):
            raise ValueError("Unknown evaluation question")
    archive = qa_archive()
    with read_only_store(DB) as store, output.open("x", encoding="utf-8", newline="\n") as stream:
        for case in questions:
            question = case["question"]
            trace = {}
            hits, topics, scopes = prepare_retrieval(store, question, "scoped", 5, trace=trace)
            started = datetime.now(SHANGHAI).isoformat(timespec="seconds")
            response = first_response(question, archive)
            result = response["result"] or {}
            if result and (hits != result["evidence"] or list(topics) != result["topics"]):
                raise ValueError(f"Trace and default ask disagree for {case['id']}")
            record = dict(id=case["id"], question=question, phase=phase, started_at=started,
                          database_sha256=freeze["corpus_sha256"], requested_model=MODEL, top_k=5,
                          routes=topics, scopes=scopes, trace=trace,
                          evidence=hits, archive_verified=all(archive.verify(hit) for hit in hits), **response)
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            stream.flush()
            print(case["id"], result.get("status", response.get("error")), result.get("error", ""), flush=True)


def run(phase, output, only=None):
    freeze = freeze_check()
    if phase == "before":
        subprocess.run(["git", "diff", "--exit-code", freeze["baseline_commit"], "--", "swpurag"], check=True)
    record_cases(questions_from_freeze(), phase, output, freeze, only)
    freeze_check()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("before", "after", "retry"))
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--only", nargs="+")
    args = cli.parse_args()
    run(args.phase, args.output, args.only)
