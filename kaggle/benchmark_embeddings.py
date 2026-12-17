"""SWPURAG 全库向量化计时。可直接粘贴到一个 Kaggle Python 单元格运行。"""
"""无需关心该文档"""
# %% 常用设置
from pathlib import Path

DB_PATH = Path("/kaggle/input/datasets/theparttroll/first-chunks/corpus.sqlite3")
OUTPUT_ROOT = Path("/kaggle/working/swpurag")
MODELS = ("qwen", "f2llm", "minilm", "text2vec")  # 只跑一个模型时可填 ("qwen",)
GPU_IDS = (0, 1)           # T4 × 2。单卡对照实验可改成 (0,)
LIMIT = None               # 全量。试跑可改为 2000，按 chunk_id 取前 2000 条
SAVE_VECTORS = True        # 改为 False 只保存计时和元数据，仍会执行全部推理和向量回传
PRECISION = "float16"      # GPU 推理精度，也可选 "float32"。最终向量统一为 float32


# %% 固定本地实验所用的模型版本与编码规则
import csv
import gc
import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from time import perf_counter

import numpy as np
import torch
import transformers
from huggingface_hub import snapshot_download
from transformers import AutoModel, AutoTokenizer


@dataclass(frozen=True)
class Spec:
    model: str
    revision: str
    folder: str
    dimensions: int
    pooling: str
    padding_side: str
    max_tokens: int
    max_batch: int
    token_budget: int


# 末两项分别限制每张卡的每批块数、补齐后的 token 总数。短文本会自动使用大批次。
SPECS = {
    "qwen": Spec(
        "Qwen/Qwen3-Embedding-0.6B", "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3",
        "Qwen-Qwen3-Embedding-test", 1024, "last", "left", 512, 256, 16384,
    ),
    "f2llm": Spec(
        "codefuse-ai/F2LLM-v2-330M", "de3ccdfa5c7cd698e70f3161b8c211323ed41c15",
        "codefuse-ai-F2LLM-v2-330M-test", 896, "last", "right", 512, 384, 24576,
    ),
    "minilm": Spec(
        "sentence-transformers/all-MiniLM-L6-v2", "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        "sentence-transformers-all-MiniLM-L6-v2-test", 384, "mean", "right", 256, 1024, 65536,
    ),
    "text2vec": Spec(
        "shibing624/text2vec-base-chinese", "183bb99aa7af74355fb58d16edf8c13ae7c5433e",
        "shibing624-text2vec-base-chinese-test", 768, "mean", "right", 128, 512, 32768,
    ),
}


def check_devices():
    if not MODELS or set(MODELS) - SPECS.keys() or len(set(MODELS)) != len(MODELS):
        raise ValueError(f"MODELS 请从 {tuple(SPECS)} 中选择，不能重复。")
    if LIMIT is not None and (not isinstance(LIMIT, int) or LIMIT < 1):
        raise ValueError("LIMIT 只能设为 None 或正整数。")
    if PRECISION not in ("float16", "float32"):
        raise ValueError("PRECISION 只能设为 float16 或 float32。")
    count = torch.cuda.device_count()
    if not GPU_IDS or len(set(GPU_IDS)) != len(GPU_IDS) or not set(GPU_IDS) <= set(range(count)):
        raise RuntimeError(f"检测到 {count} 张 CUDA 卡，要求 {GPU_IDS}。请在 Kaggle 选择 GPU T4 × 2。")
    if {"qwen", "f2llm"}.intersection(MODELS):
        from transformers.models.auto.configuration_auto import CONFIG_MAPPING
        if "qwen3" not in CONFIG_MAPPING:
            raise RuntimeError('当前环境缺少 Qwen3 支持。请单独运行 %pip install -U "transformers>=4.52,<6" 后重启会话。')
    print(f"PyTorch {torch.__version__} | Transformers {transformers.__version__} | {PRECISION}")
    devices = [torch.device("cuda", gpu) for gpu in GPU_IDS]
    for device in devices:
        info = torch.cuda.get_device_properties(device)
        print(f"{device}  {info.name}  {info.total_memory / 2**30:.1f} GiB")
    return devices


