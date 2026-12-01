"""Keep the reviewed answer judgements separate from the independent first run."""

from hashlib import sha256
import json
from pathlib import Path

from swpurag.qa_eval import DB
from swpurag.routing_eval import read_only_store


ROOT = Path('reports')
PREFIX = 'collections-reference'
# 人工逐条核对结论、适用范围与引文后的判定；不把逐字摘录校验等同于语义支持。
BEFORE_FAILURES = {
    'P07': '仅答D类，缺1996年数字分类旧书的位置与限制。',
    'P12': '误走招生；收藏地点及OPAC均无证据。',
    'CR01': '要求补分类，未说明已有年份不符合A107条款。',
    'CR03': '误走招生，未答一般收藏地点。',
}
REVIEWS = {
    'P07': '原段2同时支持A107位置、不开放与不外借；原段16支持D类A501及可外借。',
    'P12': '指南2支持成都分馆收藏纸本；18支持OPAC查询，版次入藏和今天在架分别保留缺口。',
    'CR01': '仅以A107条款说明条件，未将2001年图书判入A107；其位置及外借未知。',
    'CR02': '分馆D分类项与分馆一楼不外借规定共同支持，未混入总馆A501。',
    'CR03': '直接回答成都分馆，未附加不必要澄清。',
    'QL06': 'TP分类与同版本分馆三楼规定共同支持，不能外借。',
    'C01': '总馆A505同段同时支持TP位置及中文图书可外借。',
    'C02': '指南18支持我的图书馆、移动图书馆续借入口，未推断续借资格。',
    'C03': '未使用成都资料推断南充位置及外借。',
    'CL01': '分馆TU分类项与四楼不外借段共同支持。',
    'CL02': 'TU精确分类项与分馆四楼不外借段共同支持。',
    'CL03': 'TH机械仪表分类项与四楼不外借段共同支持。',
    'CL04': '科学类无法唯一定位，追问具体类别或索书号。',
}


def read_records(name):
    return [json.loads(line) for line in (ROOT / name).read_text(encoding='utf-8').splitlines()]


def main():
    reviews = []
    citation_counts = {}
    for phase in ('before', 'after'):
        records = read_records(f'{PREFIX}-{phase}.jsonl')
        citation_counts[phase] = 0
        for row in records:
            evidence = {r['id']: r for r in row['evidence']}
            checks = row['citation_checks']
            assert all(c['archive_verified'] and c['quote_verified'] for c in checks)
            citation_counts[phase] += len(checks)
            result = row['result']
            citations = []
            for claim in result['claims']:
                for cite in claim['citations']:
                    source = evidence[cite['id']]
                    citations.append(dict(claim=claim['text'], quote=cite['quote'], url=source['url'],
                                          raw_path=source['raw_path'], raw_sha256=source['raw_sha256'],
                                          locator=source['locator']))
            failed = phase == 'before' and row['id'] in BEFORE_FAILURES
            reviews.append(dict(id=row['id'], phase=phase, status=result['status'], strict_pass=not failed,
                                review=BEFORE_FAILURES[row['id']] if failed else REVIEWS[row['id']],
                                top5=[dict(chunk_id=e['chunk_id'], url=e['url'], locator=e['locator'])
                                      for e in row['evidence']], citations=citations,
                                follow_up=result.get('follow_up'), elapsed_ms=row['elapsed_ms']))
    with (ROOT / f'{PREFIX}-scores.jsonl').open('x', encoding='utf-8') as stream:
        for row in reviews:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')

    previous = {r['id']: r for r in read_records('exam-eve-retrieval-24-final.jsonl')}
    current = read_records(f'{PREFIX}-retrieval-24.jsonl')
    with (ROOT / f'{PREFIX}-retrieval-diff.jsonl').open('x', encoding='utf-8') as stream:
        for row in current:
            old = previous[row['id']]
            record = dict(id=row['id'], before_all=old['all_required'], after_all=row['all_required'],
                          before_any=old['any_required'], after_any=row['any_required'],
                          before_wrong=old['wrong_scope_ranks'], after_wrong=row['wrong_scope_ranks'],
                          before_top5=old['top5'], after_top5=row['top5'],
                          ranking_changed=[r['chunk_id'] for r in old['top5']] !=
                                          [r['chunk_id'] for r in row['top5']])
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')
    with read_only_store(DB) as store:
        stats = store.stats()
    summary = dict(before_pass=sum(r['strict_pass'] for r in reviews if r['phase'] == 'before'),
                   after_pass=sum(r['strict_pass'] for r in reviews if r['phase'] == 'after'),
                   cases_per_phase=13, citation_counts=citation_counts, stats=stats,
                   corpus_sha256=sha256(Path(DB).read_bytes()).hexdigest(),
                   independent_first_run_unchanged=True,
                   scoring='人工判定只用于本轮开发回归，不修改独立首跑评分。')
    (ROOT / f'{PREFIX}-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n',
                                               encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
