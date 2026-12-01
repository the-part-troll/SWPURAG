"""Protect charter-year provenance and independently scoped library dates."""

from pathlib import Path
from datetime import datetime, timezone, timedelta
import unittest
from unittest.mock import patch

from swpurag.answer import answer_question, prepare_retrieval
from swpurag.ingest import import_capture
from swpurag.qa_eval import read_json
from swpurag.store import Store


ROOT = Path(__file__).resolve().parents[1]


class ExamTimingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Store(':memory:', data_dir=ROOT / 'data')
        cls.addClassCleanup(cls.store.db.close)
        receipts = {r['url']: r for r in read_json(ROOT / 'samples/captures.json')}
        wanted = {'masters-admissions-charter-2027', 'masters-exam-site-5110-2027',
                  'library-chengdu-2026-autumn-extension'}
        for sample in read_json(ROOT / 'samples/pages.json'):
            if sample['id'] in wanted:
                result = import_capture(cls.store, sample, receipts[sample['url']], ROOT / 'data')
                if result['status'] != 'new':
                    raise AssertionError(result)

    def test_business_second_subject_uses_year_and_personal_guide_without_address(self):
        query = '我参加西南石大2027研考5110的初试。业务课（二）哪天几点开考？我具体分到哪栋楼哪间教室？'
        with patch('swpurag.answer.request_model') as model:
            result = answer_question(self.store, query, 'scoped')
        model.assert_not_called()
        self.assertEqual(result['status'], 'insufficient')
        self.assertIn('2026年12月20日14:00', str(result['claims']))
        self.assertIn('楼栋、教室', result['follow_up'])
        self.assertIn('研招网查询考试信息', str(result['claims']))
        self.assertEqual({r['locator']['paragraph'] for r in result['evidence'] if r['rank'] is not None}, {76, 80, 10})

    def test_unique_previous_evening_and_explicit_day_are_separate(self):
        for tail, expected in (
            ('前一晚去成都总馆学到22:25来得及吗？', '2026-12-18'),
            ('我明确在2026年12月17日去成都总馆，能留到22:25吗？', '2026-12-17'),
        ):
            with self.subTest(tail=tail):
                query = '我在西南石大考2027研考，管理类综合能力哪天几点开考？' + tail
                evidence, _, scopes = prepare_retrieval(self.store, query)
                self.assertEqual(scopes['library']['date'], expected)
                self.assertLessEqual(len([r for r in evidence if r['rank'] is not None]), 5)
                self.assertEqual({r['locator']['paragraph'] for r in evidence if r['evidence_topic'] == 'admissions'}, {76, 77})

    def test_non_unique_exam_day_keeps_exam_evidence_and_only_asks_library_date(self):
        query = '西南石大2027研考初试是哪两天？我想前一晚去成都总馆学到22:25，但没确定参加哪一天考试。'
        evidence, _, scopes = prepare_retrieval(self.store, query)
        self.assertEqual([r['locator']['paragraph'] for r in evidence], [76])
        question = scopes['library']['clarification']
        self.assertIn('到馆日期', question)
        self.assertIn('22:25', question)
        self.assertNotIn('哪个馆', question)

    def test_subject_study_background_does_not_turn_library_clock_into_exam_request(self):
        query = '我在准备2027研考管理类综合能力，成都总馆2026年12月18日几点关门？'
        evidence, topics, scopes = prepare_retrieval(self.store, query)
        self.assertEqual(list(topics), ['library'])
        self.assertEqual(scopes['library']['date'], '2026-12-18')
        self.assertTrue(all(r['evidence_topic'] == 'library' for r in evidence))

    def test_undergraduate_course_exam_cannot_use_a_masters_timetable(self):
        with patch('swpurag.answer.request_model') as model:
            result = answer_question(self.store, '本科期末考试的外国语哪天几点开考？', 'scoped')
        model.assert_not_called()
        self.assertEqual(result['status'], 'insufficient')
        self.assertFalse(result['evidence'])
        self.assertIn('期末考试', result['follow_up'])

    def test_tonight_correction_overrides_the_inferred_previous_evening(self):
        query = ('2027研考管理类综合能力哪天几点开考？本来想考前一晚去成都总馆学到22:25，'
                 '改成今晚去，能待到这个点吗？')
        fixed = datetime(2026, 11, 16, 12, tzinfo=timezone(timedelta(hours=8)))
        with patch('swpurag.library_scope.datetime') as clock:
            clock.now.return_value = fixed
            hits, _, scopes = prepare_retrieval(self.store, query)
        self.assertEqual(scopes['library']['date'], '2026-11-16')
        self.assertIsNone(scopes['library']['clarification'])
        self.assertNotIn('exam_previous_day', scopes['library'])
        self.assertEqual({r['locator']['paragraph'] for r in hits if r['evidence_topic'] == 'admissions'}, {76, 77})
        self.assertEqual(len(hits), 3)
