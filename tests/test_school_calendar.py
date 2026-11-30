"""Check archived school calendar boundaries and separation from library evidence."""

from datetime import date
from pathlib import Path
import unittest
from unittest.mock import patch

from swpurag.answer import answer_question, prepare_retrieval
from swpurag.evaluate import read_json
from swpurag.ingest import import_capture
from swpurag.library_scope import _query_date
from swpurag.store import Store
from swpurag.topics import topic_questions


ROOT = Path(__file__).resolve().parents[1]


class SchoolCalendarTest(unittest.TestCase):
    def test_summer_audiences_and_student_registration_keep_distinct_paragraphs(self):
        folder = ROOT / 'samples/calendar-column'
        sample = next(row for row in read_json(folder / 'pages.json') if row['id'] == 'school-calendar-2025-summer')
        receipt = next(row for row in read_json(folder / 'captures.json') if row['url'] == sample['url'])
        self.assertEqual(import_capture(self.store, sample, receipt, ROOT / 'data')['status'], 'new')
        question = '核对学校2025年暑期通知，学生和教职工7月8日、8月25日都在暑假或轮休内吗？'
        evidence, questions, scopes = prepare_retrieval(self.store, question)
        self.assertEqual(list(questions), ['school_calendar'])
        self.assertEqual({r['locator']['paragraph'] for r in evidence}, {4, 5})
        self.assertEqual(set(scopes['school_calendar']['audiences']), {'学生', '教职工'})
        evidence, _, scope = prepare_retrieval(self.store, '学校2025年暑假后学生哪天报到注册，哪天正式行课？')
        self.assertEqual([r['locator']['paragraph'] for r in evidence], [4])
        self.assertFalse(scope['school_calendar']['unsupported'])

    def test_forgotten_screenshot_year_clarifies_but_explicit_year_retrieves(self):
        evidence, _, scope = prepare_retrieval(self.store, '国庆后周六回校上课的截图，我忘记是哪个学年的了。')
        self.assertFalse(evidence)
        self.assertIn('年份', scope['school_calendar']['clarification'])
        evidence, _, scope = prepare_retrieval(self.store, '2026年国庆后哪个周六正常上班上课？')
        self.assertEqual([r['locator']['paragraph'] for r in evidence], [4])
        self.assertNotIn('clarification', scope['school_calendar'])

    def test_shared_month_lists_and_reversed_order_keep_all_three_days(self):
        for days in ('9月25、26、27日', '9月27、25、26日'):
            with self.subTest(days=days):
                question = f'2026年{days}哪些能去成都总馆，要求学校放假且总馆开放？'
                evidence, questions, scopes = prepare_retrieval(self.store, question)
                self.assertEqual(set(questions), {'school_calendar', 'library'})
                self.assertEqual(len(evidence), 2)
                schedules = scopes['library']['hours_by_date']
                self.assertEqual(set(schedules), {'2026-09-25', '2026-09-26', '2026-09-27'})
                self.assertEqual(schedules['2026-09-25']['成都总馆']['aspect'], 'closed')
                self.assertEqual(schedules['2026-09-26']['成都总馆']['aspect'], 'regular_resume')
                self.assertEqual(schedules['2026-09-27']['成都总馆']['aspect'], 'regular_resume')

    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        for folder in ("school-calendar", "library-discovery"):
            directory = ROOT / "samples" / folder
            receipts = {row["url"]: row for row in read_json(directory / "captures.json")}
            sample = read_json(directory / "pages.json")[0]
            imported = import_capture(self.store, sample, receipts[sample["url"]], ROOT / "data")
            self.assertEqual(imported["status"], "new")

    def test_same_day_is_shared_and_explicit_dates_are_preserved(self):
        for library_text, library_day in (
            ("成都一期图书馆开门吗？", "2026-10-04"),
            ("2026 年 10 月 2 日成都一期图书馆开门吗？", "2026-10-02"),
        ):
            with self.subTest(library_text=library_text):
                question = "2026 年 10 月 4 日学校还放假吗？" + library_text
                evidence, _, scopes = prepare_retrieval(self.store, question)
                self.assertEqual(scopes["school_calendar"]["date"], "2026-10-04")
                self.assertEqual(scopes["library"]["date"], library_day)
                self.assertEqual([(row["evidence_topic"], row["locator"]["paragraph"]) for row in evidence],
                                 [("school_calendar", 4), ("library", 2)])
        questions = topic_questions("2026年国庆哪两天调休上课，另外10月4日成都一期图书馆开门吗？")
        self.assertNotIn("10月4日", questions["school_calendar"])

    def test_unpunctuated_mix_keeps_two_topics_but_holiday_condition_does_not(self):
        mixed = "2026 年 10 月 4 日学校还放假吗成都一期图书馆开门吗"
        evidence, questions, _ = prepare_retrieval(self.store, mixed)
        self.assertEqual(list(questions), ["school_calendar", "library"])
        self.assertEqual([row["evidence_topic"] for row in evidence], list(questions))
        _, questions, scope = prepare_retrieval(self.store, "学校放假时，成都一期图书馆开门吗")
        self.assertEqual(list(questions), ["library"])
        self.assertTrue(scope["library"]["clarification"])

    def test_retest_request_routes_but_retest_background_does_not(self):
        question = ("2026年10月7日还是西南石油大学的国庆假期吗？同一天成都二期图书馆早上几点能进去？"
                    "我想把西南石油大学2027年硕士复试记到日历上，能告诉我确切日期吗？")
        topics = topic_questions(question)
        self.assertEqual(list(topics), ["school_calendar", "library", "admissions"])
        self.assertIn("2026年10月7日", topics["library"])
        self.assertNotIn("2027年", topics["library"])
        background = "我在准备西南石油大学2027年硕士复试，想找地方看书。2026年10月1日成都二期图书馆进得去吗？"
        evidence, routed, scope = prepare_retrieval(self.store, background)
        self.assertEqual(list(routed), ["library"])
        self.assertEqual(scope["library"]["date"], "2026-10-01")
        self.assertEqual(scope["library"]["hours_schedule"], {"成都分馆": "closed"})
        self.assertEqual([(hit["url"].rsplit("/", 1)[-1], hit["locator"]["paragraph"]) for hit in evidence],
                         [("20260915.html", 2)])

    def test_same_calendar_day_inherits_month_and_day_but_respects_last_year(self):
        question = "2026 年 10 月 4 日学校还放假吗？去年同一天成都一期图书馆开门吗？"
        library = topic_questions(question)["library"]
        self.assertEqual(_query_date(library, date(2026, 11, 15)), ("2025-10-04", "relative", None))
        uncertain = "2026 年国庆学校放哪几天假？去年同一天成都一期图书馆开门吗？"
        evidence, _, scope = prepare_retrieval(self.store, uncertain)
        self.assertTrue(scope["library"]["clarification"])
        self.assertEqual([row["evidence_topic"] for row in evidence], ["school_calendar"])

    def test_compare_years_cites_only_the_available_year(self):
        evidence, _, scope = prepare_retrieval(self.store, "2025 和 2026 年国庆各放几天")
        self.assertEqual([row["locator"]["calendar_scope"]["year"] for row in evidence], [2026])
        self.assertIn("2025 年国庆节", scope["school_calendar"]["unsupported"][0])

    def test_library_month_day_inherits_only_the_missing_year(self):
        school = "2026年端午学校放哪几天？"
        for query, expected in (("6月20日成都分馆开门吗？", "2026-06-20"),
                                ("2025年10月6日成都分馆开门吗？", "2025-10-06")):
            with self.subTest(query=query):
                library = topic_questions(school + query)["library"]
                self.assertEqual(_query_date(library, date(2027, 11, 15)), (expected, "explicit", None))

    def test_two_date_comparison_reuses_one_library_notice(self):
        question = "2026年国庆我想挑个不用上课、成都总馆又开门的日子。10月6日和10月2日，哪天合适？"
        evidence, topics, scope = prepare_retrieval(self.store, question)
        self.assertEqual(list(topics), ["school_calendar", "library"])
        self.assertEqual([hit["evidence_topic"] for hit in evidence], list(topics))
        daily = scope["library"]["hours_by_date"]
        self.assertEqual(list(daily), ["2026-10-06", "2026-10-02"])
        self.assertEqual([day["成都总馆"]["aspect"] for day in daily.values()], ["regular_resume", "closed"])

    def test_class_schedule_gap_retains_cited_school_arrangement(self):
        reply = {"status": "answered", "follow_up": "", "claims": [{
            "text": "10月10日学校正常上课。",
            "citations": [{"id": 1, "quote": "10月10日（星期六）正常上班上课。"}],
        }]}
        with patch("swpurag.answer.request_model", return_value=("mock", reply)):
            result = answer_question(self.store, "2026年10月10日学校要上课吗？是补星期几的课？", "scoped")
        self.assertEqual(result["status"], "insufficient")
        self.assertIn("补哪天", result["follow_up"])
        self.assertEqual(result["claims"], reply["claims"])

    def test_uncovered_holiday_never_receives_school_or_library_claims(self):
        with patch("swpurag.answer.request_model") as model:
            result = answer_question(self.store, "学校2026年元旦放哪几天假？", "scoped")
        model.assert_not_called()
        self.assertEqual(result["status"], "insufficient")
        self.assertEqual(result["evidence"], [])
