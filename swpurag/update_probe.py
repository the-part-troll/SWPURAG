"""Exercise same-URL import outcomes on a disposable copy of the archived corpus."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from .capture import archive, read_archive
from .discovery_import import CURATED, DATA, LOCAL, database_rows, read_inputs, record, verify_integrity
from .ingest import import_capture
from .store import Store


SAMPLE_ID = "library-chengdu-2026-autumn-extension"
MARKER = "离线合成版本验证"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(snapshot, output):
    sample, original = next(pair for pair in read_inputs(CURATED) if pair[0]["id"] == SAMPLE_ID)
    url = sample["url"]
    original_body = read_archive(DATA, original, "html")
    body = original_body.decode(original["charset"])
    require(body.count("祝您成功！") == 1, "Synthetic probe target is absent or ambiguous")
    modified_body = body.replace("祝您成功！", f"祝您成功！（{MARKER}）").encode(original["charset"])

    LOCAL.mkdir(parents=True, exist_ok=True)
    # 合成原件与数据库只写入本轮临时目录。
    with TemporaryDirectory(prefix="update-probe-", dir=LOCAL) as folder:
        work = Path(folder)
        with Store(work / "lifecycle.sqlite3") as store:
            with closing(sqlite3.connect(snapshot.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                source.backup(store.db)
            before = database_rows(store)
            initial = store.stats()
            rows = [row for row in store.current_chunks(topic="library") if row["url"] == url]
            require(rows and all(row["raw_sha256"] == original["raw_sha256"] for row in rows),
                    "The baseline archive is not the current published notice")
            old = rows[0]
            version_id = old["version_id"]
            instant = datetime.fromisoformat(old["latest_success_fetched_at"])
            require(archive(work, original_body)["raw_sha256"] == original["raw_sha256"], "Baseline copy differs")

            def fixture(offset, raw):
                return {**original, "fetched_at": (instant + timedelta(seconds=offset)).isoformat(),
                        **archive(work, raw)}

            equivalent = fixture(1, original_body + b"\n<!-- Synthetic, HTML only -->\n")
            changed = fixture(2, modified_body)
            access_failure = {"url": url, "final_url": url, "http_status": 403,
                              "fetched_at": (instant + timedelta(seconds=3)).isoformat(),
                              "error": "HTTP 403 (synthetic access failure)"}
            parse_failure = fixture(4, b"<html><head><title>Offline fixture</title></head>"
                                       b"<body><p>Missing configured notice body</p></body></html>")

            updated_rows = None
            for phase, receipt, status in (("same_content", equivalent, "unchanged"),
                                           ("changed_content", changed, "updated"),
                                           ("access_failure", access_failure, "failed"),
                                           ("parse_failure", parse_failure, "failed"),
                                           ("older_replay", original, "reverted")):
                result = import_capture(store, sample, receipt, work)
                require(result["status"] == status, f"Unexpected {phase} outcome: {result}")
                current = [row for row in store.current_chunks(topic="library") if row["url"] == url]
                relevant = current[0]
                expected = old if phase == "same_content" else changed
                expected_time = equivalent["fetched_at"] if phase == "same_content" else changed["fetched_at"]
                require(relevant["raw_sha256"] == expected["raw_sha256"]
                        and relevant["latest_success_fetched_at"] == expected_time,
                        f"Unexpected current version or latest successful fetch after {phase}")
                if phase == "same_content":
                    require(result["version_id"] == version_id and store.stats()["versions"] == initial["versions"],
                            "Equivalent HTML created a new version")
                elif phase == "changed_content":
                    require(len(current) == len(rows) and relevant["version_id"] != version_id
                            and any(MARKER in row["text"] for row in current)
                            and relevant["content_sha256"] != old["content_sha256"], "Changed version did not persist")
                    updated_rows = current
                else:
                    require(current == updated_rows, f"The current blocks changed after {phase}")
                if phase == "older_replay":
                    require(not result["is_current"], "An older replay took over the current version")
                record(output, phase, synthetic=phase != "older_replay", receipt=receipt, result=result,
                       current={key: relevant[key] for key in ("version_id", "raw_sha256", "content_sha256",
                                                               "latest_success_fetched_at")}, stats=store.stats())

            after = database_rows(store)
            for table, prior_rows in before.items():
                if table == "documents":
                    prior_rows = [row for row in prior_rows if row[0] != old["document_id"]]
                    retained = [row for row in after[table] if row[0] != old["document_id"]]
                else:
                    retained = after[table][:len(prior_rows)]
                require(retained == prior_rows, f"Historical rows changed in {table}")
            require(read_archive(work, old, "html") == original_body, "Historical archive not retained")
            require(read_archive(work, changed, "html") == modified_body, "Current archive not retained")
            verify_integrity(store)
            stats = store.stats()
            expected_counts = dict(initial, versions=initial["versions"] + 1,
                                   chunks=initial["chunks"] + len(rows), attempts=initial["attempts"] + 5,
                                   failed_attempts=initial["failed_attempts"] + 2)
            require(stats == expected_counts, "Unexpected lifecycle database counts")
            record(output, "summary", initial=initial, final=stats, integrity_check="ok",
                   preserved_baseline_attempts=initial["attempts"], archives_verified=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.snapshot.is_file():
        parser.error("the starting database does not exist")
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        run(args.snapshot, output)


if __name__ == "__main__":
    main()
