"""Keep per-matter acceptance, whole-question failures and retries distinct."""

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
    before = {r['id']: r for r in rows('admissions-actions-before.jsonl')}
    final = rows('admissions-actions-accepted.jsonl')
    notes = {
        'P01': '姓名变更材料、学信网报告、APP在线拍摄、白底完整；20、15、16段均在Top5，未引用12段。另引18段明确报告出具来源，仍按原冻结wrong_scope计命中，不改旧标注。',
        'P03': '正文包含误选不予确认、应选所报招生单位报考点；题设2026-10-18在截止前，须于10-24 22:00前取消已缴费报名，系统统一退费。',
        'P20': '最终批次漏答四川往届预报名，改为无必要的角色、钟点追问。校级上课保留。单独重试仍澄清；前两轮实答通过，证据、路由与范围逐项相同。作为作答阶段失败保留。',
        'P24': '四川正式报名截止2026-10-24 22:00与校级10月10日上课通过；馆舍延时未被识别进入候选，整题未通过。',
        'K01': '子问换序仍答全材料及照片要求，三段必要证据齐全。',
        'K02': '首轮TLS失败，最终复跑报名与校级子问通过，馆舍延时仍未取得，整题不通过。冻结中conditional gap标签用于分项记录，整题仍要求原三个结论全部满足。',
        'K03': '只引用身份证鉴证第12段答人像面、国徽面；最终不再带入照片采集或姓名变更条款。',
        'K04': '主动取消按题设10月18日核对截止，操作、不可恢复、系统统一退费正确。',
        'K05': '确认后缺考引用第44段不退费，没有套取消期限。',
        'H06': '取消截止及网上确认后缺考不退两条分别对应43、44段。',
        'J01': '准考证下载打印与确认后缺考不退均保留原条款。',
    }
    scored = []
    with read_only_store(DB) as store:
        for r in final:
            evidence, routes, scopes = prepare_retrieval(store, r['question'], limit=5)
            # JSON 会把元组编码为列表，按实答文件的表示比较嵌套范围。
            assert evidence == r['evidence'] and routes == r['routes'] and json.loads(json.dumps(scopes)) == r['scopes']
            assert r['archive_verified'] and all(c['archive_verified'] and c['quote_verified'] for c in r['citation_checks'])
            by_id = {h['id']: h for h in evidence}
            claims = [dict(text=claim['text'], citations=[dict(quote=c['quote'], url=by_id[c['id']]['url'],
                           locator=by_id[c['id']]['locator']) for c in claim['citations']]) for claim in r['result']['claims']]
            scored.append(dict(id=r['id'], question=r['question'], before_status=before[r['id']]['result']['status'],
                               final_status=r['result']['status'],
                               before_whole_pass=r['id'] in ('P20', 'K03', 'K04', 'K05', 'H06', 'J01'),
                               final_whole_pass=r['id'] not in ('P20', 'P24', 'K02'),
                               formal_registration_deadline_pass=True if r['id'] in ('P24', 'K02') else None,
                               calendar_pass=True if r['id'] in ('P20', 'P24', 'K02') else None,
                               library_pass=False if r['id'] in ('P24', 'K02') else None,
                               review=notes[r['id']], verified_claims=claims,
                               follow_up=r['result'].get('follow_up')))
    write('admissions-actions-scores.jsonl', scored)
    old = rows('library-clarification-retrieval-24.jsonl')
    new = rows('admissions-actions-retrieval-24-final.jsonl')
    keys = ('all_required', 'wrong_scope_ranks', 'required', 'top5', 'scopes', 'batches')
    write('admissions-actions-retrieval-diff.jsonl', [dict(id=b['id'], before={k: a[k] for k in keys},
          after={k: b[k] for k in keys}) for a, b in zip(old, new)])
    print(json.dumps(dict(questions=len(scored), final_whole_pass=sum(r['final_whole_pass'] for r in scored),
                          citations=sum(len(r['citation_checks']) for r in final),
                          retrieval_complete=sum(r['all_required'] is True for r in new),
                          wrong_scope_hits=sum(len(r['wrong_scope_ranks']) for r in new)), indent=2))


if __name__ == '__main__':
    main()
