"""Protect independent program scopes and unambiguous cross-topic date references."""

import unittest

from swpurag.catalog_scope import _program_targets
from swpurag.topics import topic_questions


class StageFixesTest(unittest.TestCase):
    def test_direction_name_only_selects_its_own_program(self):
        def row(key, code, college, direction):
            return {'chunk_id': key, 'locator': {'program_code': code, 'cells': {
                'college': {'text': college}, 'direction': {'text': direction}}}}

        rows = [row(1, '085701', '甲学院', '01(非全日制)不区分研究方向'),
                row(2, '085901', '乙学院', '02(非全日制)结构工程'),
                row(3, '085901', '乙学院', '03(非全日制)人工环境工程')]
        for query in ('甲学院085701环境工程和乙学院085901人工环境工程',
                      '乙学院085901人工环境工程和甲学院085701环境工程'):
            with self.subTest(query=query):
                targets = _program_targets(query, rows, ['085701', '085901'], ['甲学院', '乙学院'])
                self.assertEqual({r['chunk_id'] for r in targets}, {1, 3})

    def test_calendar_inherits_unique_date_and_keeps_its_own_date(self):
        origin = '我是往届生，准备2027年研考，2026年10月10日预报名。'
        for tail, expected in [('那天学校正常上课吗？', '2026年10月10日'),
                               ('2026年10月11日学校正常上课吗？', '2026年10月11日')]:
            with self.subTest(tail=tail):
                school = topic_questions(origin + tail)['school_calendar']
                self.assertIn(expected, school)
                self.assertNotIn('2027年', school)

    def test_two_dates_leave_calendar_reference_unresolved(self):
        question = '我是往届生，考虑2026年10月10日或10月11日预报名，那天学校正常上课吗？'
        self.assertEqual(topic_questions(question)['school_calendar'], '那天学校正常上课吗？')
