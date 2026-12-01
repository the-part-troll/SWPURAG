"""Apply the explicitly approved H14 exception without editing the legacy comparator."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from swpurag.library_update_eval import apply_t01_rubric
from swpurag.qa_eval import DB, qa_archive
from swpurag.routing_eval import read_only_store


HERE = Path('samples/h14-review')


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def records(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def review_h14(row, prior, rubric, chunks, archive):
    """Check the exact scope and selected archived row, never approve by ID alone."""
    scope = row['scopes']['library']
    assert row['question'] == prior['question'] == rubric['question']
    assert row['expected_status'] == prior['expected_status'] == rubric['legacy_expected_status']
    assert prior['retrieval_status'] == rubric['legacy_retrieval_status']
    assert row['retrieval_status'] == rubric['approved_retrieval_status']
    assert row['topic_statuses'] == {'library': rubric['approved_retrieval_status']}
    assert (scope['date'], scope['campus'], scope['building']) == (rubric['date'], rubric['campus'], rubric['building'])
    assert scope['hours_schedule'] == {rubric['building']: rubric['aspect']}
    assert not scope['clarification'] and not scope['unsupported']
    assert len(row['top5']) == 1
    hit = row['top5'][0]
    source = chunks[hit['chunk_id']]
    assert hit['rank'] == 1 and hit['url'] == source['url'] == rubric['source_url']
    assert hit['raw_sha256'] == source['raw_sha256'] == rubric['raw_sha256']
    assert hit['locator']['paragraph'] == source['locator']['paragraph'] == rubric['paragraph']
    assert hit['locator']['line'] == source['locator']['line'] == rubric['line']
    assert source['text'] == rubric['table_row'] and archive.verify(source)
    period = source['locator']['library_scope']
    assert period['effective_from'] <= rubric['date'] <= period['effective_to']
    assert period['building'] == '成都总馆' and '成都分馆' in source['building']
    return dict(approved=True, date_verified=True, building_verified=True, full_table_row_verified=True,
                archive_verified=True, legacy_retrieval_status=prior['retrieval_status'],
                reviewed_retrieval_status=row['retrieval_status'], required_group_ranks=[[hit['rank']]],
                source_url=source['url'], raw_path=source['raw_path'], raw_sha256=source['raw_sha256'],
                locator=source['locator'], quote=source['text'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    freeze = read_json(HERE / 'freeze.json')
    for name, digest in freeze['preserved_sha256_lf'].items():
        assert sha256(Path(name).read_bytes().replace(b'\r\n', b'\n')).hexdigest() == digest
    assert sha256(Path(DB).read_bytes()).hexdigest() == freeze['corpus_sha256']
    rubric = read_json(HERE / 'review-rubric.json')
    assert sha256((HERE / 'review-rubric.json').read_bytes().replace(b'\r\n', b'\n')).hexdigest() == freeze['review_rubric_sha256_lf']
    reference = Path('reports/collections-reference-regression-110-scored.jsonl')
    prior = {r['id']: r for r in records(reference)}
    baseline = {r['id']: r for r in records(Path('reports/summer-services-regression-110-development.jsonl'))}
    rows = records(args.results)
    assert len(rows) == 110 and {r['id'] for r in rows} == prior.keys() == baseline.keys()
    archive = qa_archive()
    reviewed, changed = [], []
    with read_only_store(DB) as store:
        chunks = {row['chunk_id']: row for row in store.current_chunks()}
        for row in rows:
            if row['id'] == 'T01':
                row = apply_t01_rubric(row, read_json(Path('samples/library-update/t01-rubric.json')))
            old = prior[row['id']]
            # 与原比较器保持相同的完整性、必要证据、错范围及状态要求。
            assert row['question'] == old['question'] and row['expected_status'] == old['expected_status']
            assert row['archived_top5_verified'] and len(row['top5']) <= 5
            assert len(row['required_group_ranks']) == len(old['required_group_ranks'])
            assert not any(a and not b for a, b in zip(old['required_group_ranks'], row['required_group_ranks']))
            assert not row['wrong_scope_ranks']
            if row['id'] == rubric['id']:
                approval = review_h14(row, old, rubric, chunks, archive)
            else:
                assert row['retrieval_status'] == old['retrieval_status']
                assert row['topic_statuses'] == old['topic_statuses']
                approval = None
            if row['top5'] != old['top5']:
                changed.append(row['id'])
            assert row['top5'] == baseline[row['id']]['top5']
            reviewed.append(dict(row, h14_review=approval, original_expected_status_preserved=True))
    with args.output.open('x', encoding='utf-8') as stream:
        for row in reviewed:
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    summary = dict(records=110, other_109_original_standard_passed=109,
                   approved_exceptions=['H14'], h14_review_necessary_complete='1/1',
                   legacy_necessary_complete=sum(r['all_required'] is True for r in reviewed),
                   legacy_necessary_scored=sum(r['all_required'] is not None for r in reviewed),
                   wrong_scope_hits=0, new_required_misses=[], changed_from_legacy=changed,
                   changed_from_b0fc64a=[], legacy_reference=str(reference),
                   corpus_sha256=freeze['corpus_sha256'], review_rubric_sha256_lf=freeze['review_rubric_sha256_lf'])
    with args.output.with_suffix('.summary.json').open('x', encoding='utf-8') as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
