"""在 PyCharm 中用 SWPU_RAG 解释器直接运行本文件，无需设置工作目录。

复用四套已生成的正文向量。每次运行在 eval/results/ 下新建一个目录，
先保存三张折线图，再保存 summary.csv 和 per_question.csv。不会更新原始数据。
mean_recall 逐题等权，hit_ratio 按问题与正文块的对应关系计数，unique_hit_ratio
在所有问题间对正文块去重。CSV 的比例以 0～1 存储，图中显示为百分比。
"""

import csv
import gc
import json
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from swpurag.corpus_embeddings import DocumentEncoder, EmbeddingSpec
from swpurag.embeddings import digest_file


DATASET = HERE / "retrieval" / "v1"
CACHE = Path.home() / ".cache" / "huggingface" / "hub"
TOP_KS = (15, 20, 25, 30, 35, 50)
CPU_THREADS = 4

# 每个模型对应已有的向量目录和本地模型说明中的问句前缀。正文向量不加前缀。
MODELS = {
    "Qwen/Qwen3-Embedding-0.6B": (
        "Qwen-Qwen3-Embedding-test",
        "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:",
    ),
    "codefuse-ai/F2LLM-v2-330M": (
        "codefuse-ai-F2LLM-v2-330M-test",
        "Instruct: Given a question, retrieve passages that can help answer the question.\nQuery: ",
    ),
    "sentence-transformers/all-MiniLM-L6-v2": ("sentence-transformers-all-MiniLM-L6-v2-test", ""),
    "shibing624/text2vec-base-chinese": ("shibing624-text2vec-base-chinese-test", ""),
}


def read_questions():
    manifest = json.loads((DATASET / "manifest.json").read_text(encoding="utf-8-sig"))
    questions = []
    with (DATASET / "questions.jsonl").open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            q = json.loads(line)
            # 题内按 ID 去重，跨题分别计分。v1 的 pending 题目也参与初评。
            gold = {int(c["chunk_id"]) for c in q["relevant_chunks"]}
            if not gold or not q["question"].strip():
                raise ValueError(f"{q['qid']} 缺少问题或正例，无法计算召回率。")
            questions.append((q["qid"], q["question"], gold))

    counts = manifest["counts"]
    if len(questions) != counts["questions"] or len({q[0] for q in questions}) != len(questions):
        raise ValueError("题数与 manifest.json 不符或 qid 重复。")
    pairs = sum(len(gold) for _, _, gold in questions)
    unique_ids = set().union(*(gold for _, _, gold in questions))
    if pairs != counts["question_chunk_pairs"] or len(unique_ids) != counts["distinct_chunks"]:
        raise ValueError("标注数量与 manifest.json 不符，请检查评测集版本。")
    print(f"{len(questions)} 道题，{pairs} 组相关标注，{len(unique_ids)} 个不同的 chunk_id。")
    return manifest["corpus"], questions


def load_index(model_id, folder, corpus):
    # 同一目录可有多个批次，只取与评测集签名一致的最新完整批次，跳过 sample-*。
    base = ROOT / folder / "embedding-results"
    for meta_file in sorted(base.glob("corpus-*/metadata.json"), reverse=True):
        path = meta_file.parent
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        if (meta["model"] == model_id and meta["corpus_sha256"] == corpus["corpus_sha256"]
                and meta["rows"] == corpus["current_chunks"]
                and (path / "rows.jsonl").is_file() and (path / "vectors.npy").is_file()):
            break
    else:
        raise FileNotFoundError(f"{base} 下未找到与当前评测集匹配的完整向量。")

    vectors = np.load(path / "vectors.npy", mmap_mode="r", allow_pickle=False)
    if (vectors.shape != (meta["rows"], meta["dimensions"]) or vectors.dtype != np.float32
            or meta["normalization"] != "l2" or meta["input"] != "chunks.text"
            or len(vectors) < max(TOP_KS)):
        raise ValueError(f"向量形状、类型或编码配置不符，请检查 {path}")

    # 第 i 行向量的正文 ID 必须由同批 rows.jsonl 给出，不能把 i 直接当成 ID。
    ids = []
    with (path / "rows.jsonl").open(encoding="utf-8") as stream:
        for i, line in enumerate(stream):
            row = json.loads(line)
            if row["row"] != i:
                raise ValueError(f"{path} 的行映射顺序异常，预期 row={i}。")
            ids.append(int(row["chunk_id"]))
    if len(ids) != len(vectors) or len(set(ids)) != len(ids):
        raise ValueError(f"{path} 的正文块 ID 重复或映射条数不符。")
    return path.name, meta, vectors, np.asarray(ids, dtype=np.int64)


def load_encoder(meta):
    # 沿用建库时的本地快照、池化、截断长度和填充方向。逐题检索，不批量编码。
    spec = EmbeddingSpec(
        model_id=meta["model"], revision=meta["revision"], dimensions=meta["dimensions"],
        pooling=meta["pooling"], padding_side=meta["padding_side"],
        max_tokens=meta["max_tokens"], batch_size=1,
    )
    snapshot = CACHE / ("models--" + spec.model_id.replace("/", "--")) / "snapshots" / spec.revision
    weights = snapshot / "model.safetensors"
    if not weights.is_file() or digest_file(weights) != meta["weights_sha256"]:
        raise ValueError(f"找不到与建库时一致的本地模型权重，请检查 {weights}")
    return DocumentEncoder(spec, snapshot, spec.max_tokens, "cpu", CPU_THREADS)


