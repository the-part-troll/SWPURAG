"""Check the curated corpus promotion without writing to any SQLite database."""

import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from .evaluate import ArchiveCheck, read_json
from .store import Store


DISCOVERY = Path("samples/discovery")
LIBRARY_DISCOVERY = Path("samples/library-discovery")
SCHOOL_CALENDAR = Path("samples/school-calendar")
LIBRARY_UPDATE = Path("samples/library-update")
DEFAULT_REFERENCE = Path("reports/expansion-after.jsonl")
LIBRARY_REFERENCE = Path("reports/library-discovery-after.jsonl")
SCHOOL_REFERENCE = Path("reports/school-calendar-after.jsonl")
TABLES = ("sources", "documents", "versions", "chunks", "attempts")
OLD_COUNTS = {"sources": 8, "documents": 13, "versions": 13, "chunks": 747, "attempts": 27}
PROMOTED_COUNTS = {"sources": 8, "documents": 15, "versions": 15, "chunks": 813, "attempts": 29}
LIBRARY_COUNTS = {"sources": 8, "documents": 17, "versions": 17, "chunks": 819, "attempts": 31}
SCHOOL_COUNTS = {"sources": 8, "documents": 18, "versions": 18, "chunks": 821, "attempts": 32}
UPDATE_COUNTS = {"sources": 8, "documents": 19, "versions": 19, "chunks": 828, "attempts": 34}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def open_readonly(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def rows_by_id(db, table):
    return {row["id"]: dict(row) for row in db.execute(f"SELECT * FROM {table}")}


def current_corpus(db):
    # Use the normal read path without running the Store constructor's migrations.
    store = Store.__new__(Store)
    store.db = db
    local_fields = {"chunk_id", "version_id", "document_id", "latest_success_fetched_at"}
    return {(row["url"], row["ordinal"]): {key: value for key, value in row.items() if key not in local_fields}
            for row in store.current_chunks()}


def check_databases(backup, candidate, validation=None, *, library=False, school_calendar=False, library_update=False):
    databases = [("backup", backup), ("candidate", candidate)]
    if validation is not None:
        databases.append(("validation", validation))
    for label, db in databases:
        require([row[0] for row in db.execute("PRAGMA integrity_check")] == ["ok"],
                f"SQLite integrity check failed for {label}")
        require(not db.execute("PRAGMA foreign_key_check").fetchone(),
                f"SQLite foreign-key check failed for {label}")

    old = {table: rows_by_id(backup, table) for table in TABLES}
    new = {table: rows_by_id(candidate, table) for table in TABLES}
    archive_dirs = [DISCOVERY]
    old_counts, new_counts = OLD_COUNTS, PROMOTED_COUNTS
    if library or school_calendar or library_update:
        archive_dirs.append(LIBRARY_DISCOVERY)
        old_counts, new_counts = PROMOTED_COUNTS, LIBRARY_COUNTS
    if school_calendar or library_update:
        archive_dirs.append(SCHOOL_CALENDAR)
        old_counts, new_counts = LIBRARY_COUNTS, SCHOOL_COUNTS
    if library_update:
        archive_dirs.append(LIBRARY_UPDATE)
        old_counts, new_counts = SCHOOL_COUNTS, UPDATE_COUNTS
    require({table: len(rows) for table, rows in old.items()} == old_counts,
            "Backup is not the expected pre-promotion corpus")
    require({table: len(rows) for table, rows in new.items()} == new_counts,
            "Candidate counts differ from the expected promoted corpus")
    additions_dir = archive_dirs[-1]
    expected_urls = {page["url"] for page in read_json(additions_dir / "pages.json")}
    receipts = {row["url"]: row for row in read_json(additions_dir / "captures.json")}
    additions = [row for key, row in new["attempts"].items() if key not in old["attempts"]]
    require(len(additions) == len(expected_urls) and {row["url"] for row in additions} == expected_urls,
            "The added attempts do not correspond to the chosen archived notices")
    documents = {row["url"]: row for row in new["documents"].values()}
    previous_documents = {row["url"]: row for row in old["documents"].values()}
    unchanged = []
    for row in additions:
        url = row["url"]
        receipt = receipts[url]
        previous = previous_documents.get(url)
        status = "unchanged" if library_update and previous else "new"
        require(row["status"] == status and row["error"] is None
                and row["version_id"] == documents[url]["current_version_id"],
                f"Appended attempt is not a successful current version for {url}")
        require(all(row[key] == receipt[key] for key in ("final_url", "fetched_at", "raw_sha256", "raw_path")),
                f"Appended attempt does not match the archived receipt for {url}")
        if status == "unchanged":
            # 复核只推进最后成功观察时间，文档的当前版本与原出处仍沿用旧记录。
            original = old["versions"][previous["current_version_id"]]
            require(row["version_id"] == original["id"] and row["raw_sha256"] == original["raw_sha256"],
                    f"Review changed the original version or archive for {url}")
            require(datetime.fromisoformat(row["fetched_at"]) > datetime.fromisoformat(previous["latest_success_fetched_at"]),
                    f"Review did not advance time for {url}")
            previous["latest_success_fetched_at"] = row["fetched_at"]
            unchanged.append(url)
    for table, rows in old.items():
        require(all(new[table].get(key) == row for key, row in rows.items()),
                f"Candidate changed an existing {table} row")

    current = current_corpus(candidate)
    require(len(current) == new_counts["chunks"] and len({key[0] for key in current}) == new_counts["documents"],
            "Candidate does not expose all current documents and blocks")
    if validation is not None:
        reference = current_corpus(validation)
        require(current.keys() == reference.keys(), "Candidate and validation current block positions differ")
        for key, row in current.items():
            require(row == reference[key], f"Candidate and validation corpus differ at {key}")
    if library or school_calendar or library_update:
        # 按已修订清单重解析原件，连同日期元数据核对每个当前正文块。
        archive = ArchiveCheck(Path("data"), extra_manifests=[(root / "pages.json", root / "captures.json")
                                                            for root in archive_dirs])
        for key, row in current.items():
            require(archive.verify(row), f"Candidate block differs from the archived source at {key}")
    result = {**new_counts, "preserved_attempts": len(old["attempts"]),
              "archive_additions": sorted(expected_urls - set(unchanged)), "matching_current_blocks": len(current)}
    if library_update:
        result["unchanged_reviews"] = unchanged
    return result


def read_results(path, count):
    with path.open(encoding="utf-8-sig") as stream:
        records = [json.loads(line) for line in stream]
    result = {(row["suite"], row["id"]): row for row in records}
    require(len(records) == len(result) == count, f"Expected {count} unique records in {path}")
    return result


def evidence_position(hit):
    return hit["url"], hit["raw_sha256"], json.dumps(hit["locator"], sort_keys=True)


def ranks_as_positions(row, ranks):
    by_rank = {hit["rank"]: evidence_position(hit) for hit in row["top5"]}
    return {by_rank[rank] for rank in ranks}


def check_results(results, reference, *, library=False, school_calendar=False):
    labels = read_json(SCHOOL_CALENDAR / "boundary-acceptance.json") if school_calendar else []
    actual = read_results(results, 102 + len(labels) if school_calendar else 94 if library else 82)
    expected = read_results(reference, 102 if school_calendar else 90 if library else 82)
    holiday = {key: actual.pop(key) for key in list(actual) if library and key[0] == "library-holiday"}
    school = {key[1]: actual.pop(key) for key in list(actual) if key[0] == "school-calendar-boundary"}
    require(actual.keys() == expected.keys(), "Candidate questions differ from the accepted freeze")
    order_changes = 0
    scored = 0
    complete = 0
    for key, row in actual.items():
        prior = expected[key]
        require(row["question"] == prior["question"] and row["method"] == prior["method"] == "lexical"
                and row["expected_status"] == prior["expected_status"], f"Question or method differs for {key}")
        require(len(row["top5"]) <= 5 and row["archived_top5_verified"], f"Top 5 verification failed for {key}")
        for field in ("retrieval_status", "topic_statuses", "required_groups_in_candidate_pool",
                      "any_required", "all_required", "wrong_scope_overlay_candidates", "wrong_scope_candidate_counts"):
            require(row.get(field) == prior.get(field), f"{field} differs for {key}")
        require([ranks_as_positions(row, ranks) for ranks in row["required_group_ranks"]]
                == [ranks_as_positions(prior, ranks) for ranks in prior["required_group_ranks"]],
                f"Necessary evidence positions differ for {key}")
        for field in ("wrong_scope_ranks", "wrong_scope_overlay_ranks"):
            require(ranks_as_positions(row, row.get(field, ())) == ranks_as_positions(prior, prior.get(field, ())),
                    f"{field} positions differ for {key}")
        order_changes += ([evidence_position(hit) for hit in row["top5"]]
                          != [evidence_position(hit) for hit in prior["top5"]])
        scored += row["all_required"] is not None
        complete += row["all_required"] is True

    h08 = next(row for row in actual.values() if row["id"] == "H08")
    require(h08["required_group_ranks"] == [[1], []] and h08["all_required"] is False,
            "H08 charging-table header was counted in the Top 5")
    header_ids = h08["context_group_ids"][1]
    require(any(hit["id"] in header_ids and hit["rank"] is None and hit["context"] == "table_header"
                and hit["locator"].get("paragraph") == 105
                for hit in h08["context_evidence"]), "H08 charging-table header is missing from answer context")
    summary = {"records_checked": len(actual), "complete": complete, "scored": scored,
               "top5_order_changes": order_changes, "h08_table_header_context": True}
    if library:
        pilot = [row for key, row in actual.items() if key[0] == "library-discovery"]
        require(sum(row["all_required"] is True for row in pilot) == 7
                and sum(row["all_required"] is not None for row in pilot) == 7
                and (complete, scored) == (68, 69), "Library or established evidence coverage regressed")
        require(len(holiday) == 4, "Expected four frozen holiday boundary questions")
        for key, row in holiday.items():
            require(row["method"] == "lexical" and len(row["top5"]) <= 5 and row["archived_top5_verified"]
                    and row["all_required"] and not row["wrong_scope_ranks"]
                    and not any(row["wrong_scope_candidate_counts"])
                    and row["scopes"]["library"]["hours_schedule"] == row["expected_hours_schedule"],
                    f"Holiday date scope or evidence failed for {key}")
        summary.update(established_complete=61, established_scored=62, library_complete=7, library_scored=7,
                       holiday_boundaries_passed=len(holiday))
    if school_calendar:
        require(school.keys() == {label["id"] for label in labels}, "Calendar boundary question IDs differ")
        for label in labels:
            row = school[label["id"]]
            expected_status = {"evidence": "evidence_available"}.get(label["expected_status"], label["expected_status"])
            require(row["question"] == label["question"] and row["method"] == "lexical"
                    and len(row["top5"]) <= 5 and row["archived_top5_verified"]
                    and all(row["required_group_ranks"]) and not row["wrong_scope_ranks"]
                    and not any(row["wrong_scope_candidate_counts"])
                    and set(row["routed_questions"]) == set(label["expected_topics"])
                    and row["retrieval_status"] == expected_status,
                    f"Calendar boundary routing or evidence failed for {label['id']}")
            if "expected_topic_statuses" in label:
                require(row["topic_statuses"] == label["expected_topic_statuses"],
                        f"Calendar boundary topic states differ for {label['id']}")
            for topic, day in label.get("expected_scope_dates", {}).items():
                require(row["scopes"][topic].get("date") == day,
                        f"Calendar boundary date differs for {label['id']} / {topic}")
            if "expected_hours_schedule" in label:
                require(row["scopes"]["library"].get("hours_schedule") == label["expected_hours_schedule"],
                        f"Calendar boundary library schedule differs for {label['id']}")
        summary["calendar_boundaries_passed"] = len(school)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--validation", type=Path)
    parser.add_argument("--results", type=Path, help="retrieval record for a historical promotion")
    parser.add_argument("--reference", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--library-holiday", action="store_true", help="verify the 15-to-17 library promotion")
    mode.add_argument("--school-calendar", action="store_true", help="verify the 17-to-18 school calendar promotion")
    mode.add_argument("--library-update", action="store_true", help="verify the 18-to-19 library archive replay")
    args = parser.parse_args()
    if not (args.library_holiday or args.school_calendar or args.library_update or args.validation):
        parser.error("the admissions promotion requires --validation")
    if not args.library_update and not args.results:
        parser.error("this promotion requires --results")
    if args.library_update and (args.results or args.reference):
        parser.error("use swpurag.library_update_eval for the library update retrieval report")
    reference = args.reference or (SCHOOL_REFERENCE if args.school_calendar else
                                   LIBRARY_REFERENCE if args.library_holiday else DEFAULT_REFERENCE)
    rubric = dict(library=args.library_holiday, school_calendar=args.school_calendar)
    try:
        with (closing(open_readonly(args.backup)) as backup,
              closing(open_readonly(args.candidate)) as candidate):
            if args.validation:
                with closing(open_readonly(args.validation)) as validation:
                    contents = check_databases(backup, candidate, validation, library_update=args.library_update, **rubric)
            else:
                contents = check_databases(backup, candidate, library_update=args.library_update, **rubric)
        result = {"database": contents}
        if args.results:
            result["retrieval"] = check_results(args.results, reference, **rubric)
    except (OSError, sqlite3.Error, KeyError, ValueError) as error:
        parser.exit(1, f"Promotion check failed: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
