"""Check citation boundaries and fail-closed behavior without a model credential."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from swpurag.answer import AnswerError, _complete_catalog_quotes, answer_question, validate_answer, validate_parts
from swpurag.topics import topic_questions


class AnswerTest(unittest.TestCase):
    def test_directory_quote_completion_requires_the_same_rows_actual_subject(self):
        evidence = [{'id': 1, 'locator': {'kind': 'pdf', 'cells': {
            'direction': {'text': '03(非全日制)人工环境工程'},
            'subjects': {'text': '①101政治\n②204英语\n③302数学\n④831工程力学'},
        }}}]
        for subject, expected in [('831工程力学', '④831工程力学'),
                                  ('819环境综合', '研究方向：03(非全日制)人工环境工程')]:
            quote = '研究方向：03(非全日制)人工环境工程'
            answer = {'claims': [{'text': '初试第四门为' + subject,
                                  'citations': [{'id': 1, 'quote': quote}]}]}
            _complete_catalog_quotes(answer, evidence)
            self.assertEqual(answer['claims'][0]['citations'][0]['quote'], expected)

    def test_ambiguous_return_policy_preserves_both_quotes_without_synthesis(self):
        quotes = ["范围含当日的部分可以延期。", "含当日之前已经到期的未归还图书继续计算。"]
        hit = {"chunk_id": 7, "id": 1, "evidence_topic": "library", "text": "".join(quotes)}
        question = "成都总馆原到期日正好在边界的书算不算超期？"
        scope = {"return_policy": {"kind": "overlap", "chunk_id": 7, "quotes": quotes}}
        evidence = ([hit], {"library": question}, {"library": scope})
        with patch("swpurag.answer.prepare_retrieval", return_value=evidence), \
                patch("swpurag.answer.request_model") as model:
            answer = answer_question(SimpleNamespace(), question, "scoped")
        model.assert_not_called()
        self.assertEqual(answer["status"], "insufficient")
        self.assertIn("向图书馆核对", answer["follow_up"])
        self.assertEqual([claim["citations"] for claim in answer["claims"]],
                         [[{"id": 1, "quote": quote}] for quote in quotes])

    def test_mixed_subject_question_keeps_calendar_date_with_library(self):
        questions = topic_questions("想报2027年计软学院全日制085404，第四科考啥？"
                                    "另外2026年12月18日，成都总馆几点关门？")
        self.assertEqual(list(questions), ["admissions", "library"])
        self.assertIn("2027年", questions["admissions"])
        self.assertIn("第四科考啥", questions["admissions"])
        self.assertIn("2026年12月18日", questions["library"])
        self.assertNotIn("2026年", questions["admissions"])
        self.assertNotIn("2027年", questions["library"])

    def test_library_reader_study_mode_does_not_route_to_admissions(self):
        question = "我是全日制085404的研究生，成都总馆借的书能续几回？"
        self.assertEqual(topic_questions(question), {"library": question})

    def test_only_quotes_from_this_request_are_accepted(self):
        evidence = [{"id": 1, "text": "收费标准\n24000 元"}]
        answer = {
            "status": "answered",
            "claims": [{
                "text": "收费为 24000 元。",
                "citations": [{"id": 1, "quote": "收费标准 24000 元"}],
            }],
            "follow_up": "",
        }
        self.assertEqual(validate_answer(answer, evidence), answer)
        # 允许折叠原文换行，同时分别验证无效编号和原文中不存在的引文。
        for citation in ({"id": 2, "quote": "收费标准"}, {"id": 1, "quote": "收费 20000 元"}):
            with self.subTest(citation=citation):
                answer["claims"][0]["citations"] = [citation]
                with self.assertRaises(AnswerError):
                    validate_answer(answer, evidence)

    def test_one_evidence_block_can_supply_hours_and_exception_quotes(self):
        evidence = [{"id": 1, "text": "常规开放时间为8:00至22:00。节假日安排以公告为准。"}]
        citations = [{"id": 1, "quote": "常规开放时间为8:00至22:00。"},
                     {"id": 1, "quote": "节假日安排以公告为准。"}]
        answer = {"status": "answered", "claims": [{"text": evidence[0]["text"], "citations": citations}],
                  "follow_up": ""}
        self.assertEqual(validate_answer(answer, evidence), answer)
        citations[1]["quote"] = "节假日也按常规开放。"
        with self.assertRaises(AnswerError):
            validate_answer(answer, evidence)

    def test_model_failure_keeps_evidence_without_presenting_an_answer(self):
        hit = {"chunk_id": 12, "version_id": 3, "ordinal": 2, "locator": {},
               "text": "只显示本次检索到的原文。"}
        with patch("swpurag.answer._retrieve_admissions", return_value=[hit]), \
                patch("swpurag.answer.request_model", side_effect=AnswerError("模型连接失败")):
            store = type("SampleStore", (), {"current_chunks": lambda self: [hit]})()
            result = answer_question(store, "怎样查看正文？")
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["claims"], [])
        self.assertEqual(result["evidence"][0]["id"], 1)

    def test_gap_and_clarification_can_be_reported_without_citations(self):
        for status, follow_up in (
            ("insufficient", "材料未给出具体分数线。"),
            ("clarify", "请说明想报考该校，还是在该校参加考试？"),
        ):
            with self.subTest(status=status):
                answer = {"status": status, "claims": [], "follow_up": follow_up}
                self.assertEqual(validate_answer(answer, []), answer)

    def test_partial_subquestions_keep_supported_claims_and_the_explicit_gap(self):
        evidence = [{"id": 1, "text": "缴费名额已满，系统将自动关闭。"}]
        claims = [{"text": "系统自动关闭。", "citations": [{"id": 1, "quote": "系统将自动关闭"}]}]
        questions = ["名额满了怎么办？", "考点有多少考位？"]
        parts = [
            {"id": 1, "status": "answered", "claims": claims, "follow_up": ""},
            {"id": 2, "status": "insufficient", "claims": [], "follow_up": "缺少考位总量。"},
        ]
        answer = validate_parts({"parts": parts}, evidence, questions)
        self.assertEqual(answer["status"], "insufficient")
        self.assertEqual(answer["claims"], claims)
        self.assertEqual(answer["follow_up"], "缺少考位总量。")
        with self.assertRaises(AnswerError):
            validate_parts({"parts": parts[:1]}, evidence, questions)

    def test_mixed_question_uses_shared_budget_and_separate_citations(self):
        # 图书馆仅命中一条，用招生的额外候选验证两个主题共享五条证据额度。
        library = {"chunk_id": 1, "version_id": 1, "ordinal": 1, "locator": {}, "topic": "library"}
        admissions = [{"chunk_id": index, "version_id": 2, "ordinal": index, "locator": {},
                       "text": "招生证据"}
                      for index in range(2, 7)]
        captured = []

        def synthesize(question, evidence, *args, **kwargs):
            captured.append((question, evidence))
            return {"status": "answered", "claims": [], "follow_up": ""}

        store = type("SampleStore", (), {"current_chunks": lambda self: [library] + admissions})()
        with patch("swpurag.answer.search_library", return_value=([library], {})), \
                patch("swpurag.answer._retrieve_admissions", return_value=admissions), \
                patch("swpurag.answer.synthesize", side_effect=synthesize):
            result = answer_question(store, "成都总馆什么时候关门？还有硕士初试考什么？")
        self.assertEqual(result["topics"], ["library", "admissions"])
        self.assertEqual(len(result["evidence"]), 5)
        self.assertEqual([[hit["evidence_topic"] for hit in evidence] for _, evidence in captured],
                         [["library"], ["admissions"] * 4])
