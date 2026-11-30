"""Protect task-specific registration evidence and explicit source actions."""

from pathlib import Path
import unittest

from swpurag.answer import validate_answer
from swpurag.catalog_scope import search_scoped
from swpurag.ingest import import_capture
from swpurag.qa_eval import read_json
from swpurag.registration_answer import complete_registration_actions
from swpurag.store import Store


ROOT = Path(__file__).resolve().parents[1]


class RegistrationActionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = Store(':memory:')
        cls.addClassCleanup(cls.store.db.close)
        wanted = {'masters-exam-site-5110-2027', 'masters-sichuan-registration-faq-2027',
                  'masters-sichuan-registration-reminder-2027'}
        for folder in ('samples', 'samples/discovery'):
            directory = ROOT / folder
            receipts = {r['url']: r for r in read_json(directory / 'captures.json')}
            for sample in read_json(directory / 'pages.json'):
                if sample['id'] in wanted:
                    result = import_capture(cls.store, sample, receipts[sample['url']], ROOT / 'data')
                    if result['status'] != 'new':
                        raise AssertionError(result)

    def test_changed_name_and_photo_keep_both_photo_requirements_without_identity_rule(self):
        hits, _ = search_scoped(self.store, '2027研考我选5110，身份证改过名字导致学籍校验没过，蓝底证件照怎么处理？', 5, 2027)
        positions = {(r['url'].rsplit('/', 1)[-1], r['locator']['paragraph']) for r in hits}
        self.assertTrue({('8650.htm', 20), ('8710.htm', 15), ('8710.htm', 16)} <= positions)
        self.assertNotIn(('8650.htm', 12), positions)

    def test_identity_authentication_does_not_become_portrait_capture_or_name_change(self):
        hits, _ = search_scoped(self.store, '2027研考5110身份证鉴证比对不通过，该补传哪些证件照片？', 5, 2027)
        positions = {(r['url'].rsplit('/', 1)[-1], r['locator']['paragraph']) for r in hits}
        self.assertIn(('8650.htm', 12), positions)
        self.assertFalse({('8650.htm', 20), ('8710.htm', 15), ('8710.htm', 16)} & positions)

    def test_formal_deadline_precedes_generic_registration_duration(self):
        hits, _ = search_scoped(self.store, '四川2027研考正式报名哪天几点关闭？', 5, 2027)
        self.assertEqual((hits[0]['url'].rsplit('/', 1)[-1], hits[0]['locator']['paragraph']), ('8760.htm', 4))

    def test_source_actions_and_calendar_year_are_completed_and_revalidated(self):
        evidence = [
            {'id': 1, 'text': '我报考点不接收画板类考生，请该类考生选择所报招生单位的报考点。如误选，将不予网上确认。'},
            {'id': 2, 'text': '报名截止时间（2026年10月24日22:00）前取消已缴费的报名信息，系统统一进行退费处理。'},
            {'id': 3, 'published_at': '2026-10-15', 'text': '报名通道将于10月24日22:00准时关闭，关闭后无法补报。'},
        ]
        answer = {'status': 'answered', 'claims': [
            {'text': '画板类不接收。', 'citations': [{'id': 1, 'quote': '我报考点不接收画板类考生'}]},
            {'text': '截止前可取消报名。', 'citations': [{'id': 2, 'quote': evidence[1]['text']}]},
            {'text': '正式报名10月24日22:00关闭。', 'citations': [{'id': 3, 'quote': evidence[2]['text']}]},
        ], 'follow_up': ''}
        complete_registration_actions('2026年10月18日如何处理？', answer, evidence,
                                      ['site_restriction', 'cancel_refund', 'formal_deadline'])
        checked = validate_answer(answer, evidence)
        text = ' '.join(c['text'] for c in checked['claims'])
        self.assertIn('选择所报招生单位的报考点', text)
        self.assertIn('按题设2026年10月18日，尚未', text)
        self.assertIn('正式报名2026年10月24日22:00关闭', text)
