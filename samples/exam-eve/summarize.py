"""Keep per-question provenance and first/final development judgments separate."""

import json
from pathlib import Path

from swpurag.answer import prepare_retrieval
from swpurag.qa_eval import DB
from swpurag.routing_eval import read_only_store


REPORTS = Path('reports')


def rows(name):
    return [json.loads(s) for s in (REPORTS / name).read_text(encoding='utf-8').splitlines()]


def write(name, records):
    with (REPORTS / name).open('x', encoding='utf-8') as stream:
        for r in records:
            stream.write(json.dumps(r, ensure_ascii=False) + '\n')


def main():
    before = {r['id']: r for r in rows('exam-eve-before.jsonl')}
    first = {r['id']: r for r in rows('exam-eve-after.jsonl')}
    final = rows('exam-eve-after-final.jsonl')
    notes = {
        'P05': '章程76、80段共同支持2026-12-20 14:00；5110第10段提供查询本人考试信息和下载准考证指引，楼栋教室独立缺口，无考点地址。',
        'P21': '76、77段支持2026-12-19 8:30；唯一前一日为12-18，引当年总馆延时22:30，明确22:25在时段内。',
        'P20': '非应届10月10日不可预报名，11–12日9:00–22:00窗口及校级正常上课保留。',
        'P24': '校级10月10日上课、正式报名10月24日22:00截止、分馆延时12月18日末日均保留。',
        'Z01': '业务课二日期为12月20日，前一日12月19日超出延时公告，不能据该公告确认当晚有延时。',
        'Z02': '馆舍按用户明确的12月17日取证，不替换为推算12月18日，最终明确22:25在公布时段内。首次输出只说截止是22:30而非22:25，未直接回答可否，按不完整保留。',
        'Z03': '保留初试12月19–20日区间，只追问馆舍要按哪天考试推算或直接给到馆日期，保留22:25，不重问馆舍。',
    }
    scores = []
    with read_only_store(DB) as store:
        for r in final:
            evidence, routes, scopes = prepare_retrieval(store, r['question'], limit=5)
            assert evidence == r['evidence'] and routes == r['routes'] and json.loads(json.dumps(scopes)) == r['scopes']
            assert r['archive_verified'] and all(c['archive_verified'] and c['quote_verified'] for c in r['citation_checks'])
            by_id = {h['id']: h for h in evidence}
            claims = [dict(text=c['text'], citations=[dict(quote=q['quote'], url=by_id[q['id']]['url'],
                          locator=by_id[q['id']]['locator']) for q in c['citations']]) for c in r['result']['claims']]
            scores.append(dict(id=r['id'], question=r['question'], before_status=before[r['id']]['result']['status'],
                               before_pass=r['id'] in ('P20', 'P24'), first_after_status=first[r['id']]['result']['status'],
                               first_after_pass=r['id'] != 'Z02', final_status=r['result']['status'], final_pass=True,
                               review=notes[r['id']], verified_claims=claims, follow_up=r['result'].get('follow_up')))
    write('exam-eve-scores.jsonl', scores)
    old = rows('time-boundaries-retrieval-24.jsonl')
    new = rows('exam-eve-retrieval-24-final.jsonl')
    keys = ('required', 'all_required', 'wrong_scope_ranks', 'top5', 'scopes', 'batches')
    write('exam-eve-retrieval-diff.jsonl', [dict(id=b['id'], before={k: a[k] for k in keys},
          after={k: b[k] for k in keys}) for a, b in zip(old, new)])
    print(json.dumps(dict(records=len(scores), first_after_pass=sum(r['first_after_pass'] for r in scores),
                          final_pass=sum(r['final_pass'] for r in scores),
                          citations=sum(len(r['citation_checks']) for r in final)), indent=2))


if __name__ == '__main__':
    main()