def top_k_ids(scores, chunk_ids, k):
    """先找第 K 大的分数，同分时取 ID 小的段落，避免相同正文随机进出前 K。"""
    cutoff = np.partition(scores, -k)[-k]
    above = np.flatnonzero(scores > cutoff)
    tied = np.flatnonzero(scores == cutoff)
    tied = tied[np.argsort(chunk_ids[tied])[:k - len(above)]]
    rows = np.concatenate((above, tied))
    order = np.lexsort((chunk_ids[rows], -scores[rows]))
    return chunk_ids[rows[order]].tolist()


def retrieve(encoder, prefix, question, vectors, chunk_ids, k):
    start = perf_counter()
    query, _ = encoder.encode([prefix + question])
    encoded = perf_counter()
    # 两端已做 L2 归一化，点积即余弦相似度。计时包括取回前 K 个正文块 ID。
    scores = vectors @ query[0]
    if not np.isfinite(scores).all():
        raise ValueError("相似度出现 NaN 或无穷值，请检查模型和向量文件。")
    found = top_k_ids(scores, chunk_ids, k)
    end = perf_counter()
    return found, (encoded - start) * 1000, (end - encoded) * 1000


def evaluate_model(model_id, corpus, questions):
    folder, prefix = MODELS[model_id]
    batch, meta, vectors, chunk_ids = load_index(model_id, folder, corpus)
    all_gold = set().union(*(gold for _, _, gold in questions))
    missing = all_gold.difference(chunk_ids)
    if missing:
        raise ValueError(f"{model_id} 的行映射缺少标注 ID {sorted(missing)}。")
    encoder = load_encoder(meta)
    # 预热模型并读入内存映射的矩阵，模型加载、预热及后续计分不计入查询耗时。
    for _, text, _ in questions[:2]:
        retrieve(encoder, prefix, text, vectors, chunk_ids, max(TOP_KS))

    summaries, details = [], []
    for k in TOP_KS:
        # 逐档重新检索。不能把一次取前 50 条的耗时重复填到各档 K 下。
        records = []
        unique_hits = set()
        for qid, text, gold in questions:
            found, encode_ms, search_ms = retrieve(encoder, prefix, text, vectors, chunk_ids, k)
            hits = [cid for cid in found if cid in gold]
            unique_hits.update(hits)
            records.append({
                "model": model_id, "top_k": k, "qid": qid, "question": text,
                "hit_count": len(hits), "relevant_count": len(gold), "recall": len(hits) / len(gold),
                "encode_ms": encode_ms, "search_ms": search_ms, "total_ms": encode_ms + search_ms,
                "gold_ids": sorted(gold), "hit_ids": hits, "missed_ids": sorted(gold.difference(hits)),
                "ranked_chunk_ids": found,
            })

        # 平均召回率给每题同样的权重。命中占比给每组（问题，相关块）同样的权重。
        n = len(records)
        hit_count = sum(r["hit_count"] for r in records)
        pairs = sum(r["relevant_count"] for r in records)
        mean_recall = sum(r["recall"] for r in records) / n
        total_ms = sum(r["total_ms"] for r in records)
        summaries.append({
            "model": model_id, "top_k": k, "mean_recall": mean_recall,
            "hit_count": hit_count, "avg_hits": hit_count / n, "hit_ratio": hit_count / pairs,
            "total_seconds": total_ms / 1000, "mean_ms": total_ms / n,
            "mean_encode_ms": sum(r["encode_ms"] for r in records) / n,
            "mean_search_ms": sum(r["search_ms"] for r in records) / n,
            "question_count": n, "relevant_pairs": pairs, "unique_hits": len(unique_hits),
            "unique_relevant": len(all_gold), "unique_hit_ratio": len(unique_hits) / len(all_gold),
            "index_batch": batch, "revision": meta["revision"], "corpus_sha256": meta["corpus_sha256"],
        })
        details.extend(records)
        print(f"  K={k:2d}  平均召回率 {mean_recall:.2%}  命中 {hit_count}/{pairs}  "
              f"共 {total_ms / 1000:.3f} 秒  平均 {total_ms / n:.2f} 毫秒/题", flush=True)
    return summaries, details


def benchmark():
    corpus, questions = read_questions()
    summaries, details = [], []
    for index, model_id in enumerate(MODELS, 1):
        print(f"\n[{index}/{len(MODELS)}] {model_id}，正在校验向量并加载模型…", flush=True)
        summary, records = evaluate_model(model_id, corpus, questions)
        summaries.extend(summary)
        details.extend(records)
        gc.collect()  # 上一个模型退出函数后再回收，避免四个模型同时驻留。
    return summaries, details


def save_results(summaries, details, output):
    from eval.retrieval_plots import plot_results

    output.mkdir(parents=True, exist_ok=False)
    plot_results(summaries, output)
    for name, rows in (("summary1.csv", summaries), ("per_question1.csv", details)):
        # Excel 可直接打开中文 CSV。hit_ids 和 ranked_chunk_ids 按检索顺序保存。
        with (output / name).open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            for row in rows:
                writer.writerow({k: json.dumps(v) if isinstance(v, list) else v for k, v in row.items()})
    print(f"\n三张图和两份 CSV 已保存至 {output}")


if __name__ == "__main__":
    # 提前检查绘图库，避免全部模型跑完才发现缺少依赖。
    try:
        from eval.retrieval_plots import chinese_font
    except ImportError as exc:
        raise SystemExit(f"请在当前解释器中安装 {ROOT / 'requirements-pdf.txt'} 中的依赖。{exc}")
    chinese_font()
    destination = HERE / "results" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    save_results(*benchmark(), destination)
