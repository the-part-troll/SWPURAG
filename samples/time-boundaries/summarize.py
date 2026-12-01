"""Keep the first boundary outputs and the corrected eligibility retry separately reviewable."""

import json
from pathlib import Path

from swpurag.answer import prepare_retrieval
from swpurag.qa_eval import DB
from swpurag.routing_eval import read_only_store


REPORTS = Path('reports')


def rows(name):
    return [json.loads(line) for line in (REPORTS / name).read_text(encoding='utf-8').splitlines()]


def write(name, records):
    with (REPORTS / name).open('x', encoding='utf-8') as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')


def main():
    before = {r['id']: r for r in rows('time-boundaries-before.jsonl')}
    first = rows('time-boundaries-after.jsonl')
    retry = rows('time-boundaries-ineligible-retry.jsonl')[0]
    notes = {
        'P20': '10月10日不在四川非应届窗口，11–12日9:00–22:00及校级正常上课均保留。',
        'P24': '校级调休、正式报名截止和分馆延时末日三项均保留，来源各自对应。',
        'Y01': '明确21:00在公布的当日9:00–22:00时段内，可办理。',
        'Y02': '明确23:00超过当日办理时段，不能在该时刻办理。',
        'Y03': '按题设不符合四川报名条件，不能套符合条件者的预报名规则；重试已删除结尾相矛盾的办理邀请。',
        'Y04': '预报名与正式报名截止分别取证、作答，10月24日22:00截止没有被覆盖。',
        'Y05': '延时末日与10月2日开放分别引用20261019和20260915公告，明确12月18日及闭馆。',
        'Y06': '9月1日不在10月19日起的公告区间内，引用该公告说明范围差异，所问那次仍insufficient。',
    }
    scored = []
    with read_only_store(DB) as store:
        for original in first:
            r = retry if original['id'] == 'Y03' else original
            hits, routes, scopes = prepare_retrieval(store, r['question'], limit=5)
            assert hits == r['evidence'] and routes == r['routes'] and json.loads(json.dumps(scopes)) == r['scopes']
            assert r['archive_verified'] and all(c['archive_verified'] and c['quote_verified'] for c in r['citation_checks'])
            by_id = {h['id']: h for h in hits}
            claims = [dict(text=c['text'], citations=[dict(quote=q['quote'], url=by_id[q['id']]['url'],
                          locator=by_id[q['id']]['locator']) for q in c['citations']]) for c in r['result']['claims']]
            scored.append(dict(id=r['id'], question=r['question'], before_status=before[r['id']]['result']['status'],
                               before_complete=r['id'] in ('P20', 'P24'),
                               first_after_status=original['result']['status'], first_after_pass=r['id'] != 'Y03',
                               selected_phase='ineligible_retry' if r['id'] == 'Y03' else 'first_after',
                               final_status=r['result']['status'], final_pass=True, review=notes[r['id']],
                               verified_claims=claims, follow_up=r['result'].get('follow_up')))
    write('time-boundaries-scores.jsonl', scored)
    old = rows('preregistration-period-retrieval-24-final.jsonl')
    new = rows('time-boundaries-retrieval-24.jsonl')
    keys = ('required', 'all_required', 'wrong_scope_ranks', 'top5', 'scopes', 'batches')
    write('time-boundaries-retrieval-diff.jsonl', [dict(id=b['id'], before={k: a[k] for k in keys},
          after={k: b[k] for k in keys}) for a, b in zip(old, new)])
    print(json.dumps(dict(records=len(scored), first_after_pass=sum(r['first_after_pass'] for r in scored),
                          final_pass=sum(r['final_pass'] for r in scored),
                          citations=sum(len(c['citations']) for r in scored for c in r['verified_claims'])), indent=2))


if __name__ == '__main__':
    main()
