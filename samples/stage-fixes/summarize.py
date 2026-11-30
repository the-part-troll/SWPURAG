"""Keep development differences and human citation judgments alongside the first runs."""

import json
from pathlib import Path


REPORTS = Path('reports')


def read(name):
    return [json.loads(line) for line in (REPORTS / name).read_text(encoding='utf-8').splitlines()]


def write(name, rows):
    with (REPORTS / name).open('x', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')


def main():
    before = [r for r in read('stage-21-ranking.jsonl') if r['method'] == 'lexical']
    after = read('stage-fixes-retrieval-24.jsonl')
    differences = []
    for old, new in zip(before, after):
        assert old['id'] == new['id']
        differences.append(dict(id=new['id'], question=new['question'],
                                before={k: old[k] for k in ('all_required', 'wrong_scope_ranks', 'required', 'top5', 'scopes')},
                                after={k: new[k] for k in ('all_required', 'wrong_scope_ranks', 'required', 'top5', 'scopes')},
                                changed_top5=old['top5'] != new['top5'],
                                changed_scope=old['scopes'] != new['scopes']))
    write('stage-fixes-retrieval-24-diff.jsonl', differences)

    old = {r['id']: r for r in read('stage-fixes-before-configured.jsonl')}
    current = read('stage-fixes-after.jsonl')
    notes = {
        'P02': '原先缺085701。修复后引用非全日制第2页11行和第3页22行，819/831及两组加试正确，各条摘录支持结论。',
        'P14': '修复后引用春季第4、5段，三项安排齐全；原先缺6月20日。',
        'P20': '校历子问补齐唯一日期2026年10月10日；学校正常上课，四川往届须等11–12日9:00–22:00。',
        'R01': '换序后答案和所引PDF行均正确，但第一项831结论的quote只有人工环境工程方向名，不能单凭该摘录证明科目。语义引文严格未通过，留作后续问题。',
        'R02': '调休事项换序，三项安排与两处引文完整。',
        'R03': '两个日期不擅自继承，仅追问校历那天指代；四川往届11–12日预报名的有据回答保留。',
        'J01': '章程82段下载打印和5110第44段确认后缺考不退费均保留。',
        'J03': '全日制第6页22行408与章程82段考前约十天下载均保留。',
        'U03': '保留端午假期和当天馆舍安排未知的部分可答状态，常规表仅参考。',
        'U04': '两日均校级放假、总馆2日闭馆6日正常开放，选6日，分别引用两份通知。',
    }
    scored = []
    for new in current:
        previous = old[new['id']]
        assert all(c['archive_verified'] and c['quote_verified'] for c in new['citation_checks'])
        scored.append(dict(id=new['id'], question=new['question'],
                           before_status=previous['result']['status'], after_status=new['result']['status'],
                           before_strict_pass=new['id'] in ('J01', 'J03', 'U03', 'U04'),
                           after_strict_pass=new['id'] != 'R01',
                           formal_citations=len(new['citation_checks']),
                           archive_verified=new['archive_verified'], manual_review=notes[new['id']],
                           before_top5=[dict(chunk_id=h['chunk_id'], url=h['url'], locator=h['locator'])
                                        for h in previous['evidence'] if h['rank'] is not None],
                           after_top5=[dict(chunk_id=h['chunk_id'], url=h['url'], locator=h['locator'])
                                       for h in new['evidence'] if h['rank'] is not None]))
    write('stage-fixes-scores.jsonl', scored)
    print(json.dumps(dict(development_before=sum(x['before_strict_pass'] for x in scored),
                          development_after=sum(x['after_strict_pass'] for x in scored),
                          questions=len(scored), citations=sum(x['formal_citations'] for x in scored),
                          lexical_complete_before=sum(x['all_required'] is True for x in before),
                          lexical_complete_after=sum(x['all_required'] is True for x in after)), indent=2))


if __name__ == '__main__':
    main()
