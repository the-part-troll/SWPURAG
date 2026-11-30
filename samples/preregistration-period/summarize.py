"""Grade the sealed stage questions and keep the role-control retry separate."""

import json
from pathlib import Path

from swpurag.answer import prepare_retrieval
from swpurag.qa_eval import DB, read_json
from swpurag.routing_eval import read_only_store


ROOT = Path('reports')
FAILURES = {
    'P05': ('作答遗漏', '仍漏公历2026年及核实本人考场的路径。'),
    'P07': ('未进入候选', 'D类位置与外借结论保留，数字分类旧书A107未取得。'),
    'P10': ('服务识别', '分馆两日晚间安排及查收查引预约信息未取得。'),
    'P12': ('未进入候选', '纸本标准规范馆舍和另查具体馆藏状态路径未答。'),
    'P21': ('主题和日期关联', '管理类初试与前一晚延时安排仍未关联取证。'),
}


def read(name):
    return [json.loads(line) for line in (ROOT / name).read_text(encoding='utf-8').splitlines()]


def write(name, records):
    with (ROOT / name).open('x', encoding='utf-8') as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')


def main():
    cases = {c['id']: c for c in read_json(Path('samples/stage-21/acceptance.json'))}
    ranking = {r['id']: r for r in read('preregistration-period-retrieval-24-final.jsonl')}
    live = read('preregistration-period-after.jsonl')
    scores = []
    with read_only_store(DB) as store:
        for row in live:
            if row['id'] not in cases:
                continue
            case = cases[row['id']]
            hits, routes, scopes = prepare_retrieval(store, row['question'], limit=5)
            assert hits == row['evidence'] and routes == row['routes'] and json.loads(json.dumps(scopes)) == row['scopes']
            assert row['archive_verified'] and all(c['archive_verified'] and c['quote_verified'] for c in row['citation_checks'])
            supported = [True] * len(case['required_claims'])
            if row['id'] in FAILURES:
                supported = [False] * len(supported)
            if row['id'] == 'P07':
                supported = [False, True]
            review = ('通过冻结结论、适用条件、缺口和引用核对。' if row['id'] not in FAILURES
                      else FAILURES[row['id']][1])
            if row['id'] == 'P01':
                review = ('改名材料由第20段支持，在线报告和公安变更证明两项均保留；18段只辅助报告来源。'
                          '原冻结wrong_scope命中18段照旧计入，用途说明不改变旧分数。')
            scores.append(dict(id=row['id'], question=row['question'], phase='development_after',
                               answerability=case['answerability'], expected_status=case['expected_status'],
                               actual_status=row['result']['status'], strict_pass=row['id'] not in FAILURES,
                               required_claims=[dict(criterion=c, supported=flag)
                                                for c, flag in zip(case['required_claims'], supported)],
                               gap_complete=row['id'] not in FAILURES if case['required_gap'] else None,
                               required_evidence=ranking[row['id']]['required'],
                               wrong_scope_ranks=ranking[row['id']]['wrong_scope_ranks'],
                               formal_citations=len(row['citation_checks']),
                               stage=FAILURES.get(row['id'], ('', ''))[0], review=review))
    write('preregistration-period-scores-24.jsonl', scores)
    controls = []
    retry = read('preregistration-period-role-retry.jsonl')[0]
    for r in live:
        if r['id'] not in cases:
            controls.append(dict(id=r['id'], question=r['question'], first_status=r['result']['status'],
                                 first_pass=r['id'] != 'V12',
                                 retry_status=retry['result']['status'] if r['id'] == 'V12' else None,
                                 final_pass=True, citation_checks=r['citation_checks'],
                                 review=('真正角色不明时应澄清，首轮误答保留，重试单列。' if r['id'] == 'V12'
                                         else '按原问句的身份、日期或公告年份核验通过；K02三事项均有据。')))
    write('preregistration-period-controls-scores.jsonl', controls)
    before = read('admissions-actions-retrieval-24-final.jsonl')
    after = list(ranking.values())
    keys = ('all_required', 'required', 'wrong_scope_ranks', 'top5', 'scopes', 'batches')
    write('preregistration-period-retrieval-diff.jsonl', [dict(id=b['id'], before={k: a[k] for k in keys},
          after={k: b[k] for k in keys}) for a, b in zip(before, after)])
    summary = dict(strict_pass=sum(r['strict_pass'] for r in scores), questions=len(scores),
                   supported_claims=sum(c['supported'] for r in scores for c in r['required_claims']),
                   required_claims=sum(len(r['required_claims']) for r in scores),
                   formal_citations=sum(r['formal_citations'] for r in scores),
                   failures=list(FAILURES), controls_first_pass=sum(r['first_pass'] for r in controls),
                   controls_final_pass=sum(r['final_pass'] for r in controls))
    with (ROOT / 'preregistration-period-summary.json').open('x', encoding='utf-8') as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
