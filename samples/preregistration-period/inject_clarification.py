"""Inject an irrelevant model clarification without changing the default retrieval evidence."""

import json
from pathlib import Path
from unittest.mock import patch

from swpurag.answer import answer_question
from swpurag.qa_eval import DB, citation_checks, corpus_digest, qa_archive, read_json
from swpurag.routing_eval import read_only_store


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    freeze = read_json(Path('samples/preregistration-period/freeze.json'))
    if corpus_digest() != freeze['corpus_sha256']:
        raise ValueError('Frozen database changed')
    question = next(c['question'] for c in read_json(Path('samples/stage-21/acceptance.json')) if c['id'] == 'P20')
    calls = []

    def injected(text, evidence, prompt, subquestions=(), query_scope=None):
        if not any(row.get('calendar_scope') for row in evidence):
            answer = {'status': 'clarify', 'claims': [],
                      'follow_up': '您指招生单位还是报考点？请补充晚上具体几点。'}
        else:
            # 校历也使用本次实际取到的原文，不另行注入外部答案或证据。
            row = next(r for r in evidence if r.get('calendar_scope'))
            answer = {'status': 'answered', 'claims': [{'text': row['text'],
                       'citations': [{'id': row['id'], 'quote': row['text']}]}], 'follow_up': ''}
        calls.append(dict(question=text, evidence=evidence, model_output=answer))
        return 'offline-injected', answer

    with read_only_store(DB) as store, patch('swpurag.answer.request_model', injected):
        result = answer_question(store, question, method='scoped', limit=5)
    admissions = result['topic_answers']['admissions']
    body = ' '.join(c['text'] for c in admissions['claims'])
    school = result['topic_answers']['school_calendar']
    assert admissions['status'] == 'answered' and admissions['model_status'] == 'clarify'
    assert '2026年10月10日' in body and '不能' in body and '11日至12日' in body and '9:00—22:00' in body
    assert school['status'] == 'answered' and '正常上班上课' in str(school['claims'])
    assert not result['follow_up'] and result['status'] == 'answered'
    checks = citation_checks(result, qa_archive())
    assert all(c['archive_verified'] and c['quote_verified'] for c in checks)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(dict(id='P20', mode='offline_clarification_injection', question=question,
                       database_sha256=corpus_digest(), model_calls=calls, result=result,
                       citation_checks=checks, passed=True), stream, ensure_ascii=False, indent=2)
    print('P20 irrelevant clarification injection passed with default Top 5.')


if __name__ == '__main__':
    main()
