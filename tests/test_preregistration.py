"""Check date applicability without treating a known provincial rule as a role ambiguity."""

import unittest

from swpurag.answer import validate_answer
from swpurag.preregistration import admission_role_unclear, checked_preregistration, split_preregistration


class PreregistrationTest(unittest.TestCase):
    def setUp(self):
        self.evidence = [
            {'id': 1, 'role': 'provincial_general', 'text': '答：预报名时间是2026年10月9日至12日每天9:00—22:00，其中10月9日至10日，面向省内普通高校应届本科毕业生；10月11日至12日，面向全省符合报名条件的所有考生。'},
            {'id': 2, 'role': 'provincial_general', 'text': '答：根据报名时间安排，非应届毕业的其他考生只要符合我省报名条件的，可在2026年10月11日至12日每天9:00—22:00，登录研招网系统参加预报名。'},
        ]

    def test_outside_date_never_requires_a_clock_and_inside_date_keeps_window(self):
        for day, wording in ((10, '不能在该日预报名'), (11, '可在当日公布的办理时段内预报名')):
            with self.subTest(day=day):
                question = f'我是符合四川研考报名条件的往届生，2026年10月{day}日能预报名吗？没定钟点。'
                answer = checked_preregistration(question, self.evidence)
                validate_answer(answer, self.evidence)
                self.assertIn(wording, answer['claims'][0]['text'])
                self.assertIn('9:00—22:00', answer['claims'][0]['text'])
                self.assertEqual(answer['follow_up'], '')

    def test_missing_evidence_and_real_role_question_still_defer(self):
        self.assertIsNone(checked_preregistration('2027年想报西南石油大学，怎么报名？', self.evidence))
        question = '四川研考往届生2026年10月10日能预报名吗？'
        self.assertIsNone(checked_preregistration(question, self.evidence[:1]))

    def test_only_an_unresolved_school_application_role_is_clarified(self):
        self.assertTrue(admission_role_unclear('2027年我想报西南石油大学，应该怎么报名？'))
        self.assertFalse(admission_role_unclear('四川往届生如何在2026年10月11日预报名？'))
        self.assertFalse(admission_role_unclear('西南石油大学计软学院全日制085404如何报名？'))

    def test_explicit_clock_and_negative_eligibility_are_not_discarded(self):
        for clock, expected in (('21:00', '该时刻可以办理'), ('23:00', '已超过当日办理时段')):
            answer = checked_preregistration(f'我是符合四川报名条件的往届生，2026年10月11日{clock}能预报名吗？', self.evidence)
            validate_answer(answer, self.evidence)
            self.assertIn(expected, answer['claims'][0]['text'])
        answer = checked_preregistration('我是往届生，不符合四川报名条件，2026年10月11日21:00能预报名吗？', self.evidence)
        self.assertIn('不符合四川省报名条件', answer['claims'][0]['text'])
        self.assertNotIn('请在该时段内', answer['claims'][0]['text'])
        self.assertNotIn('该时刻可以办理', answer['claims'][0]['text'])

    def test_preregistration_check_does_not_consume_a_formal_deadline_question(self):
        question = '我是符合四川报名条件的往届生，2026年10月11日能预报名吗，正式报名哪天截止？'
        self.assertIsNone(checked_preregistration(question, self.evidence))
        plan = dict(split_preregistration(question, 2027))
        self.assertEqual(set(plan), {'preregistration', 'registration_deadline'})
        self.assertIn('2026年10月11日', plan['preregistration'])
        self.assertNotIn('2026年10月11日', plan['registration_deadline'])
        self.assertIn('正式报名哪天截止', plan['registration_deadline'])
