"""Replay the unchanged original question at a fixed date without model calls."""

import argparse
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

from swpurag.answer import prepare_retrieval
from swpurag.qa_eval import DB
from swpurag.routing_eval import read_only_store


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 11, 16, 12, tzinfo=tz)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    cases = json.loads(Path('samples/summer-services/acceptance.json').read_text(encoding='utf-8'))
    case = next(row for row in cases if row['id'] == 'SS06')
    with read_only_store(DB) as store, patch('swpurag.library_scope.datetime', FixedDatetime):
        trace = {}
        evidence, routes, scopes = prepare_retrieval(store, case['question'], 'scoped', 5, trace=trace)
    record = dict(id=case['id'], question=case['question'], basis_date='2026-11-16',
                  routes=routes, scopes=scopes, trace=trace, evidence=evidence,
                  model_called=False)
    with args.output.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(record, ensure_ascii=False) + '\n')
    print(json.dumps(scopes['library'], ensure_ascii=False))


if __name__ == '__main__':
    main()
