"""云端向量组的段落召回初评。无参数仅核验，--run 允许补齐缺失的问句向量。"""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
import requests

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE.parent
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from embeddingExperiment.corpus import corpus_signature, digest_file, lock_snapshot, read_current_chunks, write_json
from embeddingExperiment.evaluation.dataset import DATASET, TOP_KS, read_questions, top_k_ids
from embeddingExperiment.layout import available, dated_folder, resolve_snapshot
from embeddingExperiment.pipeline import write_csv
from embeddingExperiment.providers import MODELS, load_keys, request_once

# 沿用初评的 Qwen 提示，包括 Query: 后不加空格。BGE 中文检索提示只作用于问句。
QWEN_PREFIX = "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"
TASKS = [(alias, d) for alias, m in MODELS.items() for d in m.dims]
PREFIXES = {
    a: QWEN_PREFIX if a.startswith("qwen") else "为这个句子生成表示以用于检索相关文章：" if a == "bge-zh" else ""
    for a in MODELS
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def index_dir(snapshot, alias, dim):
    model = MODELS[alias]
    return snapshot / model.provider / model.directory / str(dim)


def preflight(snapshot):
    """所有检查均在首次请求前完成。版本或引用不匹配就整轮停止。"""
    expected, questions = read_questions()
    rows = read_current_chunks(ROOT / expected["database"])
    info = read_json(snapshot / "corpus.json")
    check(len(questions) == len({q[1] for q in questions}) == 31, "需要 v1 的 31 道不同问题。")
    check(info["corpus_sha256"] == expected["corpus_sha256"] == corpus_signature(rows),
          "标注、数据库和语料快照的签名不一致。")
    check(info["rows"] == expected["current_chunks"] == len(rows), "语料行数不一致。")
    mapping = snapshot / "rows.jsonl"
    check(digest_file(mapping) == info["rows_sha256"], "行映射校验失败。")
    texts = {}
    with mapping.open(encoding="utf-8") as stream:
        for i, (row, line) in enumerate(zip(rows, stream, strict=True)):
            item = json.loads(line)
            check(i == item["row"] and row["chunk_id"] == item["chunk_id"] and row["text"] == item["text"],
                  f"行映射与数据库不一致，行号 {i}。")
            texts[item["chunk_id"]] = item["text"]
    ids = np.asarray(list(texts), dtype=np.int64)
    check(len(ids) == len(rows) and np.all(np.diff(ids) > 0), "chunk_id 应唯一且按升序排列。")
    source = DATASET / "questions.jsonl"
    labels = [json.loads(s) for s in source.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    for q in labels:
        for ref in q["relevant_chunks"]:
            cid = ref["chunk_id"]
            check(ref["quote"].strip() and ref["quote"] in texts.get(cid, ""),
                  f"{q['qid']} 的正例 {cid} 已失效。")
    print("题目、正例引文和行映射核对通过，正在校验所有正文矩阵。", flush=True)
    hashes = {}
    for alias, dim in TASKS:
        folder = index_dir(snapshot, alias, dim)
        meta = read_json(folder / "metadata.json")
        path = folder / "vectors.npy"
        mat = np.load(path, mmap_mode="r", allow_pickle=False)
        check(meta["status"] == "completed" and meta["model"] == MODELS[alias].model_id
              and meta["provider"] == MODELS[alias].provider and meta["dimensions"] == dim
              and meta["normalization"] == "l2" and meta["input"] == "chunks.text"
              and meta["rows_sha256"] == info["rows_sha256"] and meta["corpus_sha256"] == info["corpus_sha256"]
              and (folder / meta["rows_file"]).samefile(mapping)
              and mat.shape == (len(ids), dim) and mat.dtype == np.float32
              and digest_file(path) == meta["vectors_sha256"], f"{folder} 与语料或配置不匹配。")
        hashes[f"{alias}-{dim}"] = meta["vectors_sha256"]
        del mat
    experiment = {
        "dataset": DATASET.relative_to(ROOT).as_posix(), "questions_sha256": digest_file(source),
        "review_status": dict(Counter(q["review_status"] for q in labels)),
        "snapshot": snapshot.relative_to(BASE).as_posix(), "corpus_sha256": info["corpus_sha256"],
        "rows_sha256": info["rows_sha256"], "rows": len(ids), "vectors_sha256": hashes,
        "query_prefixes": PREFIXES, "top_ks": list(TOP_KS),
        "ranking": "L2 normalized dot product DESC, chunk_id ASC",
        "question_count": len(questions), "relevant_pairs": sum(len(q[2]) for q in questions),
        "unique_relevant": len(set().union(*(q[2] for q in questions))),
    }
    return questions, ids, experiment


def cache_spec(meta):
    """目录名只标明题集版本。按问句、检索提示和向量签名核验缓存身份。"""
    return {field: meta[field] for field in
            ("questions_sha256", "query_prefixes", "rows_sha256", "vectors_sha256")}


def evaluation_folder(snapshot, meta, allow_api):
    parent = snapshot / "evaluation"
    spec = cache_spec(meta)
    for file in sorted(parent.glob(f"{DATASET.name}*/query_cache/inputs.json")):
        if read_json(file) == spec:
            return file.parents[1]
    check(allow_api, "找不到匹配题集、前缀和向量的缓存，已停止离线评测。")
    folder = available(parent, DATASET.name)
    cache = folder / "query_cache"
    cache.mkdir(parents=True)
    write_json(cache / "inputs.json", spec)
    return folder


def query_vectors(session, keys, alias, dim, questions, cache):
    """缓存一组问句向量及其首次获取的实际用量，不把缓存命中记为新请求。"""
    model = MODELS[alias]
    texts = [PREFIXES[alias] + q[1] for q in questions]
    name = f"{alias}-{dim}"
    path = cache / f"{name}.npz"
    if path.exists():
        with np.load(path, allow_pickle=False) as f:
            matrix, stats = f["vectors"], json.loads(f["stats"].item())
        check(matrix.shape == (len(texts), dim) and matrix.dtype == np.float32
              and np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-5)
              and stats["query_hash"] == hashlib.sha256(matrix.tobytes()).hexdigest(),
              f"问句向量缓存异常，请检查 {path}。")
        return matrix, stats, True

    check(model.provider in keys, f"缺少 {name} 的缓存，需用 --run 获取。")
    start = perf_counter()
    for attempt in range(4):
        result = request_once(session, keys[model.provider], model, dim, texts)
        if result.status == "ok":
            break
        if result.status != "retry" or attempt == 3:
            raise RuntimeError(f"{name} 问句编码失败，{result.detail}。已保存的缓存可续用。")
        time.sleep(max(2 ** attempt, result.retry_after))
    elapsed = perf_counter() - start
    matrix = result.vectors
    tokens = result.prompt_tokens or result.total_tokens
    stats = {
        "query_hash": hashlib.sha256(matrix.tobytes()).hexdigest(),
        "query_api_seconds": elapsed, "api_attempts": attempt + 1, "query_tokens": tokens,
        "reference_cost_cny": None if tokens is None else round(tokens * model.yuan_per_million / 1e6, 8),
    }
    temp = path.with_suffix(".tmp.npz")
    np.savez(temp, vectors=matrix, stats=json.dumps(stats))
    temp.replace(path)
    return matrix, stats, False


def retrieve(path, queries, ids):
    """一次矩阵乘法完成 31 个问题的全库打分，每题只做一次 Top 50。"""
    vectors = np.load(path, mmap_mode="r", allow_pickle=False)
    start = perf_counter()
    scores = queries @ vectors.T
    check(np.isfinite(scores).all(), "相似度中存在无效值。")
    found = [top_k_ids(row, ids, max(TOP_KS)) for row in scores]
    seconds = perf_counter() - start
    # ids 严格递增，二分查回每个 chunk_id 所在行，便于复查相同分数的名次。
    values = np.take_along_axis(scores, np.searchsorted(ids, found), axis=1)
    return found, values, seconds


def score(identity, questions, found):
    """同一道题的正例按 ID 去重，跨题分别计分，另存全局去重指标。"""
    details, summaries = [], []
    all_gold = set().union(*(gold for _, _, gold in questions))
    n = len(questions)
    pairs = sum(len(q[2]) for q in questions)
    for k in TOP_KS:
        unique = set()
        count = 0
        recalls = []
        for (qid, text, gold), ranking in zip(questions, found, strict=True):
            ranked = ranking[:k]
            hits = [cid for cid in ranked if cid in gold]
            unique.update(hits)
            count += len(hits)
            recalls.append(len(hits) / len(gold))
            details.append({
                **identity, "top_k": k, "qid": qid, "question": text, "hit_count": len(hits),
                "relevant_count": len(gold), "recall": recalls[-1], "gold_ids": sorted(gold),
                "hit_ids": hits, "missed_ids": sorted(gold.difference(hits)), "ranked_chunk_ids": ranked,
            })
        summaries.append({
            **identity, "top_k": k, "mean_recall": sum(recalls) / n, "hit_count": count,
            "avg_hits": count / n, "hit_ratio": count / pairs, "question_count": n,
            "relevant_pairs": pairs, "unique_hits": len(unique), "unique_relevant": len(all_gold),
            "unique_hit_ratio": len(unique) / len(all_gold),
        })
    return summaries, details


def evaluate(snapshot, questions, ids, meta, cache, out, allow_api):
    missing = {MODELS[a].provider for a, d in TASKS if not (cache / f"{a}-{d}.npz").is_file()}
    check(not missing or allow_api, "问句缓存不完整，离线模式已停止。")
    keys = load_keys(BASE / ".env", missing) if missing else {}
    summary, details, timings, rankings = [], [], [], []
    started = perf_counter()
    with requests.Session() as session:
        for i, (alias, dim) in enumerate(TASKS, 1):
            model = MODELS[alias]
            identity = {"provider": model.provider, "model": model.model_id, "alias": alias, "dimensions": dim}
            queries, usage, cached = query_vectors(session, keys, alias, dim, questions, cache)
            found, values, seconds = retrieve(index_dir(snapshot, alias, dim) / "vectors.npy", queries, ids)
            timings.append({
                **identity, "question_count": len(questions), "max_k": max(TOP_KS), "cached": cached,
                **usage, "search_seconds": seconds,
                "api_plus_search_seconds": (0 if cached else usage["query_api_seconds"]) + seconds,
            })
            for q, hits, scores in zip(questions, found, values, strict=True):
                rankings.append({**identity, "qid": q[0], "chunk_ids": hits, "scores": scores.tolist()})
            rows, records = score(identity, questions, found)
            summary.extend(rows)
            details.extend(records)
            print(f"[{i}/{len(TASKS)}] {alias} {dim} 维，{'缓存' if cached else '接口'}，"
                  f"平均 Recall@50 {rows[-1]['mean_recall']:.2%}，命中 {rows[-1]['hit_count']} 对。", flush=True)

    meta.update(
        evaluation_seconds=perf_counter() - started, cache=cache.relative_to(BASE).as_posix(),
        successful_api_batches=sum(not t["cached"] for t in timings),
        new_tokens=sum(t["query_tokens"] or 0 for t in timings if not t["cached"]),
        new_reference_cost_cny=round(sum(t["reference_cost_cny"] or 0 for t in timings if not t["cached"]), 8),
        missing_usage=sum(t["query_tokens"] is None for t in timings if not t["cached"]),
    )
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in [("summary", summary), ("per_question", details), ("timing", timings)]:
        write_csv(out / f"{name}.csv", list(rows[0]), rows)
    with (out / "rankings.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
        for r in rankings:
            stream.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_json(out / "experiment.json", meta)
    print(f"数据已保存到 {out}", flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--run", action="store_true", help="允许请求当前缺少的问句向量")
    group.add_argument("--offline", action="store_true", help="只用已缓存问句向量重算")
    parser.add_argument("--snapshot", type=Path, help="相对于 embeddingExperiment 的快照目录，默认用 baseline 最新全库")
    args = parser.parse_args()
    snapshot = resolve_snapshot(args.snapshot)
    questions, ids, meta = preflight(snapshot)
    if not (args.run or args.offline):
        print(f"{len(TASKS)} 组校验通过。用 --run 开始评测，已有完整缓存可用 --offline。")
        return
    from embeddingExperiment.evaluation.plots import plot_results

    with lock_snapshot(snapshot / "evaluation"):
        root = evaluation_folder(snapshot, meta, args.run)
        out = dated_folder(root)
        summary = evaluate(snapshot, questions, ids, meta, root / "query_cache", out, args.run)
        plot_results(summary, out)
        print(f"评测和绘图完成。{out}")


if __name__ == "__main__":
    main()
