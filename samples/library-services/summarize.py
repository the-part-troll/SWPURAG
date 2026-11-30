"""Summarize the manually reviewed library service development regression."""

import json
from pathlib import Path

from swpurag.answer import prepare_retrieval
from swpurag.qa_eval import DB
from swpurag.routing_eval import read_only_store


REPORTS = Path('reports')


def read(name):
    return [json.loads(line) for line in (REPORTS / name).read_text(encoding='utf-8').splitlines()]


def write(name, rows):
    with (REPORTS / name).open('x', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')


def main():
    before = read('stage-fixes-retrieval-24.jsonl')
    after = read('library-services-retrieval-24-final.jsonl')
    differences = []
    for old, new in zip(before, after):
        assert old['id'] == new['id']
        keys = ('all_required', 'wrong_scope_ranks', 'required', 'top5', 'scopes', 'batches')
        differences.append(dict(id=new['id'], question=new['question'],
                                before={k: old[k] for k in keys}, after={k: new[k] for k in keys},
                                changed_top5=[h['chunk_id'] for h in old['top5']] !=
                                             [h['chunk_id'] for h in new['top5']]))
    write('library-services-retrieval-24-diff.jsonl', differences)
    old = {r['id']: r for r in read('library-services-before.jsonl')}
    current = read('library-services-after.jsonl')
    notes = {
        'P02': '两专业第四门819/831和各自加试正确，科目及备注摘录来自非全日制2页11行、3页22行。',
        'P08': '本科生第2段与研究生第5段进入Top5；本科生不能再续，研究生可再续1次30天。未触发假期延期。',
        'P09': '指南第23、28段进入Top5；三种认证方式、提交文献请求与处理后下载完整。没有承诺获取所有全文或时效。',
        'P23': '校级清明4月4–6日有据回答；馆舍子问insufficient，明确缺2026-04-05成都总馆适用公告。没有追问身份。',
        'V01': '本科生第2段有据回答不能再续，仅追问室友的读者类别。',
        'V02': '单问认证只取指南第23段，三种方式齐全。',
        'V03': '真实延期问题仍取暑期第12段；7月12日到期、9月6日还书视为不超期，保留截止条件。',
        'R01': '两专业初试科目与加试分别引用正确方向行；各科目引文含实际819/831，各加试引文含对应备注单元格科目。此次修复前重跑也完整引用了科目，原上轮失败记录继续保留。',
        'QL02': '校外网络认证三种方式完整，不追问身份或馆舍。',
        'B07': '仍引用两处含当日的重叠条款，保留已到期未归还的限定并建议向馆方核实。',
        'U03': '校级端午假期回答保留，馆舍当天安排仍insufficient，常规表仅供参考。',
    }
    scored = []
    with read_only_store(DB) as store:
        for new in current:
            previous = old[new['id']]
            assert all(c['archive_verified'] and c['quote_verified'] for c in new['citation_checks'])
            # 最终代码重放的证据和范围须与实际首笔修复后输出一致。
            evidence, topics, scopes = prepare_retrieval(store, new['question'], limit=5)
            assert evidence == new['evidence'] and topics == new['routes'] and scopes == new['scopes']
            citations = []
            by_id = {row['id']: row for row in evidence}
            for claim in new['result']['claims']:
                for citation in claim['citations']:
                    hit = by_id[citation['id']]
                    citations.append(dict(claim=claim['text'], quote=citation['quote'], url=hit['url'],
                                          locator=hit['locator'], semantic_support=True))
            scored.append(dict(id=new['id'], question=new['question'],
                               before_status=previous['result']['status'], after_status=new['result']['status'],
                               before_strict_pass=new['id'] not in ('P08', 'P09', 'P23', 'V01'),
                               after_strict_pass=True, review=notes[new['id']], citation_support=citations))
    write('library-services-scores.jsonl', scored)
    print(json.dumps(dict(questions=len(scored), before_pass=sum(r['before_strict_pass'] for r in scored),
                          after_pass=sum(r['after_strict_pass'] for r in scored),
                          checked_citations=sum(len(r['citation_support']) for r in scored)), indent=2))


if __name__ == '__main__':
    main()
