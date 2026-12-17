"""在 PyCharm 中运行此文件。无参数仅预览，传入 --run 才会向云端提交正文。"""

import argparse
import math
import re
import shutil
import sqlite3
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))  # 从任意工作目录启动，仍能复用项目的只读查询

from embeddingExperiment.corpus import Corpus, batches, fragments, lock_snapshot
from embeddingExperiment.pipeline import Job, summarize, usage_text
from embeddingExperiment.providers import DIMENSIONS, MODELS, load_keys


def arguments():
    parser = argparse.ArgumentParser(description="云端正文向量化。无参数只预览计划，不请求接口。")
    parser.add_argument("--run", action="store_true", help="实际请求云端，可能产生费用")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "corpus.sqlite3", help="SQLite 语料库")
    parser.add_argument("--name", default="baseline", help="实验名称，清洗方式变化或重新跑时可改名")
    parser.add_argument("--limit", type=int, help="只取按 chunk_id 排序的前 N 行，单独保存")
    parser.add_argument("--model", nargs="+", choices=MODELS, help="模型简称，留空选择全部")
    parser.add_argument("--dim", nargs="+", type=int, choices=DIMENSIONS, help="维度，留空选择全部适用维度")
    parser.add_argument("--batch-size", type=int, default=32, help="每批条数上限，默认 32，最多 64")
    parser.add_argument("--pause", type=float, default=0, help="相邻请求之间的最短等待秒数")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w-]{1,60}", args.name) or Path(args.name).is_reserved():
        parser.error("--name 请输入 1 至 60 个字母、汉字、数字、横线或下划线，避开系统保留名称。")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit 必须为正整数。")
    if not 1 <= args.batch_size <= 64 or not math.isfinite(args.pause) or args.pause < 0:
        parser.error("--batch-size 需在 1 至 64 之间，--pause 必须是非负秒数。")
    args.tasks = [
        (alias, dim) for alias in dict.fromkeys(args.model or MODELS)
        for dim in MODELS[alias].dims if dim in (args.dim or DIMENSIONS)
    ]
    if not args.tasks:
        parser.error("所选模型没有支持所选维度的组合。")
    return args


def preview(args, corpus):
    print(f"语料库 {corpus.info['database']}\n输出位置 {corpus.folder}")
    print(f"共 {len(corpus.rows):,} 行，{len(corpus.groups):,} 种不同正文，"
          f"去重后 {corpus.info['unique_chars']:,} 字符。")
    calls = 0
    for alias in dict.fromkeys(args.model or MODELS):
        dims = [dim for key, dim in args.tasks if key == alias]
        model = MODELS[alias]
        parts = dict.fromkeys(
            part for text in corpus.groups for part in fragments(text, model.part_chars, {})
        )
        count = sum(1 for _ in batches(parts, args.batch_size, model.batch_chars))
        calls += count * len(dims)
        print(f"  {model.model_id}  {', '.join(map(str, dims)) or '无适用维度，跳过'}"
              f"  每维预计 {count:,} 批，参考价 {model.yuan_per_million:g} 元/百万 token")
    size = 4 * len(corpus.rows) * sum(dim for _, dim in args.tasks) / 2**30
    free = shutil.disk_usage(HERE).free / 2**30
    print(f"共 {len(args.tasks)} 组，从零开始预计 {calls:,} 次请求（不含重试和额外拆分）。")
    print(f"最终矩阵约 {size:.2f} GiB，另需快照与临时缓存空间。当前可用 {free:.2f} GiB。")


def main():
    args = arguments()
    try:
        corpus = Corpus(args.db, args.limit, HERE / "outputs" / args.name)
        preview(args, corpus)
        if not args.run:
            print("仅预览，未读取密钥、未发送请求、未创建结果文件。正式执行请加 --run。")
            return 0
        providers = {MODELS[alias].provider for alias, _ in args.tasks}
        keys = load_keys(HERE / ".env", providers)
        with lock_snapshot(corpus.folder), requests.Session() as session:
            corpus.save()
            for i, (alias, dim) in enumerate(args.tasks, 1):
                model = MODELS[alias]
                print(f"[{i}/{len(args.tasks)}] {model.model_id}  {dim} 维", flush=True)
                job = Job(corpus, alias, dim, session, keys[model.provider], args.batch_size, args.pause)
                try:
                    job.run()
                finally:
                    totals = summarize(corpus.folder)
        print(f"此快照已完成 {totals['completed_jobs']}/{totals['jobs']} 个已启动组合，" + usage_text(totals))
        print(f"全部所选组合已完成。汇总表 {corpus.folder / 'summary.csv'}")
        return 0
    except KeyboardInterrupt:
        print("\n已停止。已提交到本地断点的成功批次会在下次运行时复用。", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        print(f"向量化停止。{exc}\n请处理错误后用相同参数继续。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
