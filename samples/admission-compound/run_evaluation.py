"""Replay the frozen admission compounds and previous live checks through ask."""

import argparse
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import subprocess

from swpurag.qa_eval import corpus_digest, read_json


HERE = Path("samples/admission-compound")
prior = import_module("samples.answer-gaps.run_evaluation")


def frozen_cases():
    freeze = read_json(HERE / "freeze.json")
    file = HERE / "acceptance.json"
    normalized = file.read_bytes().replace(b"\r\n", b"\n")
    if corpus_digest() != freeze["corpus_sha256"] or sha256(normalized).hexdigest() != freeze["acceptance_sha256_lf"]:
        raise ValueError("The default corpus or frozen acceptance questions have changed")
    return freeze, read_json(file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("before", "after", "retry"))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--previous", action="store_true", help="include the previous 14 questions")
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()
    freeze, cases = frozen_cases()
    if args.phase == "before":
        subprocess.run(["git", "diff", "--exit-code", freeze["baseline_commit"], "--", "swpurag"], check=True)
    if args.previous:
        prior.freeze_check()
        cases += prior.questions_from_freeze()
    prior.record_cases(cases, args.phase, args.output, freeze, args.only)
    frozen_cases()


if __name__ == "__main__":
    main()
