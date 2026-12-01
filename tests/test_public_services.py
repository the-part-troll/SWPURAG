"""Catch cross-domain routing and source-heading regressions during expansion."""

import unittest

from swpurag.public_services import service_topic, service_ranker
from swpurag.topics import topic_questions


class PublicServicesTest(unittest.TestCase):
    def test_admissions_materials_keep_their_domain(self):
        self.assertIsNone(service_topic('2027研考5110网上确认需要毕业证书吗？'))
        self.assertEqual(set(topic_questions('本科生在成都总馆能续借几次？')), {'library'})
        self.assertEqual(set(topic_questions('我本科毕业证丢了，如何办理证明？')), {'academic'})
        self.assertEqual(set(topic_questions('研究生国家助学金怎么申请？')), {'student_aid'})

    def test_explicit_companion_questions_share_the_entry_point(self):
        topics = topic_questions('本科课程成绩如何申请核查？另外，成都总馆平时几点关门？')
        self.assertEqual(set(topics), {'academic', 'library'})

    def test_scholarship_value_keeps_its_actual_heading(self):
        rows = [dict(chunk_id=1, version_id=1, ordinal=1, url='a', title='资助指南',
                     page_type='公开办事指南与管理文件', text='1.国家奖学金'),
                dict(chunk_id=2, version_id=1, ordinal=2, url='a', title='资助指南',
                     page_type='公开办事指南与管理文件', text='二年级及以上每生每年10000元。'),
                dict(chunk_id=3, version_id=2, ordinal=1, url='b', title='其他项目',
                     page_type='公开办事指南与管理文件', text='资料下载。')]
        hits = service_ranker('国家奖学金多少？', rows, 2, None)
        self.assertEqual({r['chunk_id'] for r in hits}, {1, 2})
        self.assertEqual(hits[1]['text'], rows[1]['text'])


if __name__ == '__main__':
    unittest.main()
