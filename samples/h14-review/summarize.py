"""Save the reviewed answers separately from the original frozen H14 score."""

from hashlib import sha256
import json
from pathlib import Path


ROOT = Path('reports')


def records(name):
    return [json.loads(line) for line in (ROOT / name).read_text(encoding='utf-8').splitlines()]


def main():
    notes = {
        'H14': '第6段整行支持8月25日分馆未安排开放，因此未公布该日分馆开馆时间；未补常规钟点。',
        'P10': '分别引第6、7、10段，保留26日未安排、27日8:00–22:00及电话预约83032466。',
        'HR01': '同日总馆按第6段9:00–21:00安排，即9:00开馆，不套用分馆结论。',
        'HR02': '分馆常规8:00–22:00仅供参考；范围说明明确暑期表未覆盖8月31日，未声称实际当天开放或未安排开放。',
        'HR03': '换序仍分别答27日可20:30等候、26日未安排分馆开放，并保留预约电话。',
    }
    before = records('h14-review-before.jsonl')
    after = records('h14-review-after.jsonl')
    supplement = records('h14-review-after-hr02.jsonl')
    assert len(before) == len(after) == 5 and len(supplement) == 1 and supplement[0]['id'] == 'HR02'
    final = [supplement[0] if r['id'] == 'HR02' else r for r in after]
    scores, totals = [], {}
    for phase, rows in [('before', before), ('after', after), ('accepted', final)]:
        passed, citations = 0, 0
        for row in rows:
            result = row['result']
            assert row['returncode'] == 0 and len(row['evidence']) <= 5
            assert all(c['archive_verified'] and c['quote_verified'] for c in row['citation_checks'])
            source = {r['id']: r for r in row['evidence']}
            links = [dict(claim=c['text'], quote=q['quote'], url=source[q['id']]['url'],
                          raw_path=source[q['id']]['raw_path'], raw_sha256=source[q['id']]['raw_sha256'],
                          locator=source[q['id']]['locator']) for c in result['claims'] for q in c['citations']]
            # 人工核验结论与引文，不把程序的逐字匹配视为语义支持评分。
            failure = ('仍称缺少分馆安排，未使用完整表格作判断。' if phase == 'before' and row['id'] == 'H14'
                       else '常规参考已保留，但未明确说明暑期表未覆盖查询日。'
                       if phase != 'accepted' and row['id'] == 'HR02' else None)
            passed += failure is None
            citations += len(links)
            scores.append(dict(id=row['id'], phase=phase, status=result['status'], strict_pass=failure is None,
                               review=failure or notes[row['id']], citations=links,
                               scope_note=result.get('scope_note'), follow_up=result.get('follow_up')))
        totals[phase] = dict(records=len(rows), strict_pass=passed, verified_citations=citations)
    with (ROOT / 'h14-review-answer-scores.jsonl').open('x', encoding='utf-8') as stream:
        for row in scores:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')

    old = {r['id']: r for r in records('summer-services-retrieval-24.jsonl')}
    new = records('h14-review-retrieval-24.jsonl')
    assert len(new) == 24 and {r['id'] for r in new} == old.keys()
    assert all((r['all_required'], r['wrong_scope_ranks'], r['top5']) ==
               (old[r['id']]['all_required'], old[r['id']]['wrong_scope_ranks'], old[r['id']]['top5']) for r in new)
    result = dict(answers=totals, retrieval24=dict(records=24, necessary_complete=19, necessary_scored=19,
                  wrong_scope_cases=['P01'], changed_evidence=[]),
                  corpus_sha256=sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest(),
                  production_answer_sha256=sha256(Path('swpurag/answer.py').read_bytes()).hexdigest())
    with (ROOT / 'h14-review-answer-summary.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
