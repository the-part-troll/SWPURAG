"""逐组合断点续跑，保存调用明细、行对齐后的向量和统计。"""

import csv
import hashlib
import json
import random
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

import numpy as np

from embeddingExperiment.corpus import Corpus, batches, cut_position, digest_file, fragments, now, write_json
from embeddingExperiment.csv_help import write_help
from embeddingExperiment.providers import ENDPOINTS, MODELS, normalize, request_once

_help_lock = threading.Lock()


def fingerprint(text: str) -> bytes:
    return hashlib.sha256(text.encode()).digest()


def usage_text(stats: dict) -> str:
    tokens = stats["observed_tokens"]
    price = stats["estimated_cost_cny"]
    count = f"{tokens:,}" if tokens is not None else "未知"
    cost = f"约 {price:.8f} 元" if price is not None else "未知"
    return f"累计用时 {stats['elapsed_seconds']:.1f} 秒，已知 token 数 {count}，费用{cost}。"


def write_csv(path: Path, fields, rows, *, help_dir=None):
    temp = path.with_suffix(".csv.tmp")
    with temp.open("w", newline="", encoding="utf-8-sig") as out:
        writer = csv.DictWriter(out, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)
    # 并行组合共用一份 requests-help.md。
    with _help_lock:
        write_help(path, fields, help_dir)


def summarize(folder: Path):
    """每次包含这个快照下的所有已有组合，分多次执行也能得到一张汇总表。"""
    rows = []
    for path in sorted(folder.glob("*/*/*/metadata.json")):
        item = json.loads(path.read_text(encoding="utf-8"))
        item["directory"] = path.parent.relative_to(folder).as_posix()
        rows.append(item)
    fields = (
        "provider", "model", "dimensions", "status", "rows", "unique_texts", "encoded_parts",
        "split_rows", "elapsed_seconds", "request_seconds", "requests", "successful_requests",
        "retryable_errors", "size_errors", "prompt_tokens", "total_tokens", "observed_tokens",
        "missing_usage", "yuan_per_million", "estimated_cost_cny", "started_at", "updated_at",
        "rows_sha256", "directory",
    )
    write_csv(folder / "summary.csv", fields, rows)
    # 累计统计按组合汇总，同一个组合多次启动不会重复加上历史用量。
    totals = {
        "updated_at": now(), "jobs": len(rows),
        "completed_jobs": sum(r["status"] == "completed" for r in rows),
        "requests": sum(r["requests"] for r in rows),
        "elapsed_seconds": round(sum(r["elapsed_seconds"] for r in rows), 4),
        "request_seconds": round(sum(r["request_seconds"] for r in rows), 4),
        "observed_tokens": sum(r["observed_tokens"] or 0 for r in rows) or None,
        "missing_usage": sum(r["missing_usage"] for r in rows),
        "estimated_cost_cny": None,
    }
    if rows and all(r["estimated_cost_cny"] is not None for r in rows):
        totals["estimated_cost_cny"] = round(sum(r["estimated_cost_cny"] for r in rows), 8)
    write_json(folder / "totals.json", totals)
    return totals


