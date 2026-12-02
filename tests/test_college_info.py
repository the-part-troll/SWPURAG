"""Exercise source boundaries across real college text, PDF cells, cohorts and leadership."""
import json
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from swpurag.capture import archive

from swpurag.college_info import search_college
from swpurag.ingest import import_capture
from swpurag.store import Store
from swpurag.topics import topic_questions

ROOT=Path(__file__).resolve().parents[1]


class CollegeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder=ROOT/'samples/scs-selected'
        cls.store=Store(':memory:')
        captures={r['url']:r for r in json.loads((folder/'captures.json').read_text(encoding='utf-8'))}
        for sample in json.loads((folder/'pages.json').read_text(encoding='utf-8')):
            result=import_capture(cls.store,sample,captures[sample['url']],ROOT/'data')
            assert result['status']=='new',result

    @classmethod
    def tearDownClass(cls):cls.store.db.close()

    def test_malformed_pdf_records_failure_and_keeps_valid_version(self):
        folder=ROOT/'samples/scs-selected'
        sample=next(r for r in json.loads((folder/'pages.json').read_text(encoding='utf-8')) if r.get('format')=='pdf')
        before=[r for r in self.store.current_chunks() if r['url']==sample['url']]
        with TemporaryDirectory() as temp:
            data=Path(temp)
            receipt=dict(url=sample['url'],final_url=sample['url'],http_status=200,fetched_at='2099-01-01T00:00:00+08:00',**archive(data,b'%PDF-1.7\ninvalid document\n%%EOF','pdf'))
            result=import_capture(self.store,sample,receipt,data)
        self.assertEqual(result['status'],'failed')
        self.assertEqual(before,[r for r in self.store.current_chunks() if r['url']==sample['url']])

    def test_degree_and_follow_on_directions_share_one_scope(self):
        question='计算机与软件学院低空技术与工程学位点是什么层次，有哪些研究方向？'
        self.assertEqual(set(topic_questions(question)),{'college_info'})
        self.assertEqual(set(topic_questions('计软学院2026年复试是线上还是线下？')), {'college_info'})
        self.assertEqual(set(topic_questions('数字媒体技术本科有什么课？')), {'college_info'})
        hits,_=search_college(self.store,question,5)
        self.assertEqual(len(hits),1)
        self.assertIn('交叉学科二级博士点',hits[0]['text'])

    def test_part_time_degree_does_not_use_full_time_row(self):
        hits,_=search_college(self.store,'非全日制085404学位点是什么？',5)
        self.assertTrue(hits)
        self.assertTrue(all(r['locator']['college_scope']['study_mode']=='非全日制' for r in hits))

    def test_curriculum_years_are_not_extended(self):
        hits,scope=search_college(self.store,'2027级软件工程培养方案的毕业学分是多少？',5)
        self.assertFalse(hits);self.assertTrue(scope['unsupported'])
        hits,_=search_college(self.store,'2026级软件工程培养方案的毕业学分是多少？',5)
        self.assertTrue(hits)
        self.assertTrue(all('2023版' in row['title'] for row in hits))

    def test_missing_program_is_clarified(self):
        hits,scope=search_college(self.store,'培养方案的毕业学分是多少？',5)
        self.assertFalse(hits);self.assertIn('专业',scope['clarification'])

    def test_new_retest_year_does_not_reuse_old_notice(self):
        hits,scope=search_college(self.store,'2027年硕士复试录取办法的复试方式？',5)
        self.assertFalse(hits);self.assertTrue(scope['unsupported'])

    def test_dean_is_read_from_leadership_page(self):
        hits,_=search_college(self.store,'学院院长是谁，办公电话是什么？',5)
        self.assertEqual(len(hits),1)
        self.assertIn('院长：彭博',hits[0]['text'])
        self.assertIn('028-83037509',hits[0]['text'])

    def test_adjustment_cells_preserve_before_and_after_columns(self):
        hits,_=search_college(self.store,'2027年低空技术与工程专业课科目调整前后是什么？',5)
        row=next(r for r in hits if r['locator'].get('row_type')=='table' and '0820J1' in r['text'])
        cells=row['locator']['cells']
        self.assertIn('低空技术综合',cells['3']['text'])
        self.assertIn('数字图像处理',cells['4']['text'])
        self.assertNotIn('嵌入',cells['4']['text'])


if __name__=='__main__':unittest.main()