def locate_database():
    if DB_PATH.is_file():
        return DB_PATH
    # 兼容同一数据集的不同挂载层级。存在多个候选时避免选错数据库。
    matches = sorted(Path("/kaggle/input").rglob("corpus.sqlite3"))
    if len(matches) == 1:
        print(f"使用自动找到的数据库 {matches[0]}")
        return matches[0]
    raise FileNotFoundError(f"请挂载 first-chunks 并核对 DB_PATH。可选路径为 {matches}")


def read_corpus(path):
    # Kaggle 输入是静态、只读的 SQLite 快照。只选每个文档的当前版本，排除历史块。
    uri = path.resolve(strict=True).as_uri() + "?mode=ro&immutable=1"
    sql = """
        SELECT c.id AS chunk_id, c.version_id, c.ordinal, c.text, c.locator,
               d.url, v.title, v.unit, v.raw_sha256, v.raw_path, v.content_sha256
        FROM documents AS d
        JOIN versions AS v ON v.id = d.current_version_id
        JOIN chunks AS c ON c.version_id = v.id
        ORDER BY c.id LIMIT ?
    """
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(sql, (-1 if LIMIT is None else LIMIT,)).fetchall()
    if not rows:
        raise ValueError("数据库没有当前版本的语料块。")
    digest = hashlib.sha256()
    for row in rows:
        values = [row[k] for k in ("chunk_id", "raw_sha256", "ordinal", "text")]
        digest.update(json.dumps(values, ensure_ascii=False).encode("utf-8") + b"\n")
    return rows, digest.hexdigest()


def download_model(spec):
    # 只取推理需要的文件。固定版本，复用 Hugging Face 缓存，禁止执行远程模型代码。
    folder = Path(snapshot_download(
        repo_id=spec.model, revision=spec.revision,
        allow_patterns=["config.json", "model.safetensors", "tokenizer*.json",
                        "special_tokens_map.json", "added_tokens.json", "vocab.*", "merges.txt"],
    ))
    with (folder / "model.safetensors").open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return folder, digest


def tokenize(tokenizer, rows, max_tokens):
    # 只嵌入 chunks.text，不加指令。先保留原始 token 数，超长时交给分词器保留特殊符号。
    ids, lengths = [], []
    options = dict(padding=False, return_token_type_ids=False, return_attention_mask=False, verbose=False)
    for start in range(0, len(rows), 1024):
        texts = [row["text"] for row in rows[start:start + 1024]]
        batch = tokenizer(texts, truncation=False, **options)["input_ids"]
        lengths.extend(map(len, batch))
        long_rows = [i for i, seq in enumerate(batch) if len(seq) > max_tokens]
        if long_rows:
            clipped = tokenizer([texts[i] for i in long_rows], truncation=True,
                                max_length=max_tokens, **options)["input_ids"]
            for i, seq in zip(long_rows, clipped, strict=True):
                batch[i] = seq
        ids.extend(np.asarray(seq, dtype=np.int32) for seq in batch)
    if any(len(seq) == 0 for seq in ids):
        empty = next(i for i, seq in enumerate(ids) if not len(seq))
        raise ValueError(f"分词后没有有效 token，chunk_id 为 {rows[empty]['chunk_id']}。")
    return ids, lengths


# %% 双卡推理
def load_encoder(folder, spec, device, precision):
    # Transformers 4.x 与 5.x 的参数名不同。每张卡各持有一份独立的推理模型。
    dtype_key = "dtype" if int(transformers.__version__.split(".")[0]) >= 5 else "torch_dtype"
    model = AutoModel.from_pretrained(
        folder, local_files_only=True, trust_remote_code=False, use_safetensors=True,
        **{dtype_key: getattr(torch, precision)},
    )
    if spec.pooling == "last":
        model.config.use_cache = False
    return model.to(device).eval()


