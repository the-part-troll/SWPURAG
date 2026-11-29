"""Summarize the three ranking methods from a completed stage run."""

import argparse
import json
import math
from pathlib import Path

from swpurag.hybrid_eval import METHODS


def nearest_rank(values, fraction):
    ordered = sorted(values)
    return ordered[math.ceil(fraction * len(ordered)) - 1] if ordered else None


def required_positions(record):
    # 一个依据可能同时支持多个必需结论，比较排名时只计一个原文位置。
    return {json.dumps(ref["spec"], sort_keys=True): ref for group in record["required"] for ref in group}


def scope_deltas(before, after):
    changes = {}
    for topic in dict.fromkeys((*before, *after)):
        old, new = before.get(topic, {}), after.get(topic, {})
        fields = {field: {"lexical": old.get(field), "method": new.get(field)}
                  for field in dict.fromkeys((*old, *new))
                  if (field in old) != (field in new) or old.get(field) != new.get(field)}
        if fields:
            changes[topic] = fields
    return changes


def question_summary(methods):
    lexical = methods["lexical"]
    baseline = required_positions(lexical)
    comparison = {}
    for method, record in methods.items():
        required = required_positions(record)
        if required.keys() != baseline.keys():
            raise ValueError(f"Required locators change across methods for {record['id']}")
        gained = [ref["spec"] for key, ref in required.items() if ref["ranks"] and not baseline[key]["ranks"]]
        lost = [ref["spec"] for key, ref in required.items() if baseline[key]["ranks"] and not ref["ranks"]]
        wrong_ranks = set(record["wrong_scope_ranks"])
        comparison[method] = {
            "candidate_count": record["candidate_count"], "elapsed_ms": record["elapsed_ms"],
            "required": list(required.values()), "any_required": record["any_required"],
            "all_required": record["all_required"],
            "all_required_delta": (int(record["all_required"]) - int(lexical["all_required"])
                                   if required else None),
            "candidate_misses": [ref["spec"] for ref in required.values() if not ref["candidates"]],
            "top5_misses": [ref["spec"] for ref in required.values() if ref["candidates"] and not ref["ranks"]],
            "gained_vs_lexical": gained, "lost_vs_lexical": lost,
            "wrong_scope_hits": [{"rank": hit["rank"], "sample": hit["sample"], "locator": hit["locator"]}
                                 for hit in record["top5"] if hit["rank"] in wrong_ranks],
            "candidate_comparison": record["candidate_comparison"],
            "routes_changed": record["topics"] != lexical["topics"],
            "scope_deltas": scope_deltas(lexical["scopes"], record["scopes"]),
        }
    return {"id": lexical["id"], "question": lexical["question"], "category": lexical["category"],
            "answerability": lexical["answerability"], "methods": comparison}


def coverage(rows):
    eligible = [row for row in rows if row["all_required"] is not None]
    return {"questions_with_required": len(eligible), "questions_without_required": len(rows) - len(eligible),
            "found_any": sum(row["any_required"] for row in eligible),
            "found_all": sum(row["all_required"] for row in eligible)}


def method_summary(rows, questions):
    answerability = ("full", "partial", "clarify", "insufficient")
    changed_batches = [row for row in rows if not row["candidate_comparison"]["same_ordered_batches"]]
    membership_changes = [row["id"] for row in changed_batches if any(
        not delta["order_only"] for delta in row["candidate_comparison"]["changes"])]
    timings = [row["elapsed_ms"] for row in rows]
    wrong = [row for row in rows if row["wrong_scope_ranks"]]
    return {
        "coverage": coverage(rows),
        "by_answerability": {kind: coverage([row for row in rows if row["answerability"] == kind])
                             for kind in answerability},
        "wrong_scope_question_ids": [row["id"] for row in wrong], "wrong_scope_questions": len(wrong),
        "wrong_scope_hits": sum(len(set(row["wrong_scope_ranks"])) for row in wrong),
        "p50_ms": nearest_rank(timings, 0.50), "p95_ms": nearest_rank(timings, 0.95),
        "batch_comparison": {"questions_identical": len(rows) - len(changed_batches),
                             "questions_changed": len(changed_batches),
                             "changed_question_ids": [row["id"] for row in changed_batches],
                             "questions_membership_or_presence_changed": len(membership_changes),
                             "membership_or_presence_changed_question_ids": membership_changes},
        "gain_question_ids": [id_ for id_, row in questions.items() if row["gained_vs_lexical"]],
        "loss_question_ids": [id_ for id_, row in questions.items() if row["lost_vs_lexical"]],
        "newly_complete_question_ids": [id_ for id_, row in questions.items() if row["all_required_delta"] == 1],
        "newly_incomplete_question_ids": [id_ for id_, row in questions.items() if row["all_required_delta"] == -1],
        "scope_delta_question_ids": [id_ for id_, row in questions.items() if row["scope_deltas"]],
    }


def summarize(records):
    questions = {}
    for record in records:
        id_, method = record["id"], record["method"]
        group = questions.setdefault(id_, {})
        if method not in METHODS or method in group:
            raise ValueError(f"Unexpected or duplicate method for {id_}: {method}")
        group[method] = record
    if not questions or any(set(group) != set(METHODS) for group in questions.values()):
        raise ValueError("Expected lexical, vector and RRF records for every question")
    differences = [question_summary(group) for group in questions.values()]
    return {"questions": len(questions), "methods": {
        method: method_summary([group[method] for group in questions.values()],
                               {row["id"]: row["methods"][method] for row in differences})
        for method in METHODS}, "per_question": differences}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    with args.input.open(encoding="utf-8-sig") as stream:
        summary = summarize(json.loads(line) for line in stream)
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
