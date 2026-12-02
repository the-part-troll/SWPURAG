"""Check faculty identity, source sections, and ordinary domain boundaries."""
import json
from pathlib import Path
import unittest

from swpurag.faculty import annotate_profile, search_faculty
from swpurag.ingest import import_capture
from swpurag.store import Store
from swpurag.topics import topic_questions

ROOT = Path(__file__).resolve().parents[1]


class FacultyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = ROOT / 'samples/scs-faculty'
        pages = json.loads((folder / 'pages.json').read_text(encoding='utf-8'))
        captures = {r['url']: r for r in json.loads((folder / 'captures.json').read_text(encoding='utf-8'))}
        cls.store = Store(':memory:')
        wanted = {'何秋燕', '吴美君', '杨力', '杨力（女）', '颜俊华', 'GongJie'}
        for sample in pages:
            if sample['verified_title'] in wanted:
                assert import_capture(cls.store, sample, captures[sample['url']], ROOT / 'data')['status'] == 'new'

    @classmethod
    def tearDownClass(cls):
        cls.store.db.close()

    def test_exact_name_keeps_the_other_persons_email_out(self):
        hits, _ = search_faculty(self.store, '何秋燕的邮箱和职称是什么？', 5)
        self.assertTrue(hits)
        self.assertTrue(all(r['title'] == '何秋燕' for r in hits))
        self.assertIn('特聘副研究员', hits[0]['text'])
        self.assertEqual(hits[0]['locator']['faculty_scope']['directory_category'], '副教授')

    def test_same_name_requires_disambiguation(self):
        hits, scope = search_faculty(self.store, '杨力老师的邮箱是什么？', 5)
        self.assertFalse(hits)
        self.assertIn('请确认', scope['clarification'])
        hits, _ = search_faculty(self.store, '杨力（女）的邮箱是什么？', 5)
        self.assertTrue(hits)
        self.assertTrue(all(r['title'] == '杨力（女）' for r in hits))

    def test_blank_direction_cannot_be_filled_by_publication_titles(self):
        hits, scope = search_faculty(self.store, '颜俊华的研究方向和邮箱是什么？', 5)
        self.assertTrue(hits)
        self.assertTrue(scope['unsupported'])
        self.assertTrue(all(r['locator']['faculty_scope']['section'] == 'basic' for r in hits))

    def test_english_headings_are_retrievable(self):
        hits, _ = search_faculty(self.store, 'GongJie的研究方向和邮箱是什么？', 5)
        self.assertEqual({r['locator']['faculty_scope']['section'] for r in hits}, {'basic', 'research'})

    def test_teacher_role_does_not_capture_school_holidays(self):
        self.assertEqual(set(topic_questions('老师国庆放假吗？')), {'school_calendar'})
        self.assertEqual(set(topic_questions('何秋燕的邮箱是什么？', faculty_names=['何秋燕'])), {'faculty'})


if __name__ == '__main__':
    unittest.main()
