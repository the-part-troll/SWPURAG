"""Promote the accepted calendar candidate or restore the saved 19-document backup."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfileobj
import sqlite3

from swpurag.discover import CURRENT_MANIFESTS
from swpurag.evaluate import ArchiveCheck, read_json
from swpurag.promotion_check import (
    TABLES, UPDATE_COUNTS, current_corpus, open_readonly, require, rows_by_id,
)


DEFAULT = Path("data/corpus.sqlite3")
RECORDS = Path("samples/calendar-column")
OLD_DEFAULT_SHA = "ce6398eb8e7b51486b6fda80dd344c6198179b0a20d38a8c6c09939cc4ad9580"
NEW_COUNTS = {**UPDATE_COUNTS, "documents": 21, "versions": 21, "chunks": 833, "attempts": 38}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_file(path):
    require(path.is_file() and not any(path.with_name(path.name + suffix).exists()
                                       for suffix in ("-journal", "-wal", "-shm")),
            f"Close database processes and check for SQLite sidecars: {path}")


def check_db(db, expected):
    require([row[0] for row in db.execute("PRAGMA integrity_check")] == ["ok"], "SQLite integrity check failed")
    require(not db.execute("PRAGMA foreign_key_check").fetchone(), "SQLite foreign key check failed")
    counts = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES}
    require(counts == expected, f"Unexpected database counts: {counts}")


def check_candidate(old, new):
    check_db(old, UPDATE_COUNTS)
    check_db(new, NEW_COUNTS)
    for table in TABLES:
        prior = rows_by_id(old, table)
        current = rows_by_id(new, table)
        require(all(current.get(key) == row for key, row in prior.items()), f"Changed 19-document history: {table}")
    manifests = (*CURRENT_MANIFESTS[1:], RECORDS / "pages.json")
    archive = ArchiveCheck(Path("data"), extra_manifests=[(path, path.with_name("captures.json")) for path in manifests])
    rows = current_corpus(new)
    require(len(rows) == NEW_COUNTS["chunks"] and all(archive.verify(row) for row in rows.values()),
            "Candidate citation differs from the archived corpus")


def switch(action, candidate, work):
    default = DEFAULT.resolve(strict=True)
    work = work.resolve()
    require(work.is_relative_to(Path("data/local").resolve()), "Choose a work folder under data/local")
    work.mkdir(parents=True, exist_ok=True)
    require(work.stat().st_dev == default.stat().st_dev, "The work folder must be on the default database volume")
    backup = work / "before.sqlite3"
    accepted = read_json(RECORDS / "freeze.json")
    check_file(default)
    if action == "promote":
        expected_current, source_sha = OLD_DEFAULT_SHA, accepted["candidate_db_sha256"]
        check_file(candidate)
        require(digest(default) == expected_current and digest(candidate) == source_sha,
                "The default or candidate differs from the accepted snapshots")
        with closing(open_readonly(default)) as original, closing(open_readonly(candidate)) as selected:
            check_candidate(original, selected)
            with backup.open("xb"), closing(sqlite3.connect(backup)) as saved:
                original.backup(saved)
        require(digest(backup) == accepted["baseline_db_sha256"], "The backup differs from the frozen 19-document snapshot")
        source, counts, stage = candidate, NEW_COUNTS, work / "promote.sqlite3"
    else:
        expected_current = accepted["candidate_db_sha256"]
        source, source_sha, counts = backup, accepted["baseline_db_sha256"], UPDATE_COUNTS
        stage = work / "restore.sqlite3"
    check_file(source)
    with source.open("rb") as original, stage.open("xb") as staged:
        copyfileobj(original, staged)
    require(digest(stage) == source_sha, "The replacement copy differs from the accepted snapshot")
    with closing(open_readonly(stage)) as checked:
        check_db(checked, counts)
    check_file(default)
    require(digest(default) == expected_current, "The default database changed before replacement")
    # 原件和备份均保留。所有 SQLite 连接关闭后再同卷替换。
    os.replace(stage, default)
    require(digest(default) == source_sha, "The replaced default database has an unexpected digest")
    return {"action": action, "default_sha256": source_sha, "backup_sha256": digest(backup),
            "backup": str(backup), "stats": counts, "preserved_attempts": UPDATE_COUNTS["attempts"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("promote", "rollback"))
    parser.add_argument("--candidate", type=Path, default=Path("data/local/calendar-column-21.sqlite3"))
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(switch(args.action, args.candidate, args.work), ensure_ascii=False))


if __name__ == "__main__":
    main()
