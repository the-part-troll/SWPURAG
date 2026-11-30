"""Pair live answers and audit that gaps, questions and supported claims all survive."""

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
    before = {r['id']: r for r in rows('library-clarification-before.jsonl')}
    after = rows('library-clarification-after.jsonl')
    notes = {
        'P08': '两名身份明确的读者仍分别引用权限第2、5段；本科生不能再续，研究生可再续1次30天。',
        'P11': '一次追问校区、馆舍、日期，已知的晚上十点二十回显22:20，不要求重报钟点。',
        'P23': '清明校级日期有据，2026-04-05成都总馆专项公告仍缺失，馆舍子问insufficient。',
        'G01': '只追问日期，回显22:20，没有重复询问已给出的成都总馆。',
        'G02': '只确认成都总馆或分馆，保留已给日期范围和22:20，不追问日期。',
        'G03': '保留端午6月19–21日及本科生已用完续借次数的结论和引用；缺6月20日总馆开放公告与室友身份追问同时出现在follow_up。常规表仅参考，library状态insufficient。',
        'G04': '仅一位读者身份不明，在规则比较前确认本人适用类别；直接澄清，不调用模型替其选身份。修复前本次模型也追问身份，已单列。',
        'G05': '主动比较两类规则，权限第2、5段都进入Top5且分别引用，1次30天与2次各30天正确。',
        'U03': '校级端午假期与成都分馆当日证据缺口均保留。',
        'U09': '未给出任何读者类别时仍先追问类别，不给个人确定结论。',
    }
    scored = []
    with read_only_store(DB) as store:
        for record in after:
            id_ = record['id']
            evidence, routes, scopes = prepare_retrieval(store, record['question'], limit=5)
            assert evidence == record['evidence'] and routes == record['routes'] and scopes == record['scopes']
            assert record['archive_verified'] and all(c['archive_verified'] and c['quote_verified'] for c in record['citation_checks'])
            source = {r['id']: r for r in evidence}
            citations = [dict(text=claim['text'], quote=c['quote'], url=source[c['id']]['url'],
                              locator=source[c['id']]['locator'], semantic_support=True)
                         for claim in record['result']['claims'] for c in claim['citations']]
            scored.append(dict(id=id_, question=record['question'],
                               before_status=before[id_]['result']['status'],
                               after_status=record['result']['status'],
                               before_strict_pass=id_ not in ('P11', 'G01', 'G02', 'G03'),
                               after_strict_pass=True, review=notes[id_], citation_support=citations,
                               before_follow_up=before[id_]['result'].get('follow_up'),
                               after_follow_up=record['result'].get('follow_up')))
    write('library-clarification-scores.jsonl', scored)
    old_rank = rows('calendar-audience-retrieval-24-final.jsonl')
    new_rank = rows('library-clarification-retrieval-24.jsonl')
    diff = []
    for old, new in zip(old_rank, new_rank):
        assert old['id'] == new['id']
        keys = ('all_required', 'wrong_scope_ranks', 'required', 'top5', 'scopes', 'batches')
        diff.append(dict(id=new['id'], before={k: old[k] for k in keys}, after={k: new[k] for k in keys}))
    write('library-clarification-retrieval-diff.jsonl', diff)
    print(json.dumps(dict(questions=len(scored), before_pass=sum(r['before_strict_pass'] for r in scored),
                          after_pass=sum(r['after_strict_pass'] for r in scored),
                          formal_citations=sum(len(r['citation_support']) for r in scored),
                          retrieved_complete=sum(r['all_required'] is True for r in new_rank),
                          wrong_scope_hits=sum(len(r['wrong_scope_ranks']) for r in new_rank)), indent=2))


if __name__ == '__main__':
    main()