def padded_width(size):
    return ((size + 7) // 8) * 8


@torch.inference_mode()
def encode_batch(model, device, spec, pad_id, ids, indices):
    width = padded_width(max(len(ids[i]) for i in indices))
    tokens = np.full((len(indices), width), pad_id, dtype=np.int64)
    mask = np.zeros_like(tokens)
    for j, i in enumerate(indices):
        length = len(ids[i])
        start = width - length if spec.padding_side == "left" else 0
        tokens[j, start:start + length] = ids[i]
        mask[j, start:start + length] = 1

    attention = torch.from_numpy(mask).to(device)
    hidden = model(input_ids=torch.from_numpy(tokens).to(device), attention_mask=attention).last_hidden_state
    if spec.pooling == "mean":
        hidden.mul_(attention.unsqueeze(-1))
        pooled = hidden.sum(dim=1, dtype=torch.float32) / attention.sum(dim=1, keepdim=True)
    else:
        # 左填充、右填充均按最后一个有效 token 的位置取向量。
        last = (attention * torch.arange(width, device=device)).amax(dim=1)
        pooled = hidden[torch.arange(len(indices), device=device), last]
    values = torch.nn.functional.normalize(pooled.float(), dim=1).cpu().numpy()
    if values.shape != (len(indices), spec.dimensions):
        raise ValueError(f"输出形状异常 {values.shape}")
    if not np.allclose(np.linalg.norm(values, axis=1), 1.0, atol=1e-4):
        raise FloatingPointError(f"{device} 输出含非有限值、零向量或异常范数。")
    return values


def run_shard(device, model, spec, pad_id, ids, indices, vectors, written):
    # 各线程只写自己的行。先算长文本，随长度下降逐渐增加每批块数。
    budget = spec.token_budget
    done = retries = largest_batch = 0
    started = last_log = perf_counter()
    with torch.cuda.device(device):
        while done < len(indices):
            width = padded_width(len(ids[indices[done]]))
            count = min(spec.max_batch, max(1, budget // width), len(indices) - done)
            batch = indices[done:done + count]
            try:
                values = encode_batch(model, device, spec, pad_id, ids, batch)
            except torch.cuda.OutOfMemoryError:
                if count == 1:
                    raise
                # 当前批次没有写入，缩小本卡的预算，从相同起点重试。
                retries += 1
                budget = (count // 2) * width
                print(f"{device} 显存不足，单批上限降至 {budget:,} tokens，重试当前批次。", flush=True)
                continue
            vectors[batch] = values
            written[batch] = True
            largest_batch = max(largest_batch, count)
            done += count
            if perf_counter() - last_log >= 20:
                last_log = perf_counter()
                print(f"{device} 已完成 {done:,}/{len(indices):,} 块，用时 {last_log - started:.1f} 秒", flush=True)
        torch.cuda.synchronize(device)
        return {
            "gpu": torch.cuda.get_device_name(device), "rows": done, "max_batch": largest_batch,
            "oom_retries": retries, "peak_allocated_mib": round(torch.cuda.max_memory_allocated(device) / 2**20, 1),
        }


def infer(models, spec, pad_id, ids):
    # 将长度相近的块交替分到两张卡。原始行号保留，最终 vectors[i] 仍对应 rows[i]。
    order = sorted(range(len(ids)), key=lambda i: len(ids[i]), reverse=True)
    vectors = np.empty((len(ids), spec.dimensions), dtype=np.float32)
    written = np.zeros(len(ids), dtype=bool)
    for device in models:
        torch.cuda.synchronize(device)
        torch.cuda.reset_peak_memory_stats(device)

    # 两卡同时运行，计时到最后一张卡完成并把向量传回主机。
    with ThreadPoolExecutor(max_workers=len(models)) as pool:
        tasks = {
            device: pool.submit(run_shard, device, model, spec, pad_id, ids,
                                order[rank::len(models)], vectors, written)
            for rank, (device, model) in enumerate(models.items())
        }
        stats = {str(device): task.result() for device, task in tasks.items()}
    if not written.all() or sum(card["rows"] for card in stats.values()) != len(ids):
        raise RuntimeError("分片结果不完整，终止写入。")
    return vectors, stats


# %% 保存结果和各阶段耗时
def save_vectors(directory, vectors, rows, lengths):
    np.save(directory / "vectors.npy", vectors, allow_pickle=False)
    with (directory / "rows.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
        for i, (row, length) in enumerate(zip(rows, lengths, strict=True)):
            record = dict(row)
            del record["text"]
            record["locator"] = json.loads(record["locator"])
            record.update(row=i, original_tokens=length)
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")


def encode_corpus(spec, folder, rows, devices, precision):
    load_start = perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(
        folder, padding_side=spec.padding_side, local_files_only=True, trust_remote_code=False,
    )
    models = {device: load_encoder(folder, spec, device, precision) for device in devices}
    for device in devices:
        torch.cuda.synchronize(device)

    warmup_start = perf_counter()
    warm_ids, _ = tokenize(tokenizer, rows[:8], spec.max_tokens)
    for device, model in models.items():
        encode_batch(model, device, spec, tokenizer.pad_token_id, warm_ids, list(range(len(warm_ids))))
        torch.cuda.synchronize(device)

    print(f"预热完成，开始对 {len(rows):,} 块分词。", flush=True)
    encoding_start = perf_counter()
    ids, lengths = tokenize(tokenizer, rows, spec.max_tokens)
    print(f"分词完成，开始 {len(models)} 卡推理。", flush=True)
    inference_start = perf_counter()
    vectors, stats = infer(models, spec, tokenizer.pad_token_id, ids)
    inference_end = perf_counter()
    timings = {
        "load_seconds": warmup_start - load_start,
        "warmup_seconds": encoding_start - warmup_start,
        "tokenize_seconds": inference_start - encoding_start,
        "inference_seconds": inference_end - inference_start,
    }
    return vectors, lengths, stats, timings


def release_memory():
    gc.collect()
    torch.cuda.empty_cache()


def benchmark(spec, rows, source, devices, run_dir):
    print(f"\n正在准备 {spec.model}，首次运行需下载权重。", flush=True)
    started = perf_counter()
    folder, weights_sha = download_model(spec)
    download_seconds = perf_counter() - started
    precision = PRECISION
    retry_seconds = 0.0
    # 个别模型在 FP16 下可能溢出。整轮重跑可避免把两种精度的向量混在一起。
    while True:
        attempt_start = perf_counter()
        try:
            vectors, lengths, stats, timings = encode_corpus(spec, folder, rows, devices, precision)
            break
        except FloatingPointError as error:
            if precision == "float32":
                raise
            print(f"{error} 将使用 float32 重新运行该模型。", flush=True)
            precision = "float32"
        release_memory()
        retry_seconds = perf_counter() - attempt_start

    label = "corpus" if LIMIT is None else "sample"
    if not SAVE_VECTORS:
        label = "timing-only"
    base = run_dir / spec.folder / "embedding-results"
    staging = base / ".building"
    staging.mkdir(parents=True)
    target = base / f"{label}-{run_dir.name}"
    save_start = perf_counter()
    if SAVE_VECTORS:
        save_vectors(staging, vectors, rows, lengths)
    save_seconds = perf_counter() - save_start if SAVE_VECTORS else 0.0

    # 与本地 encoding_seconds 的范围一致，默认含分词、向量生成和结果写盘，排除模型准备。
    encoding_seconds = timings["tokenize_seconds"] + timings["inference_seconds"] + save_seconds
    metrics = {
        "model": spec.model, "rows": len(rows), "dimensions": spec.dimensions,
        "inference_precision": precision, "saved_vectors": SAVE_VECTORS,
        "encoding_seconds": encoding_seconds, "encoding_chunks_per_s": len(rows) / encoding_seconds,
        "inference_chunks_per_s": len(rows) / timings["inference_seconds"],
        "download_and_hash_seconds": download_seconds, "retry_seconds": retry_seconds,
        **timings, "save_seconds": save_seconds, "model_total_seconds": perf_counter() - started,
        "truncated_rows": sum(n > spec.max_tokens for n in lengths), "max_tokens": spec.max_tokens,
        "batch_size": spec.max_batch, "token_budget_per_gpu": spec.token_budget,
    }
    metrics = {k: round(v, 4) if isinstance(v, float) else v for k, v in metrics.items()}
    metadata = {
        **source, **metrics, "revision": spec.revision, "weights_sha256": weights_sha,
        "dtype": "float32", "normalization": "l2", "input": "chunks.text", "document_prompt": "",
        "pooling": spec.pooling, "padding_side": spec.padding_side, "gpu_stats": stats,
        "device": ", ".join(stats), "torch_version": torch.__version__,
        "transformers_version": transformers.__version__, "cuda_version": torch.version.cuda,
    }
    (staging / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    staging.rename(target)
    print(f"推理 {timings['inference_seconds']:.2f} 秒，向量化 {encoding_seconds:.2f} 秒"
          f"（{encoding_seconds / 60:.2f} 分钟），每秒 {len(rows) / encoding_seconds:.1f} 块。")
    for device, card in stats.items():
        print(f"  {device} 完成 {card['rows']:,} 块，最大批次 {card['max_batch']}，"
              f"峰值显存 {card['peak_allocated_mib']:.0f} MiB，显存不足重试 {card['oom_retries']} 次。")
    for device, card in stats.items():
        metrics.update({f"{device.replace(':', '')}_{k}": v for k, v in card.items()})
    return metrics


def main():
    started = perf_counter()
    devices = check_devices()
    path = locate_database()
    read_start = perf_counter()
    rows, corpus_sha = read_corpus(path)
    read_seconds = perf_counter() - read_start
    source = {"database": str(path), "limit": LIMIT, "corpus_sha256": corpus_sha}
    print(f"已读取 {path}\n共 {len(rows):,} 块，读取和校验用时 {read_seconds:.2f} 秒。")
    print(f"语料 SHA-256  {corpus_sha}")
    run_dir = OUTPUT_ROOT / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    run_dir.mkdir(parents=True)
    print(f"本次输出目录 {run_dir}")
    results = []
    for key in MODELS:
        try:
            metrics = benchmark(SPECS[key], rows, source, devices, run_dir)
        finally:
            release_memory()
        results.append({**metrics, "read_once_seconds": round(read_seconds, 4), "corpus_sha256": corpus_sha})
        # 每个模型完成后更新汇总，长任务中断也能保留前面已完成的结果。
        temp = run_dir / "summary.tmp"
        with temp.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(results[0]))
            writer.writeheader()
            writer.writerows(results)
        temp.replace(run_dir / "summary.csv")
    print("\n模型                                    推理(秒)    向量化(秒)    块/秒    含准备(秒)")
    for m in results:
        print(f"{m['model']:<39} {m['inference_seconds']:>8.2f} {m['encoding_seconds']:>12.2f}"
              f" {m['encoding_chunks_per_s']:>9.1f} {m['model_total_seconds']:>11.2f}")
    print(f"本轮总用时 {perf_counter() - started:.2f} 秒，含读库、下载、加载、预热和保存。")
    print(f"计时汇总已写入 {run_dir / 'summary.csv'}")


# %% 开始运行
if __name__ == "__main__":
    main()
