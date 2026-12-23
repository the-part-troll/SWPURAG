"""在 PyCharm 中运行此文件。无参数仅预览，传入 --run 才会向云端提交正文。"""

import argparse
from contextlib import nullcontext
import json
import math
import re
import shutil
import sqlite3
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    parser.add_argument("--v2", action="store_true", help="使用阶段 4.3 的完整库及带前缀的检索输入")
    parser.add_argument("--db", type=Path, help="SQLite 语料库")
    parser.add_argument("--name", help="实验名称，默认 baseline，--v2 时默认 v2-parent-child")
    parser.add_argument("--workers", type=int, default=1, help="同时运行的独立模型与维度组合数，默认 1")
    parser.add_argument("--probe", action="store_true", help="配合 --run 为每组试跑首批，正式续跑复用断点")
    parser.add_argument("--resume-incomplete", action="store_true",
                        help="只重启已退出并明确标记 incomplete 的组合，其他组合可继续运行")
    parser.add_argument("--limit", type=int, help="只取按 chunk_id 排序的前 N 行，单独保存")
    parser.add_argument("--model", nargs="+", choices=MODELS, help="模型简称，留空选择全部")
    parser.add_argument("--dim", nargs="+", type=int, choices=DIMENSIONS, help="维度，留空选择全部适用维度")
    parser.add_argument("--batch-size", type=int, default=32, help="每批条数上限，默认 32，最多 64")
    parser.add_argument("--pause", type=float, default=0, help="相邻请求之间的最短等待秒数")
    args = parser.parse_args()
    if args.probe and not args.run:
        parser.error("--probe 需要配合 --run，试跑会调用云端服务。")
    if args.resume_incomplete and (not args.run or args.probe or not args.model):
        parser.error("--resume-incomplete 请同时指定 --run 和 --model，不与 --probe 一起使用。")
    if not 1 <= args.workers <= 14:
        parser.error("--workers 请使用 1 至 14。")
    if args.name is None:
        args.name = "v2-parent-child" if args.v2 else "baseline"
    if args.db is None:
        args.db = ROOT / ("dataPreparationExperiment/datasets/v2-full/corpus.sqlite3"
                          if args.v2 else "data/corpus.sqlite3")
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
    print(f"向量化输入 {corpus.info['input']}，并行组合数上限 {args.workers}")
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


def encode(args, corpus, keys):
    """每个组合独立使用连接和断点。主线程持有快照锁并串行更新汇总。"""
    stop = threading.Event()

    def work(alias, dim):
        if stop.is_set():
            return
        model = MODELS[alias]
        print(f"启动 {model.model_id}  {dim} 维", flush=True)
        with requests.Session() as session:
            job = Job(corpus, alias, dim, session, keys[model.provider], args.batch_size, args.pause)
            # 按模型和维度独占断点。补跑只接手已退出的组合，不创建新组合、不接手 running。
            if args.resume_incomplete and not job.meta_path.is_file():
                raise ValueError("没有可补跑的元数据。")
            with lock_snapshot(job.folder):
                if args.resume_incomplete:
                    state = json.loads(job.meta_path.read_text(encoding="utf-8"))["status"]
                    if state != "incomplete":
                        raise ValueError(f"该组合状态为 {state}，无需单独补跑。")
                job.run(probe=args.probe, stop=stop, parallel=args.workers > 1)

    errors = []
    guard = nullcontext() if args.resume_incomplete else lock_snapshot(corpus.folder)
    with guard, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(work, *task): task for task in args.tasks}
        try:
            for future in as_completed(futures):
                try:
                    future.result()
                except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
                    alias, dim = futures[future]
                    message = f"{alias}/{dim} {exc}"
                    errors.append((alias, dim, message))
                    print(message, file=sys.stderr, flush=True)
                    if args.workers == 1:
                        break
        finally:
            stop.set()
            pool.shutdown(wait=True, cancel_futures=True)
            # 补跑时优先让仍在运行的主进程统一汇总，避免两个进程同时写 CSV。
            if args.resume_incomplete:
                try:
                    with lock_snapshot(corpus.folder):
                        totals = summarize(corpus.folder)
                except RuntimeError:
                    totals = None
            else:
                totals = summarize(corpus.folder)
    unresolved = []
    for alias, dim, message in errors:
        # 不因历史失败而误报补跑后的结果。此处只读本机文件，不再提交请求。
        if args.workers > 1 and not args.probe and not args.resume_incomplete:
            previous = Job(corpus, alias, dim, None, "", args.batch_size, args.pause)
            if previous.check_completed():
                print(f"{alias}/{dim} 已由单独补跑完成，矩阵校验通过。")
                continue
        unresolved.append(message)
    if unresolved:
        raise RuntimeError("以下组合未完成，成功批次可续跑。\n" + "\n".join(unresolved))
    return totals


def main():
    args = arguments()
    try:
        corpus = Corpus(args.db, args.limit, HERE / "outputs" / args.name, v2=args.v2)
        preview(args, corpus)
        if not args.run:
            print("仅预览，未读取密钥、未发送请求、未创建结果文件。正式执行请加 --run。")
            return 0
        providers = {MODELS[alias].provider for alias, _ in args.tasks}
        keys = load_keys(HERE / ".env", providers)
        if args.resume_incomplete and not (corpus.folder / "corpus.json").is_file():
            raise ValueError("未找到现有快照，不能单独补跑。")
        corpus.save()
        totals = encode(args, corpus, keys)
        if totals is None:
            print("已完成指定组合，快照汇总由主进程更新。")
            return 0
        if args.probe:
            print("所选组合首批校验通过。移除 --probe 后继续同一份快照。")
            return 0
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
