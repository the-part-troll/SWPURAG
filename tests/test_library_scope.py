"""Verify date and building boundaries with the five archived library pages."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from swpurag.answer import AnswerError, answer_library, answer_question, prepare_retrieval, validate_answer
from swpurag.ingest import import_capture
from swpurag.library_scope import search_library
from swpurag.store import Store


ROOT = Path(__file__).resolve().parents[1]


class LibraryScopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = json.loads((ROOT / "samples/pages.json").read_text(encoding="utf-8-sig"))
        captures = json.loads((ROOT / "samples/captures.json").read_text(encoding="utf-8-sig"))
        by_url = {row["url"]: row for row in captures}
        cls.store = Store(":memory:", data_dir=ROOT / "data")
        for sample in manifest:
            if sample.get("topic") == "library":
                result = import_capture(cls.store, sample, by_url[sample["url"]], ROOT / "data")
                if result["status"] != "new":
                    cls.store.db.close()
                    raise AssertionError(result)

    @classmethod
    def tearDownClass(cls):
        cls.store.db.close()

    def search(self, question):
        # 固定参考日，确保相对日期和省略年份的查询可以重复验证。
        return search_library(self.store, question, 5, today="2026-11-13")

    def test_temporary_end_date_is_inclusive(self):
        hits, scope = self.search("12月18日成都二期图书馆晚上几点关门？")
        self.assertEqual(scope["date_source"], "assumed_year")
        self.assertEqual(scope["date"], "2026-12-18")
        self.assertIn("22:30", hits[0]["text"])
        hits, scope = self.search("2026年12月19日成都分馆几点关门？")
        self.assertEqual(scope["notice_kind"], "regular")
        self.assertTrue(hits)
        self.assertTrue(all("22:30" not in hit["text"] for hit in hits))
        hits, scope = self.search("成都分馆2026年12月19日还按延长后的时间关门吗？")
        self.assertTrue(scope["no_applicable_extension"])
        self.assertTrue(all("22:30" not in hit["text"] for hit in hits))

    def test_extension_period_uses_its_own_year_without_an_arrival_date(self):
        hits, scope = self.search('成都分馆2026年延时开放到22:30的安排，有效期最后一天是哪日？')
        self.assertEqual(scope['extension_period']['year'], 2026)
        self.assertIsNone(scope['clarification'])
        self.assertEqual([r['effective_to'] for r in hits], ['2026-12-18'])
        with Store(':memory:', data_dir=ROOT / 'data') as trial:
            self.store.db.backup(trial.db)
            folder = ROOT / 'samples/library-discovery'
            sample = next(r for r in json.loads((folder / 'pages.json').read_text(encoding='utf-8'))
                          if r['id'] == 'library-chengdu-2025-autumn-extension')
            receipt = next(r for r in json.loads((folder / 'captures.json').read_text(encoding='utf-8'))
                           if r['url'] == sample['url'])
            self.assertEqual(import_capture(trial, sample, receipt, ROOT / 'data')['status'], 'new')
            hits, scope = search_library(trial, '成都分馆2025年延时到22:30持续到哪天？')
            self.assertEqual([r['effective_to'] for r in hits], ['2025-12-20'])
            self.assertTrue(all(r['url'].endswith('20251020.html') for r in hits))

    def test_period_and_a_separate_visit_date_use_distinct_announcements(self):
        folder = ROOT / 'samples/library-discovery'
        sample = next(r for r in json.loads((folder / 'pages.json').read_text(encoding='utf-8'))
                      if r['id'] == 'library-chengdu-2026-autumn-holiday')
        receipt = next(r for r in json.loads((folder / 'captures.json').read_text(encoding='utf-8'))
                       if r['url'] == sample['url'])
        with Store(':memory:', data_dir=ROOT / 'data') as trial:
            self.store.db.backup(trial.db)
            self.assertEqual(import_capture(trial, sample, receipt, ROOT / 'data')['status'], 'new')
            hits, scope = search_library(trial, '2026年成都总馆秋季延时到哪天？10月2日总馆开放吗？')
            self.assertEqual(len(scope['library_parts']), 2)
            self.assertEqual({r['url'].rsplit('/', 1)[-1] for r in hits}, {'20261019.html', '20260915.html'})
            self.assertEqual(scope['library_parts'][1]['scope']['date'], '2026-10-02')
            self.assertEqual(scope['library_parts'][1]['scope']['hours_schedule']['成都总馆'], 'closed')

    def test_earlier_anchor_cannot_use_a_later_extension_as_its_answer(self):
        with patch('swpurag.answer.request_model') as request:
            answer = answer_question(self.store, '2026年9月1日那次成都总馆延时到哪天？', 'scoped')
        request.assert_not_called()
        self.assertEqual(answer['status'], 'insufficient')
        self.assertIn('2026-09-01', answer['follow_up'])
        self.assertIn('不包含题设2026-09-01', answer['claims'][0]['text'])
        self.assertIn('2026-10-19', answer['claims'][0]['text'])

    def test_summer_row_lists_only_main_and_cannot_supply_branch_opening_hours(self):
        # 完整表格只列总馆的日期，分馆未安排开放，不能把总馆的钟点套给分馆。
        hits, scope = self.search("2026年8月1日成都分馆几点关门？")
        self.assertEqual([row['locator']['paragraph'] for row in hits], [6])
        self.assertEqual(scope['hours_schedule']['成都分馆'], 'not_scheduled')
        hits, scope = self.search("2026年8月1日成都校区图书馆几点关门？")
        self.assertFalse(hits)
        self.assertTrue(scope["clarification"])
        hits, scope = self.search("2026年8月1日成都一期图书馆几点关门？")
        self.assertEqual(scope["building"], "成都总馆")
        self.assertIn("9:00-21:00", hits[0]["text"])

    def test_single_day_omission_answer_requires_a_selected_complete_applicable_row(self):
        query = '2026年8月25日，暑假通知里成都二期图书馆具体几点开？'
        hits, scope = self.search(query)
        row = dict(hits[0], id=1)
        response = dict(status='answered', claims=[dict(
            text='按该通知，8月25日成都二期未安排开放，因此没有公布当天的分馆开馆时间。',
            citations=[dict(id=1, quote=row['text'])])], follow_up='')
        with patch('swpurag.answer.request_model', return_value=('mock', response)) as model:
            result = answer_library(query, scope, [row])
        self.assertEqual(result['status'], 'answered')
        self.assertIn('只有这一恢复情形', model.call_args.args[2])
        self.assertIn('没有公布当天该馆开馆时间', model.call_args.args[2])
        self.assertEqual(result['claims'][0]['citations'][0]['quote'], row['text'])

        # 范围标记、残缺正文及日期不匹配都不能替代实际入选整行。
        variants = [([], scope), ([dict(row, text='总馆\n9:00-21:00')], scope),
                    ([row], dict(scope, date='2026-08-31')),
                    ([dict(row, text=row['text'].replace('\n总馆\n', '\n总馆、分馆\n'))], scope),
                    ([row], dict(scope, building='成都总馆', hours_schedule={'成都总馆': 'not_scheduled'}))]
        for selected, selected_scope in variants:
            with self.subTest(selected=selected), patch('swpurag.answer.request_model') as model:
                result = answer_library(query, selected_scope, selected)
            model.assert_not_called()
            self.assertEqual(result['status'], 'insufficient')
            self.assertFalse(result['claims'])
        self.assertFalse(scope['unsupported'])
        query = '2026年8月31日，暑假通知里成都二期图书馆具体几点开？'
        hits, regular_scope = self.search(query)
        regular = dict(hits[0], id=1)
        response = dict(status='answered', claims=[dict(text='分馆常规8:00至22:00开放。',
                        citations=[dict(id=1, quote='8:00--22:00')])], follow_up='')
        with patch('swpurag.answer.request_model', return_value=('mock', response)):
            result = answer_library(query, regular_scope, [regular])
        self.assertIn('未被现有归档的暑期开放表覆盖', result['scope_note'])
        self.assertNotIn('未安排开放', str(result['claims']))

    def test_dropped_omission_row_keeps_other_dates_and_service_answers(self):
        query = '2026暑假成都分馆20:30接人，8月26日和27日哪天能等？查收查引怎么预约？'
        hits, scope = self.search(query)
        selected = [dict(row, id=i) for i, row in enumerate(hits, 1) if row['locator']['paragraph'] != 6]

        def request(question, evidence, prompt, subquestions=(), query_scope=None):
            self.assertEqual(query_scope['hours_by_date']['2026-08-26']['成都分馆']['aspect'], 'unconfirmed')
            opened = next(row for row in evidence if '8月27日' in row['text'])
            return 'mock', dict(status='answered', claims=[dict(text='8月27日分馆8:00–22:00开放。',
                citations=[dict(id=opened['id'], quote=opened['text'])])], follow_up='')

        with patch('swpurag.answer.request_model', side_effect=request):
            result = answer_library(query, scope, selected)
        self.assertEqual(result['status'], 'insufficient')
        self.assertTrue(result['claims'])
        self.assertIn('2026-08-26', result['follow_up'])

    def test_loan_policy_and_method_use_two_distinct_evidence_rows(self):
        hits, scope = self.search("我是研究生，在成都图书馆借的书能续几次、每次多久，在哪里操作？")
        self.assertEqual(scope["reader_group"], "graduate")
        self.assertEqual(len(hits), 2)
        self.assertTrue(any("每次续借期30天" in hit["text"] for hit in hits))
        self.assertTrue(any("进行续借操作" in hit["text"] for hit in hits))
        self.assertFalse(any("可续借1次" in hit["text"] for hit in hits))

    def test_two_readers_and_not_overdue_do_not_select_a_holiday_extension(self):
        question = ('成都校区图书馆我是本科生，室友是研究生。我们各续过一次，'
                    '还没超期，没有其他限制，还能各续一次吗？')
        hits, scope = self.search(question)
        self.assertEqual({hit['locator']['paragraph'] for hit in hits}, {2, 5})
        self.assertEqual(set(scope['reader_groups']), {'undergraduate', 'graduate'})
        self.assertIsNone(scope['clarification'])
        self.assertNotIn('loan_dates', scope)

    def test_hours_clarification_collects_missing_conditions_and_preserves_clock(self):
        for question, location, day in (
            ('我下班到学校图书馆大概要晚上十点二十，还能进去吗？我两个校区都有可能去，哪天去也还没定。', True, True),
            ('成都总馆22:20还能进去吗？哪天还没定。', False, True),
            ('2026年12月18日22:20去成都图书馆，还没决定去总馆还是分馆，能进去吗？', True, False),
        ):
            with self.subTest(question=question):
                hits, scope = self.search(question)
                self.assertFalse(hits)
                self.assertIn('22:20', scope['clarification'])
                self.assertEqual(any(word in scope['clarification'] for word in ('总馆', '校区')), location)
                self.assertEqual('哪一天' in scope['clarification'], day)

    def test_one_uncertain_reader_differs_from_rule_comparison(self):
        hits, scope = self.search('成都图书馆普通图书已续过一次，我不确定我是本科生还是研究生，还能再续吗？')
        self.assertFalse(hits)
        self.assertTrue(scope['reader_identity_uncertain'])
        self.assertIn('本人', scope['reader_clarification'])
        hits, scope = self.search('比较成都图书馆本科生和研究生的续借规则，各可续几次、多久？')
        self.assertEqual({row['locator']['paragraph'] for row in hits}, {2, 5})
        self.assertNotIn('reader_identity_uncertain', scope)

    def test_hours_gap_reader_question_and_known_loan_answer_are_all_preserved(self):
        question = '2026年6月20日成都总馆几点开门？我和室友都续借过一次，我是本科生，我们还能再续吗？'
        hits, scope = search_library(self.store, question, holiday_periods=[('2026-06-19', '2026-06-21')])
        evidence = [dict(row, id=i) for i, row in enumerate(hits, 1)]
        loan = next(row for row in evidence if row['locator']['paragraph'] == 2
                    and row['locator'].get('library_scope', {}).get('loan_aspect') == 'renewal_rule')
        response = dict(status='answered', claims=[dict(text='本科生已续过一次，不能再续。',
                        citations=[dict(id=loan['id'], quote='可续借1次')])], follow_up='')
        with patch('swpurag.answer.request_model', return_value=('mock', response)):
            answer = answer_library(question, scope, evidence)
        self.assertEqual(answer['status'], 'insufficient')
        self.assertEqual(len(answer['claims']), 1)
        self.assertIn('2026-06-20', answer['follow_up'])
        self.assertIn('开放公告', answer['follow_up'])
        self.assertIn('另一位', answer['follow_up'])

    def test_unknown_second_reader_keeps_the_known_readers_evidence(self):
        hits, scope = self.search('成都图书馆我是本科生，室友身份还没说，我们各续过一次还能再续吗？')
        self.assertEqual([hit['locator']['paragraph'] for hit in hits], [2])
        self.assertIn('另一位', scope['reader_clarification'])
        self.assertIsNone(scope['clarification'])

    def test_document_delivery_and_authentication_each_keep_a_slot(self):
        hits, scope = self.search('成都图书馆数据库在校外如何认证？进去仍拿不到全文怎么办？')
        self.assertEqual([hit['locator']['paragraph'] for hit in hits], [23, 28])
        self.assertEqual(scope['services'], ['electronic_access', 'document_delivery'])

    def test_return_visit_background_does_not_request_reader_permissions(self):
        hits, scope = self.search('2026年4月5日下午去成都总馆还书，有针对清明的开放公告吗？')
        self.assertEqual(scope['services'], ['hours'])
        self.assertIsNone(scope['clarification'])
        self.assertNotIn('loan_dates', scope)

    def test_off_campus_authentication_does_not_assume_a_reader_group_or_account_access(self):
        question = "成都校区图书馆的知网，我在校外用自己的账号能登录吗？有哪些认证方式？"
        hits, scope = self.search(question)
        self.assertEqual(scope["services"], ["electronic_access"])
        self.assertIsNone(scope["reader_group"])
        self.assertIsNone(scope["clarification"])
        self.assertEqual([hit["locator"]["paragraph"] for hit in hits], [23])
        self.assertIn("个人账号权限", scope["unsupported"][0])
        hits, scope = self.search("我的账号在校外能登录成都校区图书馆的知网吗？")
        self.assertFalse(hits)
        self.assertIn("个人账号权限", scope["unsupported"][0])

    def test_reading_hours_and_self_service_are_independent_during_an_extension(self):
        query = "2026年11月16日成都总馆能读到22:20吗？还可以用自助还书机还书吗？"
        hits, scope = self.search(query)
        self.assertEqual(scope["services"], ["hours", "devices"])
        self.assertEqual([hit["locator"]["paragraph"] for hit in hits], [2])
        self.assertIn("22:30", hits[0]["text"])
        self.assertIsNone(scope["clarification"])
        self.assertIn("22:20", scope["unsupported"][0])
        hits, scope = self.search("2026年11月16日成都总馆22:20能用自助还书机还书吗？")
        self.assertEqual(scope["services"], ["devices"])
        self.assertFalse(hits)
        self.assertIn("自助还书机是否可用", scope["unsupported"][0])

    def test_uncertain_copy_checkout_clarifies_and_cites_the_conditional_rule(self):
        query = "成都总馆那份资料不确定是普通借阅还是外借复印，能再留十天吗？"
        with patch("swpurag.answer.request_model") as request:
            answer = answer_question(self.store, query, "scoped")
        request.assert_not_called()
        self.assertEqual(answer["status"], "clarify")
        self.assertIn("读者类别和当前借期", answer["follow_up"])
        self.assertEqual([row["locator"]["paragraph"] for row in answer["evidence"]], [9])
        self.assertIn("当天闭馆前归还", answer["claims"][0]["citations"][0]["quote"])

    def test_colloquial_renewal_count_is_separate_from_the_mobile_entry(self):
        hits, scope = self.search("本科生在成都总馆借的书还能续上几回？在手机上去哪个入口？")
        self.assertEqual(scope["reader_group"], "undergraduate")
        self.assertEqual(
            [(hit["locator"]["paragraph"], hit["locator"]["library_scope"]["loan_aspect"]) for hit in hits],
            [(18, "renewal_method"), (2, "renewal_rule")],
        )
        hits, scope = self.search("成都总馆借的书，手机上到哪儿点续借？")
        self.assertIsNone(scope["clarification"])
        self.assertEqual([hit["locator"]["paragraph"] for hit in hits], [18])

    def test_dated_numeric_book_and_letter_category_keep_their_own_regions(self):
        hits, scope = self.search('成都总馆一本1996年出的、索书号全是数字的旧书，另一本D类中文法律书，在哪层能借走吗？')
        self.assertEqual([row['locator']['paragraph'] for row in hits], [2, 16])
        self.assertTrue(hits[0]['collection_conditions']['applicable'])
        self.assertIsNone(scope['clarification'])
        hits, scope = self.search('成都总馆一本2001年出版、索书号全是数字的书，应该去A107吗，能借走吗？')
        self.assertFalse(hits[0]['collection_conditions']['applicable'])
        self.assertTrue(scope['unsupported'])
        # 同一本书的出版年不能从问句另一册中借用。
        hits, _ = self.search('成都总馆一本1996年出的D类书，另一本2001年出版、索书号全是数字的旧书，在哪层能借走吗？')
        self.assertFalse(hits[0]['collection_conditions']['applicable'])

    def test_branch_politics_collection_keeps_its_own_access_rule(self):
        hits, scope = self.search('成都分馆的D类中文政治法律图书在哪层，能借走吗？')
        self.assertEqual({row['locator']['paragraph'] for row in hits}, {24, 25})
        self.assertIn('均不外借', next(row['text'] for row in hits if row['locator']['paragraph'] == 24))
        self.assertIsNone(scope['clarification'])

    def test_paper_reference_location_and_specific_record_are_separate(self):
        hits, scope = self.search('成都校区的纸本标准规范一般收藏在哪里？')
        self.assertEqual([row['locator']['paragraph'] for row in hits], [2])
        self.assertFalse(scope['unsupported'])
        hits, scope = self.search('成都校区哪里能翻纸本标准规范？2021年印的那一版今天在架吗？')
        self.assertEqual([row['locator']['paragraph'] for row in hits], [2, 18])
        self.assertEqual(scope['date'], '2026-11-13')
        self.assertTrue(scope['unsupported'])
        self.assertIsNone(scope['clarification'])

    def test_collection_location_and_lending_use_the_same_building_area(self):
        for building, paragraphs in (("二期", {28, 29}), ("一期", {17})):
            with self.subTest(building=building):
                hits, scope = self.search(f"成都{building}图书馆的 TP 图书在哪一层哪个阅览区？能外借吗？")
                self.assertEqual(scope["services"], ["collections"])
                self.assertEqual({hit["locator"]["paragraph"] for hit in hits}, paragraphs)
                self.assertTrue(all(hit["locator"]["library_scope"]["building"] == scope["building"]
                                    for hit in hits))
        hits, scope = self.search("成都二期图书馆的 TZ 类图书在哪一层？能外借吗？")
        self.assertFalse(hits)
        self.assertTrue(scope["unsupported"])

    def test_summer_table_omission_is_date_bounded_and_appointment_is_independent(self):
        for days in ('8月26日和27日', '8月27日和26日'):
            with self.subTest(days=days):
                hits, scope = self.search(f'2026暑假成都分馆20:30接人，{days}哪天能等？查收查引怎么预约？')
                self.assertEqual({r['locator']['paragraph'] for r in hits}, {6, 7, 10})
                self.assertEqual(scope['hours_by_date']['2026-08-26']['成都分馆']['aspect'], 'not_scheduled')
                self.assertEqual(scope['hours_by_date']['2026-08-27']['成都分馆']['aspect'], 'published_notice')
                self.assertIsNone(scope['clarification'])
        hits, scope = self.search('2026年8月26日20:30成都总馆开放吗？')
        self.assertEqual([r['locator']['paragraph'] for r in hits], [6])
        self.assertNotIn('not_scheduled', str(scope))
        hits, scope = self.search('2026年8月31日20:30成都分馆开放吗？')
        self.assertEqual(scope['hours_schedule']['成都分馆'], 'regular_fallback')
        self.assertEqual([r['locator']['paragraph'] for r in hits], [23])

    def test_research_appointment_does_not_require_a_visit_date_or_building(self):
        evidence, routes, scopes = prepare_retrieval(
            self.store, '2026年暑假通知里查收查引怎么预约，电话多少？')
        self.assertEqual(list(routes), ['library'])
        self.assertEqual([r['locator']['paragraph'] for r in evidence], [10])
        self.assertIn('83032466', evidence[0]['text'])
        self.assertIsNone(scopes['library']['clarification'])

    def test_collection_uses_archived_column_boundaries_for_exact_categories(self):
        for term, quote in (("建筑科学", "TU 建筑科学"), ("TU", "TU 建筑科学"),
                            ("TH", "TH 机械、仪表工业"), ("数理科学和化学", "O 数理科学和化学")):
            with self.subTest(term=term):
                hits, scope = self.search(f"成都二期图书馆的{term}类书在哪层，能借走吗？")
                by_paragraph = {hit["locator"]["paragraph"]: hit for hit in hits}
                self.assertEqual(set(by_paragraph), {30, 31})
                self.assertIn("均不外借", by_paragraph[30]["text"])
                self.assertEqual(by_paragraph[31]["collection_items"], [quote])
                self.assertIn(quote, by_paragraph[31]["text"])
                self.assertIsNone(scope["clarification"])
        hits, scope = self.search("成都二期图书馆的科学类图书在哪层，能借走吗？")
        self.assertFalse(hits)
        self.assertIn("具体类别或索书号", scope["clarification"])

    def test_collection_answer_receives_both_paragraphs_and_checks_quote_length(self):
        def request(question, evidence, prompt, *args):
            by_text = {item["text"]: item["id"] for item in evidence}
            floor = "3楼\n收藏以中图法分类的下列图书，每种图书收藏1册，均不外借。"
            category = next(text for text in by_text if "TP 计算机技术" in text)
            self.assertEqual(len(evidence), 2)
            self.assertIn("完整分类项", prompt)
            self.assertIn(["TP 计算机技术"], [item.get("collection_items") for item in evidence])
            self.assertEqual(category, "TP 计算机技术")
            return "mock", {"status": "answered", "follow_up": "", "claims": [{
                "text": "成都二期三楼所列的 TP 计算机技术类图书不外借。",
                "citations": [{"id": by_text[floor], "quote": floor},
                              {"id": by_text[category], "quote": "TP 计算机技术"}],
            }]}

        with patch("swpurag.answer.request_model", side_effect=request):
            answer = answer_question(self.store, "成都二期图书馆的 TP 图书在哪一层？能外借吗？", "scoped")
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(len(answer["claims"][0]["citations"]), 2)
        # 位置或分类的单个短标签依然不能独立作为引文。
        for citation, short in zip(answer["claims"][0]["citations"], ("3楼", "TP")):
            candidate = dict(answer, claims=[{"text": answer["claims"][0]["text"],
                                              "citations": [dict(citation, quote=short)]}])
            with self.subTest(short=short), self.assertRaisesRegex(AnswerError, "引用摘录长度无效"):
                validate_answer(candidate, answer["evidence"])

    def test_collection_short_label_expands_only_from_the_correct_source(self):
        question = "成都二期图书馆的 TH 类书在哪一层，能借走吗？"

        def request(text, evidence, prompt, *args):
            floor = next(item for item in evidence if "均不外借" in item["text"])
            return "mock", {"status": "answered", "follow_up": "", "claims": [{
                "text": "该馆藏在四楼，不能外借。",
                "citations": [{"id": floor["id"], "quote": short}],
            }]}

        for short, status in (("4楼", "answered"), ("1楼", "unavailable")):
            with self.subTest(short=short), patch("swpurag.answer.request_model", side_effect=request):
                answer = answer_question(self.store, question, "scoped")
                self.assertEqual(answer["status"], status)
                if status == "answered":
                    self.assertIn("均不外借", answer["claims"][0]["citations"][0]["quote"])

    def test_public_hours_never_substitute_for_realtime_or_other_campus(self):
        for question in ("成都总馆今晚还剩多少个自习座位？", "南充分馆平时几点开？"):
            with self.subTest(question=question):
                hits, scope = self.search(question)
                self.assertFalse(hits)
                self.assertTrue(scope["unsupported"])

    def test_relative_dates_and_regular_schedule(self):
        hits, scope = self.search("成都总馆明晚几点关门？")
        self.assertEqual(scope["date"], "2026-11-14")
        self.assertEqual(scope["date_source"], "relative")
        self.assertIn("22:30", hits[0]["text"])
        hits, scope = self.search("成都总馆平时几点开到几点，周日也能用自助借还机吗？")
        self.assertEqual(scope["date_source"], "regular")
        self.assertIn("所有开馆时间提供自动借还仪借还服务", hits[0]["text"])

    def test_colloquial_regular_hours_do_not_mask_an_extension(self):
        hits, scope = self.search("明辨楼 F 区的图书馆平常几点关门？")
        self.assertEqual(scope["date_source"], "regular")
        self.assertEqual([hit["locator"]["paragraph"] for hit in hits], [23])
        hits, scope = self.search("听说成都二期图书馆比平常多开一会，晚上还能待到几点？")
        self.assertFalse(hits)
        self.assertIn("哪一天", scope["clarification"])
        hits, scope = self.search("12月18日成都二期图书馆会不会比平常晚关门？")
        self.assertEqual(scope["notice_kind"], "temporary")
        self.assertIn("22:30", hits[0]["text"])

    def test_holiday_periods_select_closure_or_regular_hours_for_the_day(self):
        manifest_path = ROOT / "samples/library-discovery/pages.json"
        capture_path = ROOT / "samples/library-discovery/captures.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        captures = json.loads(capture_path.read_text(encoding="utf-8-sig"))
        by_url = {row["url"]: row for row in captures}
        holiday = next(sample for sample in manifest if sample["id"] == "library-chengdu-2026-autumn-holiday")
        receipt = by_url[holiday["url"]]
        with Store(":memory:") as trial:
            self.store.db.backup(trial.db)
            self.assertEqual(import_capture(trial, holiday, receipt, ROOT / "data")["status"], "new")

            hits, scope = search_library(trial, "2026年10月2日成都一期图书馆几点开门？")
            self.assertEqual(scope["hours_schedule"], {"成都总馆": "closed"})
            self.assertEqual([(hit["url"], hit["locator"]["paragraph"]) for hit in hits], [(holiday["url"], 2)])

            hits, scope = search_library(trial, "2026年9月26日成都二期图书馆几点开门？")
            self.assertEqual(scope["hours_schedule"], {"成都分馆": "regular_resume"})
            self.assertEqual([hit["locator"]["paragraph"] for hit in hits], [2, 23])

            hits, scope = search_library(trial, "2026年10月16日成都一期图书馆几点开门？")
            self.assertEqual(scope["hours_schedule"], {"成都总馆": "regular_fallback"})
            self.assertEqual([hit["locator"]["paragraph"] for hit in hits], [1])

            # 重放错误的范围标注时，已导入的可用版本仍应生效。
            periods = holiday["chunk_scopes"][0]["scope"]["hours_periods"]
            periods[0]["effective_to"] = periods[1]["effective_from"]
            result = import_capture(trial, holiday, receipt, ROOT / "data")
            self.assertEqual(result["status"], "failed")
            self.assertIn("non-overlapping", result["error"])
            hits, scope = search_library(trial, "2026年10月2日成都一期图书馆几点开门？")
            self.assertEqual(scope["hours_schedule"], {"成都总馆": "closed"})
            self.assertEqual([hit["url"] for hit in hits], [holiday["url"]])

    def test_regular_fallback_explains_archive_coverage_after_citation_validation(self):
        # 模型只引用常规表，用系统查询范围补充无法核验当日变更的说明。
        response = {"status": "answered", "claims": [{"text": "成都一期图书馆的常规开放时间是8:00至22:00。",
                                                        "citations": [{"id": 1, "quote": "8:00--22:00"}]}],
                    "follow_up": ""}
        with patch("swpurag.answer.request_model", return_value=("mock", response)) as request:
            answer = answer_question(self.store, "2026年10月16日成都一期图书馆晚上几点关门？")
        self.assertEqual(answer["status"], "answered")
        self.assertEqual(answer["claims"], response["claims"])
        self.assertIn("现有归档未找到成都总馆在2026-10-16适用的临时开放安排", answer["scope_note"])
        self.assertNotIn("10月16日", request.call_args.args[0])
        self.assertNotIn("date", request.call_args.args[4])
