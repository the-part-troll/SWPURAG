"""离线核验完整向量快照。无需密钥，不发请求，校验全部通过后才写 run-*.json。"""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from embeddingExperiment.corpus import Corpus, digest_file, lock_snapshot, write_json
from embeddingExperiment.layout import resolve_snapshot
from embeddingExperiment.providers import MODELS


def require(value, message):
    if not value:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_calls(folder, job):
    with (folder / "requests.csv").open(encoding="utf-8-sig", newline="") as stream:
        calls = list(csv.DictReader(stream))
    require([int(r["id"]) for r in calls] == list(range(1, job["requests"] + 1)), "请求编号不连续")
    states = Counter(r["status"] for r in calls)
    for status, field in (("ok", "successful_requests"), ("retry", "retryable_errors"), ("too_large", "size_errors")):
        require(states[status] == job[field], f"请求计数不符 {field}")
    require(sum(int(r["inputs"]) for r in calls if r["status"] == "ok") == job["encoded_parts"],
            "成功批次的输入条数与编码片段总数不同")
    tokens = sum(int(r["prompt_tokens"] or r["total_tokens"] or 0) for r in calls)
    missing = sum(r["status"] == "ok" and not (r["prompt_tokens"] or r["total_tokens"]) for r in calls)
    require((tokens or None, missing) == (job["observed_tokens"], job["missing_usage"]), "用量不符")
    price = job["yuan_per_million"]
    cost = round(tokens * price / 1_000_000, 8) if not missing or price == 0 else None
    require(job["estimated_cost_cny"] == cost, "估算费用不符")


def check_matrix(folder, job, corpus, repeats):
    path = folder / "vectors.npy"
    require(digest_file(path) == job["vectors_sha256"], "向量文件摘要不符")
    matrix = np.load(path, allow_pickle=False, mmap_mode="r")
    require(matrix.shape == (len(corpus.rows), job["dimensions"]) and matrix.dtype == np.dtype("<f4"),
            f"矩阵形状或类型不符 {path}")
    # 固定小批量，避免将数 GiB 的矩阵同时放进内存。
    for start in range(0, len(matrix), 2048):
        block = matrix[start:start+2048]
        require(np.isfinite(block).all(), f"第 {start} 行附近存在非有限值")
        require(np.allclose(np.linalg.norm(block, axis=1), 1.0, rtol=0, atol=1e-5), "L2 范数异常")
    for start in range(0, len(repeats), 1024):
        pairs = repeats[start:start+1024]
        require(np.array_equal(matrix[pairs[:, 0]], matrix[pairs[:, 1]]), "重复输入对应的向量不同")
    seen = set()
    with (folder / "splits.jsonl").open(encoding="utf-8") as source:
        for line in source:
            item = json.loads(line)
            k, sizes = item["row"], item["part_chars"]
            require(k not in seen and 0 <= k < len(matrix), "分段行号重复或越界")
            row = corpus.rows[k]
            require(row["chunk_id"] == item["chunk_id"] and len(sizes) > 1 and min(sizes) > 0
                    and sum(sizes) == len(row["text"]), f"第 {k} 行分段映射不符")
            seen.add(k)
    require(len(seen) == job["split_rows"], "分段行数不符")


def verify(folder):
    source = read(folder / "corpus.json")
    require(source["limit"] is None, "请指定全库快照")
    v2 = source.get("input", "chunks.text") == "retrieval_chunks.search_text"
    corpus = Corpus(Path(source["database"]), None, folder.parent, v2=v2)
    require(corpus.sha == digest_file(folder / "rows.jsonl") == source["rows_sha256"], "行映射不符")
    for field in ("rows", "unique_texts", "corpus_sha256", "retrieval_sha256", "database_sha256", "source_manifest_sha256"):
        require(corpus.info.get(field) == source.get(field), f"语料签名不符 {field}")
    repeats = np.asarray([(ids[0], i) for ids in corpus.groups.values() for i in ids[1:]], dtype=np.int64)
    expected = {(m.provider, m.model_id, dim) for m in MODELS.values() for dim in m.dims}
    jobs = []
    with (folder / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        summary = {row["directory"]: row for row in csv.DictReader(stream)}
    for path in sorted(folder.glob("*/*/*/metadata.json")):
        job = read(path)
        key = (job["provider"], job["model"], job["dimensions"])
        label = path.parent.relative_to(folder).as_posix()
        require(key in expected and job["status"] == "completed", f"未完成或重复组合 {label}")
        expected.remove(key)
        require(job["normalization"] == "l2" and job["dtype"] == "float32", f"向量格式不符 {label}")
        for field in ("input", "rows", "unique_texts", "rows_sha256", "corpus_sha256"):
            require(job[field] == corpus.info[field], f"元数据不符 {label} {field}")
        require(label in summary and all((str(job[k]) if job[k] is not None else "") == v
                for k, v in summary[label].items() if k != "directory"), f"汇总表与元数据不符 {label}")
        check_calls(path.parent, job)
        check_matrix(path.parent, job, corpus, repeats)
        jobs.append(job)
        print("已核验", label, flush=True)
    require(not expected and len(summary) == len(jobs), f"缺少配置或汇总表行数错误 {expected}")
    totals = read(folder / "totals.json")
    require(totals["completed_jobs"] == totals["jobs"] == len(jobs), "已完成组合数不符")
    for field in ("requests", "observed_tokens", "missing_usage", "estimated_cost_cny"):
        values = [j[field] for j in jobs]
        value = None if None in values else round(sum(values), 8)
        require(totals[field] == value, f"总计不符 {field}")
    by_provider = defaultdict(Counter)
    for j in jobs:
        group = by_provider[j["provider"]]
        group["completed"] += 1
        for key in ("requests", "successful_requests", "observed_tokens", "missing_usage"):
            group[key] += j[key] or 0
    for name, group in by_provider.items():
        costs = [j["estimated_cost_cny"] for j in jobs if j["provider"] == name]
        group["estimated_cost_cny"] = None if None in costs else round(sum(costs), 8)
    start = min(datetime.fromisoformat(j["started_at"]) for j in jobs)
    end = max(datetime.fromisoformat(j["updated_at"]) for j in jobs)
    result = dict(snapshot=folder.name, started_at=start.isoformat(), last_job_update=end.isoformat(),
                  wall_seconds=int((end-start).total_seconds()), input=corpus.info["input"],
                  note="起止跨度包含试跑和中途暂停，各组合累计耗时存在并行重叠。金额按本轮参考价估算。",
                  rows_per_matrix=len(corpus.rows), rows_sha256=corpus.sha, corpus_sha256=corpus.signature,
                  duplicate_rows=len(repeats), verified_matrices=len(jobs), providers=dict(by_provider),
                  matrix_checks=["SHA-256", "shape", "float32", "finite", "L2 norm", "duplicate row consistency",
                                 "split row mapping", "request counts", "usage", "summary"],
                  totals=totals)
    output = folder / f"run-{start:%Y%m%d-%H%M%S}.json"
    write_json(output, result)
    print(f"核验通过，共 {len(jobs)} 组。{output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True, help="相对于 embeddingExperiment 的快照路径")
    args = parser.parse_args()
    target = resolve_snapshot(args.snapshot)
    with lock_snapshot(target):
        verify(target)
