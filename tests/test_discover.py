"""Check the update plan against archived listings without network requests."""

from pathlib import Path
import unittest

from swpurag.discover import (
    ADMISSIONS, CURRENT_MANIFESTS, LIBRARY, SCHOOL_CALENDAR,
    detail_samples, listing_rows, make_plan, read_json, read_listing,
)


ROOT = Path(__file__).resolve().parents[1]
LIBRARY_NOTICE = "https://lib.swpu.edu.cn/1849.8080/noticex/"
CALENDAR_NOTICE = "https://www.swpu.edu.cn/info/1312/"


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

    def test_school_calendar_archive_keeps_listing_dates_and_deduplicates_bodies(self):
        manifests = {path: read_json(ROOT / path) for path in CURRENT_MANIFESTS}
        current = manifests.values()
        new_manifest = SCHOOL_CALENDAR.records / "pages.json"
        plan = self.read_plan(SCHOOL_CALENDAR, current)
        entries = {
            "38638": ("关于2026年春季学期法定节假日安排的通知", "2026-04-23", "school-calendar-2026-spring-holidays"),
            "24828": ("关于2025年暑假放假安排的通知", "2025-07-08", "school-calendar-2025-summer"),
        }
        pages = {page["id"]: page for page in manifests[new_manifest]}
        prior = self.read_plan(SCHOOL_CALENDAR, [manifest for path, manifest in manifests.items()
                                                 if path != new_manifest])
        self.assertEqual([entry["url"] for entry in detail_samples(prior.values(), SCHOOL_CALENDAR)],
                         [CALENDAR_NOTICE + article + ".htm" for article in entries])
        for article, (title, listed_date, sample) in entries.items():
            with self.subTest(article=article):
                entry = plan[CALENDAR_NOTICE + article + ".htm"]
                self.assertEqual(entry["title"], title)
                self.assertEqual(entry["listing_date"], listed_date)
                self.assertNotEqual(entry["listing_date"], pages[sample]["published_at"])
                self.assertNotIn("published_at", entry)
                self.assertEqual(entry["decision"], "register")
                self.assertEqual(entry["existing_sample"], sample)
        self.assertFalse(detail_samples(plan.values(), SCHOOL_CALENDAR))

        review = CALENDAR_NOTICE + "38638.htm"
        reviewed = self.read_plan(SCHOOL_CALENDAR, current, review=review)
        self.assertEqual(reviewed[review]["decision"], "review")
        self.assertEqual([sample["url"] for sample in detail_samples(reviewed.values(), SCHOOL_CALENDAR)], [review])
        with self.assertRaisesRegex(ValueError, "existing body URL"):
            self.read_plan(SCHOOL_CALENDAR, current, review=CALENDAR_NOTICE + "25168.htm")

    def test_school_calendar_discovery_limits_scope_and_plans_only_calendar_notices(self):
        def row(href, title="关于2027年寒假放假安排的通知"):
            return f'<li><a href="{href}">{title}</a><span class="fr">2026年12月20日</span></li>'

        expected_url = CALENDAR_NOTICE + "95001.htm"
        unrelated = CALENDAR_NOTICE + "95002.htm"
        entries = [row("/info/1312/95001.htm"), row(expected_url),
                   row(unrelated, "计划财务处关于2027年寒假工作安排的通知"),
                   row("https://example.org/info/1312/95003.htm"),
                   row("http://www.swpu.edu.cn/info/1312/95004.htm"),
                   row("https://www.swpu.edu.cn.example.org/info/1312/95005.htm"),
                   row("/xgb/tjgz/tjyd/2.htm"), row("/xgb/info/1312/95006.htm"),
                   row("/info/13120/95007.htm"), row("/info/1312/spring.htm"),
                   row("/info/1312/95008.htm?source=xgb"), row("/info/1312/95009.htm#正文"),
                   '<li><ul>' + row("/info/1312/95010.htm") + '</ul></li>']
        html = ('<title>推荐阅读-学工部</title><ul class="other">' + row("/info/1312/95011.htm")
                + '</ul><ul class="list-ul">' + "".join(entries) + '</ul>')
        rows = listing_rows(html.encode("utf-8"), "utf-8", SCHOOL_CALENDAR)
        self.assertEqual([item["url"] for item in rows], [expected_url, unrelated])

        plan = make_plan(rows, [], SCHOOL_CALENDAR)
        self.assertEqual([entry["decision"] for entry in plan], ["fetch", "register"])
        self.assertTrue(plan[0]["reason"])
        self.assertNotIn("existing_sample", plan[0])
        self.assertEqual([sample["url"] for sample in detail_samples(plan, SCHOOL_CALENDAR)], [expected_url])
        with self.assertRaisesRegex(ValueError, "invalid title"):
            listing_rows(html.replace("推荐阅读-学工部", "通知公告").encode("utf-8"), "utf-8", SCHOOL_CALENDAR)


if __name__ == "__main__":
    unittest.main()