class Job:
    def __init__(self, corpus: Corpus, alias: str, dim: int, session, api_key: str,
                 batch_size: int, pause: float):
        self.corpus = corpus
        self.model = MODELS[alias]
        self.dim = dim
        self.session = session
        self.api_key = api_key
        self.batch_size = batch_size
        self.pause = pause
        self.folder = corpus.folder / self.model.provider / self.model.directory / str(dim)
        self.meta_path = self.folder / "metadata.json"
        self.result = self.folder / "vectors.npy"
        self.checkpoint = self.folder / "checkpoint.sqlite3"
        self.identity = {
            "provider": self.model.provider, "model": self.model.model_id, "dimensions": dim,
            "endpoint": ENDPOINTS[self.model.provider],
            "rows_sha256": corpus.sha, "corpus_sha256": corpus.signature,
            "part_chars": self.model.part_chars, "input": corpus.info["input"],
            "normalization": "l2", "dtype": "float32", "split_policy": "char_weighted_l2_v1",
        }
        self.last_request_end = None

    def check_completed(self):
        """补跑可能由另一个进程完成。每次依据磁盘上的配置、完成标记和矩阵摘要判断。"""
        if not self.meta_path.is_file():
            return False
        self.meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if any(self.meta.get(k) != v for k, v in self.identity.items()):
            raise RuntimeError(f"{self.folder} 的配置不匹配，请用新 --name。")
        if self.meta["status"] != "completed":
            return False
        if not self.result.is_file() or digest_file(self.result) != self.meta["vectors_sha256"]:
            raise RuntimeError(f"{self.result} 缺失或校验失败，未自动重新计费。")
        return True

    def run(self, *, probe=False, stop=None, parallel=False):
        self.stop = stop
        self.folder.mkdir(parents=True, exist_ok=True)
        if self.meta_path.exists():
            if self.check_completed():
                print("  已完成，校验通过，跳过。", flush=True)
                return
            if not self.checkpoint.exists():
                raise RuntimeError(f"{self.folder} 缺少断点文件，请核对后再运行。")
        else:
            if self.checkpoint.exists() or self.result.exists():
                raise RuntimeError(f"{self.folder} 中存在来源未知的结果，未覆盖。")
            self.meta = {
                **self.identity, "rows": len(self.corpus.rows), "unique_texts": len(self.corpus.groups),
                "started_at": now(), "yuan_per_million": self.model.yuan_per_million,
                "rows_file": "../../../rows.jsonl", "runs": [],
            }

        self.started = time.perf_counter()
        with closing(sqlite3.connect(self.checkpoint)) as self.db:
            self.prepare()
            self.meta["runs"].append({
                "started_at": now(), "batch_size": self.batch_size, "pause": self.pause,
                "batch_chars": self.model.batch_chars, "cached_parts": len(self.known),
                "probe": probe, "parallel_model_runs": parallel,
            })
            try:
                self.report("running")
                # 试跑也复用全库断点，确认接口与返回维度后可直接续跑。
                if probe:
                    if not self.known:
                        self.encode_pending(first_only=True)
                    self.report("incomplete")
                    print(f"  {self.model.model_id} {self.dim} 维已有 {len(self.known)} 个有效片段。", flush=True)
                    return
                self.encode_pending()
                self.assemble()
                self.report("completed")
            except (Exception, KeyboardInterrupt):
                self.report("incomplete")
                raise
        # metadata 已标记完成后才移除本任务的临时向量缓存，保留调用和切分明细。
        self.checkpoint.unlink()
        print("  完成。" + usage_text(self.meta), flush=True)

    def prepare(self):
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS vectors (key BLOB PRIMARY KEY, vec BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS cuts (text TEXT PRIMARY KEY, pos INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS calls (
                id INTEGER PRIMARY KEY, at TEXT, inputs INTEGER, chars INTEGER,
                status TEXT, detail TEXT, prompt_tokens INTEGER, total_tokens INTEGER,
                request_seconds REAL, elapsed_seconds REAL
            );
        """)
        self.known = {r[0] for r in self.db.execute("SELECT key FROM vectors")}
        self.cuts = dict(self.db.execute("SELECT text, pos FROM cuts"))
        last = self.db.execute("SELECT MAX(elapsed_seconds) FROM calls").fetchone()[0]
        self.before = max(last or 0, self.meta.get("elapsed_seconds", 0))

    def elapsed(self):
        return round(self.before + time.perf_counter() - self.started, 4)

    def report(self, status: str):
        calls = self.db.execute("SELECT * FROM calls ORDER BY id")
        fields = [column[0] for column in calls.description]
        rows = [dict(row) for row in calls]
        if status != "running":
            write_csv(self.folder / "requests.csv", fields, rows, help_dir=self.corpus.folder)
        # 逐次优先使用输入 token，其次 total_tokens。缺失时不把不完整的费用当总额。
        observed = [r["prompt_tokens"] or r["total_tokens"] for r in rows]
        missing = sum(r["status"] == "ok" and n is None for r, n in zip(rows, observed))
        tokens = sum(n for n in observed if n is not None) or None
        price = self.meta["yuan_per_million"]
        cost = 0.0 if price == 0 else None
        if tokens is not None and not missing:
            cost = round(tokens * price / 1_000_000, 8)
        self.meta.update(
            status=status, updated_at=now(), elapsed_seconds=self.elapsed(),
            request_seconds=round(sum(r["request_seconds"] for r in rows), 4),
            requests=len(rows), successful_requests=sum(r["status"] == "ok" for r in rows),
            retryable_errors=sum(r["status"] == "retry" for r in rows),
            size_errors=sum(r["status"] == "too_large" for r in rows),
            encoded_parts=len(self.known), prompt_tokens=sum(r["prompt_tokens"] or 0 for r in rows) or None,
            total_tokens=sum(r["total_tokens"] or 0 for r in rows) or None,
            observed_tokens=tokens, missing_usage=missing, estimated_cost_cny=cost,
        )
        write_json(self.meta_path, self.meta)

    def encode_pending(self, *, first_only=False):
        unique = dict.fromkeys(
            part for text in self.corpus.groups
            for part in fragments(text, self.model.part_chars, self.cuts)
        )
        pending = (part for part in unique if fingerprint(part) not in self.known)
        # 按条数和字符预算双重组批。单条超出批预算时允许其单独请求。
        print(f"  计划 {len(unique):,} 种片段，已有 {len(self.known):,} 种。", flush=True)
        for i, batch in enumerate(batches(pending, self.batch_size, self.model.batch_chars), 1):
            self.submit(batch)
            if first_only:
                return
            if i % 100 == 0:
                self.report("running")
            if i == 1 or i % 50 == 0:
                print(f"  {self.model.directory}/{self.dim} 已保存 {len(self.known):,} 种片段，"
                      f"累计 {self.elapsed():.1f} 秒。", flush=True)

    def submit(self, texts):
        # 组批时已提前读入下一条。若上一批触发了拆分，重新检查这条是否已被覆盖。
        if self.cuts:
            texts = list(dict.fromkeys(
                part for text in texts for part in fragments(text, self.model.part_chars, self.cuts)
                if fingerprint(part) not in self.known
            ))
            if not texts:
                return
        for attempt in range(6):
            if self.stop is not None and self.stop.is_set():
                raise RuntimeError("已按要求保留断点并停止。")
            if self.last_request_end is not None:
                time.sleep(max(0.0, self.pause - (time.perf_counter() - self.last_request_end)))
            start = time.perf_counter()
            result = request_once(self.session, self.api_key, self.model, self.dim, texts)
            self.last_request_end = time.perf_counter()
            seconds = round(self.last_request_end - start, 6)
            # 用量与向量必须在同一事务落盘，保证同一次成功响应不会在恢复后重复提交。
            with self.db:
                self.db.execute(
                    "INSERT INTO calls VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (now(), len(texts), sum(map(len, texts)), result.status, result.detail,
                     result.prompt_tokens, result.total_tokens, seconds, self.elapsed()),
                )
                if result.status == "ok":
                    self.db.executemany("INSERT INTO vectors VALUES (?, ?)", (
                        (fingerprint(text), vec.tobytes())
                        for text, vec in zip(texts, result.vectors, strict=True)
                    ))
            if result.status == "ok":
                self.known.update(map(fingerprint, texts))
                return
            if result.status == "too_large":
                self.shrink(texts)
                return
            # 本轮 bge-m3 偶尔整批返回 20015。保留失败日志，仅把批次二分，原文不变。
            # 只有同一配置确实成功过才尝试；单条仍被拒绝就停下，不能据此裁剪或跳过文本。
            if (self.model.model_id == "BAAI/bge-m3" and self.known and len(texts) > 1
                    and result.status == "error" and result.detail.startswith("HTTP 400 / 20015，")):
                print(f"  bge-m3 该批 {len(texts)} 条收到 20015，按原文分两批重试。", flush=True)
                self.shrink(texts)
                return
            if result.status != "retry" or attempt == 5:
                raise RuntimeError(f"{self.model.model_id} / {self.dim} 维请求失败，{result.detail}。")
            delay = max(result.retry_after, 2 ** attempt + random.random())
            print(f"  {result.detail}，{delay:.1f} 秒后重试。", flush=True)
            time.sleep(delay)

    def shrink(self, texts):
        # 先缩小批次。只有单条仍被明确拒绝时才拆正文，持久化分界以便精确恢复。
        if len(texts) > 1:
            mid = len(texts) // 2
            groups = [texts[:mid], texts[mid:]]
        else:
            text = texts[0]
            if len(text) < 8:
                raise RuntimeError("极短文本仍被接口拒绝，请检查参数和服务限制。")
            mid = cut_position(text, len(text) // 2)
            with self.db:
                self.db.execute("INSERT INTO cuts VALUES (?, ?)", (text, mid))
            self.cuts[text] = mid
            groups = [[text[:mid]], [text[mid:]]]
        for group in groups:
            self.submit(group)

    def assemble(self):
        """按原始行号写回。长块使用各段字符数作权重，合并后再次 L2 归一化。"""
        temp = self.folder / "vectors.tmp.npy"
        mapping = self.folder / "splits.jsonl"
        matrix = np.lib.format.open_memmap(
            temp, mode="w+", dtype="<f4", shape=(len(self.corpus.rows), self.dim),
        )
        split_rows = 0
        try:
            with mapping.with_suffix(".jsonl.tmp").open("w", encoding="utf-8", newline="\n") as out:
                for text, indices in self.corpus.groups.items():
                    parts = list(fragments(text, self.model.part_chars, self.cuts))
                    values = []
                    for part in parts:
                        row = self.db.execute("SELECT vec FROM vectors WHERE key=?", (fingerprint(part),)).fetchone()
                        if row is None:
                            raise RuntimeError(f"第 {indices[0]} 行缺少片段，无法合成矩阵。")
                        values.append(np.frombuffer(row[0], dtype="<f4"))
                    if len(parts) == 1:
                        vector = values[0]
                    else:
                        lengths = list(map(len, parts))
                        vector = normalize(np.average(values, axis=0, weights=lengths))
                        split_rows += len(indices)
                        for i in indices:
                            out.write(json.dumps({"row": i, "chunk_id": self.corpus.rows[i]["chunk_id"],
                                                  "part_chars": lengths}) + "\n")
                    matrix[indices] = vector
            matrix.flush()
        finally:
            del matrix  # Windows 下释放映射后才可原子替换文件
        self.meta.update(split_rows=split_rows, vectors_sha256=digest_file(temp))
        mapping.with_suffix(".jsonl.tmp").replace(mapping)
        temp.replace(self.result)
