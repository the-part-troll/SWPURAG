"""Apply the 19-document T01 rubric to a completed 110-question retrieval run."""

import argparse
import json
from pathlib import Path

from .evaluate import read_json
from .promotion_check import read_results, require


REFERENCE = Path("reports/school-calendar-promotion-after.jsonl")
RUBRIC = Path("samples/library-update/t01-rubric.json")
COUNT = 110
COMMON_FIELDS = ("question", "method", "expected_status", "topic_statuses", "retrieval_status",
                 "wrong_scope_ranks", "wrong_scope_candidate_counts", "wrong_scope_overlay_ranks",
                 "wrong_scope_overlay_candidates", "context_group_ids", "context_evidence")
EVIDENCE_FIELDS = ("top5", "required_group_ranks", "required_groups_in_candidate_pool", "all_required")


def apply_t01_rubric(row, rubric):
    require(row["method"] == "lexical" and row["expected_status"] == "evidence",
            "T01 does not use the original evidence retrieval setup")
    require(row["topic_statuses"] == {topic: "evidence_available" for topic in rubric["expected_scope_dates"]},
            "T01 must have evidence for each question")
    for topic, expected in rubric["expected_scope_dates"].items():
        require(row["scopes"][topic].get("date") == expected, f"T01 date differs for {topic}")
    require(row["scopes"]["library"]["notice_kind"] == rubric["expected_library_notice_kind"],
            "T01 library evidence did not come from a temporary notice")
    require(row["all_required"] is False and row["required_group_ranks"][0]
            and not row["required_group_ranks"][1], "T01 did not preserve its old-rubric miss")
    groups = []
    for requirement in rubric["required"]:
        ranks = [hit["rank"] for hit in row["top5"]
                 if hit["evidence_topic"] == requirement["topic"] and hit["url"] == requirement["url"]
                 and hit["locator"].get("paragraph") == requirement["paragraph"]]
        require(ranks, f"Missing T01 evidence for {requirement['topic']}")
        groups.append(ranks)
    # 命中 Top 5 的段落必定已进入候选池，原结果中的常规回退要求只留在旧口径文件。
    result = dict(row, rubric=rubric["name"], required_group_ranks=groups,
                  required_groups_in_candidate_pool=[True] * len(groups),
                  any_required=True, all_required=True,
                  expected_library_notice_kind=rubric["expected_library_notice_kind"],
                  missing_group_stages=[None] * len(groups))
    result.pop("expected_hours_schedule", None)
    return result


def coverage(rows):
    values = [row["all_required"] for row in rows.values()]
    return {"complete": values.count(True), "scored": len(values) - values.count(None)}


def check_library_update(actual, prior, rubric):
    require(actual.keys() == prior.keys(), "Question set differs from the accepted 110-question run")
    t01 = rubric["suite"], rubric["id"]
    require(t01 in actual, "T01 is absent")
    for key, row in actual.items():
        require(row["archived_top5_verified"] and len(row["top5"]) <= 5, f"Archive or budget failed for {key}")
        for field in COMMON_FIELDS + (EVIDENCE_FIELDS if key != t01 else ()):
            require(row.get(field) == prior[key].get(field), f"{field} differs for {key}")
    # 仅修改新版评分文件里的 T01，旧口径与其他题的记录原样保留。
    updated = dict(actual)
    updated[t01] = apply_t01_rubric(actual[t01], rubric)
    old, new = coverage(actual), coverage(updated)
    require(old == {"complete": 79, "scored": 81} and new == {"complete": 80, "scored": 81},
            f"Unexpected coverage: {old} -> {new}")
    return updated, {"records_checked": len(actual), "unchanged": len(actual) - 1, "changed": [t01[1]],
                     "old_rubric": old, "new_rubric": new}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True, help="new retrieval output under the original rubric")
    parser.add_argument("--reference", type=Path, default=REFERENCE)
    parser.add_argument("--output", type=Path, required=True, help="new 19-document rubric output")
    args = parser.parse_args()
    try:
        rows, summary = check_library_update(read_results(args.results, COUNT), read_results(args.reference, COUNT),
                                             read_json(RUBRIC))
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            for row in rows.values():
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f"Library update evaluation failed: {error}\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
