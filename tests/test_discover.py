"""Check the update plan against archived listings without network requests."""

from pathlib import Path
import unittest

from swpurag.discover import ADMISSIONS, CURRENT_MANIFESTS, LIBRARY, detail_samples, make_plan, read_json, read_listing


ROOT = Path(__file__).resolve().parents[1]
LIBRARY_NOTICE = "https://lib.swpu.edu.cn/1849.8080/noticex/"


class DiscoveryPlanTest(unittest.TestCase):
    def read_plan(self, column, manifests, **options):
        rows = read_listing(ROOT / "data", ROOT / column.records / "listing.json", column)
        return {row["url"]: row for row in make_plan(rows, manifests, column, **options)}

    def test_current_manifests_exclude_existing_html_and_pdf_release_pages(self):
        current = [read_json(ROOT / path) for path in CURRENT_MANIFESTS]
        for column in (ADMISSIONS, LIBRARY):
            with self.subTest(column=column.records):
                legacy = self.read_plan(column, current[:1])
                plan = self.read_plan(column, current)
                prior_additions = [url for url, row in legacy.items() if row["decision"] == "fetch"]
                self.assertEqual(len(prior_additions), 2)
                self.assertFalse(detail_samples(plan.values(), column))
                for url in prior_additions:
                    self.assertEqual(plan[url]["decision"], "register")
                    self.assertTrue(plan[url]["existing_sample"])

        admissions = self.read_plan(ADMISSIONS, current)
        release_pages = {doc["source_page"]: doc["id"] for doc in current[0] if "source_page" in doc}
        self.assertTrue(release_pages.keys() <= admissions.keys())
        for page, sample_id in release_pages.items():
            self.assertEqual(admissions[page]["existing_sample"], sample_id)
            self.assertEqual(admissions[page]["decision"], "register")

    def test_library_update_keeps_review_distinct_from_one_new_article(self):
        current = [read_json(ROOT / path) for path in CURRENT_MANIFESTS]
        review = LIBRARY_NOTICE + "20261019.html"
        admitted = LIBRARY_NOTICE + "20250922.html"
        new = LIBRARY_NOTICE + "20260413.html"
        plan = self.read_plan(LIBRARY, current, review=review, new=new, new_reason="核对部分区域的开放时间调整")
        self.assertEqual(plan[review]["decision"], "review")
        self.assertEqual(plan[admitted]["decision"], "register")
        self.assertEqual(plan[new]["decision"], "fetch")
        self.assertEqual([item["url"] for item in detail_samples(plan.values(), LIBRARY)], [review, new])
        with self.assertRaisesRegex(ValueError, "at most one new"):
            detail_samples(list(plan.values()) + [{"decision": "fetch", "url": LIBRARY_NOTICE + "20261101.html"}], LIBRARY)
        with self.assertRaisesRegex(ValueError, "existing body URL"):
            self.read_plan(LIBRARY, current, review=new)
        with self.assertRaisesRegex(ValueError, "unregistered library article"):
            self.read_plan(LIBRARY, current, new=review, new_reason="重复资料")
        with self.assertRaisesRegex(ValueError, "nonempty --new-reason"):
            self.read_plan(LIBRARY, current, new=new)


if __name__ == "__main__":
    unittest.main()
