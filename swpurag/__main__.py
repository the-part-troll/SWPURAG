"""采集清单中的官网资料、离线导入归档，或查看现有语料库统计。"""

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

from .capture import capture
from .discover import CURRENT_MANIFESTS
from .discovery_import import pair_captures, read_manifest
from .ingest import import_capture
from .store import Store


def fetch_pages(store, args):
    pages = read_manifest(args.manifest, args.sample)
    failed = False
    for index, page in enumerate(pages):
        if index:
            time.sleep(1)
        receipt = capture(page, args.data_dir)
        result = import_capture(store, page, receipt, args.data_dir)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        failed |= result["status"] == "failed"
    return int(failed)


def import_archives(store, args):
    paths = CURRENT_MANIFESTS if args.all else [args.manifest or CURRENT_MANIFESTS[0]]
    failed = False
    for path in paths:
        pages = read_manifest(path, args.sample)
        pairs = pair_captures(pages, args.captures or path.with_name("captures.json"))
        for page, receipt in pairs:
            result = import_capture(store, page, receipt, args.data_dir)
            if not args.all or result["status"] == "failed":
                print(json.dumps(result, ensure_ascii=False), flush=True)
            failed |= result["status"] == "failed"
        if args.all:
            print(f"{path}  {len(pairs)} 篇", flush=True)
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="原件所在的 data 目录")
    parser.add_argument("--db", type=Path, help="默认使用 data 目录下的 corpus.sqlite3")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("stats", help="只读查看库规模与导入统计")
    fetch = commands.add_parser("fetch", help="联网采集并导入清单中的 URL")
    fetch.add_argument("--manifest", type=Path, default=CURRENT_MANIFESTS[0])
    fetch.add_argument("--sample", help="仅处理清单中的指定 ID")
    replay = commands.add_parser("import", help="从已归档的 HTML/PDF 离线导入")
    source = replay.add_mutually_exclusive_group()
    source.add_argument("--manifest", type=Path, help="pages.json 文件")
    source.add_argument("--all", action="store_true", help="按登记顺序回放所有批次")
    replay.add_argument("--captures", type=Path, help="默认使用清单同目录的 captures.json")
    replay.add_argument("--sample", help="仅处理清单中的指定 ID")
    args = parser.parse_args()
    if args.command == "import" and args.all and (args.captures or args.sample):
        parser.error("--all 使用每批自己的完整清单与配套收据")

    db_path = args.db or args.data_dir / "corpus.sqlite3"
    try:
        if args.command == "stats":
            with Store(db_path, data_dir=args.data_dir, read_only=True) as store:
                print(json.dumps(store.stats(), ensure_ascii=False))
            return 0
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with Store(db_path, data_dir=args.data_dir) as store:
            if args.command == "fetch":
                return fetch_pages(store, args)
            return import_archives(store, args)
    except (KeyError, OSError, ValueError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
