"""Replay the expansion acceptance through the normal CLI and verify archived evidence."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from swpurag.answer import prepare_retrieval
from swpurag.qa_eval import qa_archive
from swpurag.routing_eval import read_only_store


def load_key():
    # 沿用服务端本地配置，凭据不写入验收记录或命令行。
    path = ROOT / 'envir/.env'
    if not os.environ.get('DEEPSEEK_API_KEY') and not os.environ.get('SWPURAG_API_KEY') and path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            key, sep, value = line.partition('=')
            if sep and key.strip() in ('DEEPSEEK_API_KEY', 'SWPURAG_API_KEY', 'SWPURAG_MODEL', 'SWPURAG_BASE_URL'):
                os.environ[key.strip()] = value.strip().strip('\"\'')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('ask', 'regression'))
    parser.add_argument('--db', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    os.chdir(ROOT)
    archive = qa_archive()
    if args.phase == 'ask':
        path = ROOT / 'samples/campus-services/acceptance.json'
        frozen = json.loads(path.with_name('freeze.json').read_text(encoding='utf-8'))
        assert sha256(path.read_bytes()).hexdigest() == frozen['questions_sha256']
        cases = json.loads(path.read_text(encoding='utf-8'))
        load_key()
        env = dict(os.environ, PYTHONIOENCODING='utf-8', SWPURAG_MODEL='deepseek-flash')
        with args.output.open('x', encoding='utf-8') as output:
            for case in cases:
                started = perf_counter()
                run = subprocess.run([sys.executable, '-B', '-m', 'swpurag', '--db', str(args.db),
                                      'ask', case['question'], '--json'], cwd=ROOT, env=env,
                                     capture_output=True, text=True, encoding='utf-8', timeout=150)
                result = json.loads(run.stdout) if run.stdout.strip().startswith('{') else None
                record = dict(case, result=result, returncode=run.returncode,
                              elapsed_ms=round((perf_counter() - started) * 1000),
                              archived=bool(result) and all(archive.verify(r) for r in result['evidence']))
                output.write(json.dumps(record, ensure_ascii=False) + '\n')
                output.flush()
                print(case['id'], result and result['status'], 'archived', record['archived'], flush=True)
    else:
        paths = ('reports/h14-review-regression-110-approved.jsonl', 'reports/h14-review-retrieval-24.jsonl')
        with read_only_store(args.db) as store, args.output.open('x', encoding='utf-8') as output:
            for path in paths:
                for line in Path(path).read_text(encoding='utf-8').splitlines():
                    old = json.loads(line)
                    trace = {}
                    evidence, topics, scopes = prepare_retrieval(store, old['question'], 'scoped', 5, trace=trace)
                    ids = [r['chunk_id'] for r in evidence if r['rank'] is not None]
                    prior = [r['chunk_id'] for r in old['top5']]
                    row = dict(id=old['id'], question=old['question'], old_ids=prior, new_ids=ids,
                               ranks_unchanged=ids == prior, topics=list(topics), scopes=scopes,
                               all_archived=all(archive.verify(r) for r in evidence))
                    output.write(json.dumps(row, ensure_ascii=False) + '\n')
                    if not row['ranks_unchanged']:
                        print('changed', old['id'], list(topics), prior, ids, flush=True)
        print('regression saved', args.output)


if __name__ == '__main__':
    main()
