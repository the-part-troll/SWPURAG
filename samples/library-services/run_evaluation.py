"""Record library service development checks without changing the independent benchmark."""

import argparse
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import subprocess
from time import perf_counter
from unittest.mock import patch

from swpurag.answer import AnswerError, answer_question, prepare_retrieval
from swpurag.qa_eval import DB, corpus_digest, indexed_samples, qa_archive, read_json
from swpurag.routing_eval import read_only_store


HERE = Path('samples/library-services')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('before', 'after', 'retrieval', 'retry', 'model-inputs'))
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--only', nargs='+')
    args = parser.parse_args()
    freeze = read_json(HERE / 'freeze.json')
    raw = (HERE / 'acceptance.json').read_bytes().replace(b'\r\n', b'\n')
    if sha256(raw).hexdigest() != freeze['acceptance_sha256_lf'] or corpus_digest() != freeze['corpus_sha256']:
        raise ValueError('Frozen questions or corpus changed')
    original = read_json(Path('samples/stage-21/acceptance.json'))
    if args.phase == 'retrieval':
        # 只复用原评分和定位逻辑，不调用绑定生产基线的旧执行入口。
        evaluate = import_module('samples.stage-21.run_evaluation')
        archive = qa_archive()
        samples = indexed_samples(archive)
        with read_only_store(DB) as store, args.output.open('x', encoding='utf-8') as stream:
            rows = {row['chunk_id']: row for row in store.current_chunks()}
            for case in original:
                trace = {}
                start = perf_counter()
                evidence, topics, scopes = prepare_retrieval(store, case['question'], limit=5, trace=trace)
                record = evaluate.ranking_record(case, 'lexical', evidence, topics, scopes, trace,
                                                (perf_counter() - start) * 1000, rows, archive, samples,
                                                {url: key for key, url in samples.items()})
                stream.write(json.dumps(record, ensure_ascii=False) + '\n')
    else:
        if args.phase == 'before':
            subprocess.run(['git', 'diff', '--exit-code', freeze['baseline_commit'], '--', 'swpurag'], check=True)
        cases = [c for c in original if c['id'] in ('P08', 'P09', 'P23', 'P02')]
        cases += read_json(HERE / 'acceptance.json')
        # 指定的专业引文、校外认证、还书边界和校历/馆舍回归均复用原问句。
        cases += [c for c in read_json(Path('samples/stage-fixes/acceptance.json')) if c['id'] == 'R01']
        cases += [c for c in read_json(Path('samples/qa-independent/library.json')) if c['id'] == 'QL02']
        cases += [c for c in read_json(Path('samples/boundary-acceptance.json')) if c['id'] == 'B07']
        cases += [c for c in read_json(Path('samples/calendar-column/unseen.json')) if c['id'] in ('U03',)]
        if args.phase == 'model-inputs':
            # 在模型请求边界离线重放，留存组装后的输入，不重复付费调用或更改首跑答案。
            with read_only_store(DB) as store, args.output.open('x', encoding='utf-8') as stream:
                for case in cases:
                    requests = []

                    def capture(question, evidence, system_prompt, subquestions=(), query_scope=None):
                        requests.append(dict(question=question, evidence=evidence, system_prompt=system_prompt,
                                             subquestions=subquestions, query_scope=query_scope))
                        raise AnswerError('Offline input capture')

                    with patch('swpurag.answer.request_model', capture):
                        answer_question(store, case['question'], method='scoped')
                    stream.write(json.dumps(dict(id=case['id'], phase='offline_boundary_replay',
                                                 requests=requests), ensure_ascii=False) + '\n')
        else:
            runner = import_module('samples.answer-gaps.run_evaluation')
            runner.record_cases(cases, args.phase, args.output, freeze, args.only)


if __name__ == '__main__':
    main()
