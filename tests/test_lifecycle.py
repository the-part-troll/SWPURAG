"""离线核验归档、版本回放与失败保留，所有写入发生在临时目录。"""

import json
import tempfile
import unittest
from pathlib import Path

from swpurag.capture import archive
from swpurag.ingest import import_capture
from swpurag.store import Store


ROOT = Path(__file__).resolve().parents[1]


class ImportLifecycleTest(unittest.TestCase):
    def setUp(self):
        pages = json.loads((ROOT / "samples/pages.json").read_text(encoding="utf-8"))
        receipts = json.loads((ROOT / "samples/captures.json").read_text(encoding="utf-8"))
        self.page = next(page for page in pages if page["id"] == "overview")
        self.receipt = next(item for item in receipts if item["url"] == self.page["url"])

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        self.body = (ROOT / "data" / self.receipt["raw_path"]).read_bytes()
        self.assertEqual(archive(self.data, self.body)["raw_sha256"], self.receipt["raw_sha256"])
        self.store = Store(":memory:", data_dir=self.data)
        self.addCleanup(self.store.db.close)

    def ingest(self, receipt):
        return import_capture(self.store, self.page, receipt, self.data)

    def test_repeat_preserves_chunks_and_source_positions(self):
        first = self.ingest(self.receipt)
        self.assertEqual(first["status"], "new")
        rows = list(self.store.current_chunks())
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(row["url"], self.page["url"])
            self.assertEqual(row["raw_path"], self.receipt["raw_path"])
            self.assertGreater(row["locator"]["line"], 0)
        self.assertEqual(self.ingest(self.receipt)["status"], "unchanged")
        self.assertEqual(list(self.store.current_chunks()), rows)
        self.assertEqual(self.store.stats()["attempts"], 2)

    def test_newer_content_survives_older_replay(self):
        first = self.ingest(self.receipt)
        old = "新中国创建的第二所石油本科院校".encode("utf-8")
        self.assertIn(old, self.body)
        changed = self.body.replace(old, "离线版本测试段落".encode("utf-8"), 1)
        newer = {**self.receipt, **archive(self.data, changed)}
        newer["fetched_at"] = "2099-01-01T00:00:00+08:00"
        update = self.ingest(newer)
        self.assertEqual(update["status"], "updated")
        self.assertNotEqual(first["version_id"], update["version_id"])
        self.ingest(self.receipt)
        self.assertEqual({r["version_id"] for r in self.store.current_chunks()}, {update["version_id"]})
        self.assertEqual(self.store.stats()["versions"], 2)

    def test_damaged_archive_preserves_the_current_version(self):
        self.ingest(self.receipt)
        before = list(self.store.current_chunks())
        (self.data / self.receipt["raw_path"]).write_bytes(self.body + b"<!-- changed -->")
        self.assertEqual(self.ingest(self.receipt)["status"], "failed")
        self.assertEqual(list(self.store.current_chunks()), before)
        self.assertEqual(self.store.stats()["failed_attempts"], 1)
