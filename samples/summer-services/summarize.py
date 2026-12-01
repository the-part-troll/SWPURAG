"""Save reviewed development scores without rewriting any frozen legacy labels."""

from hashlib import sha256
import json
from pathlib import Path

from swpurag.library_update_eval import apply_t01_rubric


ROOT = Path('reports')
PREFIX = 'summer-services'


def records(filename):
    return [json.loads(line) for line in (ROOT / filename).read_text(encoding='utf-8').splitlines()]


def save(filename, rows):
    with (ROOT / filename).open('x', encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')


def main():
    cases = json.loads(Path('samples/stage-21/acceptance.json').read_text(encoding='utf-8'))
    specs = {c['id']: c for c in cases}
    specs.update({c['id']: c for c in json.loads(Path('samples/summer-services/acceptance.json').read_text(encoding='utf-8'))})
    # 以下为逐条阅读原始输出与原件后的人工判定，不是按状态或摘录匹配自动评分。
    failures = {
        'before': {'P10': '未识别等候和预约服务。', 'SS01': '未取两日开放表和预约服务。',
                   'SS03': '单问未路由图书馆。', 'SS05': '将硕士外国语初试时间当作本科期末考试时间。',
                   'SS06': '保留考试信息，但错误推算馆舍日期并重复追问。'},
        'after': {'SS01': '说明未列分馆但仅说无法确认，没有明确答未安排开放。',
                  'SS03': '未补单问的图书馆路由。'},
        'after-final': {'SS01': '取证齐全，生成仅说不能确认，未明确答未安排开放。'},
        'after-verified': {}, 'full-qa-24': {}, 'full-qa-24-verified': {},
    }
    reviewed, totals = [], {}
    for phase, misses in failures.items():
        raw = records(f'{PREFIX}-{phase}.jsonl')
        count = 24 if phase.startswith('full-qa') else 9
        assert len(raw) == len({r['id'] for r in raw}) == count
        totals[phase] = dict(records=count, strict_pass=count-len(misses), citations=0)
        for row in raw:
            assert row['returncode'] == 0 and all(c['archive_verified'] and c['quote_verified']
                                                for c in row['citation_checks'])
            assert len([r for r in row['evidence'] if r.get('rank') is not None]) <= 5
            result, spec = row['result'], specs[row['id']]
            totals[phase]['citations'] += len(row['citation_checks'])
            sources = {r['id']: r for r in row['evidence']}
            citations = [dict(claim=c['text'], quote=q['quote'], url=sources[q['id']]['url'],
                              locator=sources[q['id']]['locator'], raw_path=sources[q['id']]['raw_path'],
                              raw_sha256=sources[q['id']]['raw_sha256'])
                         for c in result['claims'] for q in c['citations']]
            passed = row['id'] not in misses
            if passed:
                assert result['status'] == spec['expected_status']
            reviewed.append(dict(id=row['id'], phase=phase, question=row['question'],
                                 status=result['status'], expected_status=spec['expected_status'], strict_pass=passed,
                                 criteria=spec.get('required_claims', spec.get('criteria')),
                                 review=misses.get(row['id'], '人工核对必要结论、适用条件、缺口和引文支持均通过。'),
                                 claim_support_pass=not (phase == 'before' and row['id'] == 'SS05'),
                                 citations=citations, follow_up=result.get('follow_up'), scope_note=result.get('scope_note')))
    save(f'{PREFIX}-qa-scores.jsonl', reviewed)

    previous = {r['id']: r for r in records('collections-reference-retrieval-24.jsonl')}
    current = records(f'{PREFIX}-retrieval-24.jsonl')
    save(f'{PREFIX}-retrieval-diff.jsonl', [
        dict(id=r['id'], before_all=previous[r['id']]['all_required'], after_all=r['all_required'],
             before_wrong=previous[r['id']]['wrong_scope_ranks'], after_wrong=r['wrong_scope_ranks'],
             before_top5=previous[r['id']]['top5'], after_top5=r['top5']) for r in current])

    prior = {r['id']: r for r in records('collections-reference-regression-110-scored.jsonl')}
    regression, changes = [], []
    for row in records(f'{PREFIX}-regression-110.jsonl'):
        if row['id'] == 'T01':
            row = apply_t01_rubric(row, json.loads(Path('samples/library-update/t01-rubric.json').read_text(encoding='utf-8')))
        old = prior[row['id']]
        assert row['question'] == old['question'] and row['expected_status'] == old['expected_status']
        assert row['archived_top5_verified'] and len(row['top5']) <= 5 and not row['wrong_scope_ranks']
        assert len(row['required_group_ranks']) == len(old['required_group_ranks'])
        assert not any(a and not b for a, b in zip(old['required_group_ranks'], row['required_group_ranks']))
        state_same = (row['retrieval_status'], row['topic_statuses']) == (old['retrieval_status'], old['topic_statuses'])
        if not state_same:
            # 唯一例外显式登记，绝不改写H14的旧expected_status或把变化隐去。
            assert row['id'] == 'H14' and row['scopes']['library']['hours_schedule']['成都分馆'] == 'not_scheduled'
            assert [r['locator']['paragraph'] for r in row['top5']] == [6]
            changes.append(row['id'])
        regression.append(dict(row, legacy_state_unchanged=state_same,
                               development_note='同表日期内仅列总馆，本轮新增可引用的未安排开放依据。' if not state_same else None))
    assert len(regression) == 110
    save(f'{PREFIX}-regression-110-development.jsonl', regression)
    summary = dict(targeted=totals, retrieval24=dict(any_required=sum(r['any_required'] is True for r in current),
                   all_required=sum(r['all_required'] is True for r in current), scored=19,
                   wrong_scope_cases=[r['id'] for r in current if r['wrong_scope_ranks']]),
                   regression110=dict(all_required=sum(r['all_required'] is True for r in regression), scored=81,
                                      wrong_scope_hits=0, new_required_misses=[], legacy_retrieval_state_changes=changes),
                   partial_answer_cases=[c['id'] for c in cases if c['answerability'] == 'partial'],
                   corpus_sha256=sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest(),
                   production_sha256={str(p): sha256(p.read_bytes()).hexdigest() for p in Path('swpurag').glob('*.py')})
    with (ROOT / f'{PREFIX}-summary.json').open('x', encoding='utf-8') as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({k:v for k,v in summary.items() if k != 'production_sha256'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
