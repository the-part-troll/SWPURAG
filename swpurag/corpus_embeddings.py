"""为当前正文块构建离线向量文件，供各模型的独立入口共用。"""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .embeddings import corpus_signature, digest_file


@dataclass(frozen=True)
class EmbeddingSpec:
    model_id: str
    revision: str
    dimensions: int
    pooling: str
    padding_side: str
    max_tokens: int
    batch_size: int


def read_current_chunks(db_path, limit=None):
    # Store 的普通构造会检查或迁移库。这里以只读连接一次取完快照，随后释放锁。
    uri = db_path.resolve(strict=True).as_uri() + "?mode=ro"
    query = """
        SELECT c.id AS chunk_id, c.version_id, c.ordinal, c.text, c.locator,
               d.url, v.title, v.unit, v.raw_sha256, v.raw_path, v.content_sha256
        FROM documents AS d
        JOIN versions AS v ON v.id = d.current_version_id
        JOIN chunks AS c ON c.version_id = v.id
        ORDER BY c.id
        LIMIT ?
    """
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        return db.execute(query, (-1 if limit is None else limit,)).fetchall()


class DocumentEncoder:
    def __init__(self, spec, snapshot, max_tokens, device, threads):
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.torch = torch
        self.pooling = spec.pooling
        self.max_tokens = max_tokens
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        if device == "cuda" and not torch.cuda.is_available():
            raise ValueError("当前 PyTorch 无法使用 CUDA，请改用 --device cpu。")
        if device == "cpu":
            torch.set_num_threads(threads)
        self.device = torch.device(device)
        self.tokenizer = AutoTokenizer.from_pretrained(
            snapshot, padding_side=spec.padding_side, local_files_only=True, trust_remote_code=False,
        )
        self.model = AutoModel.from_pretrained(
            snapshot, dtype=torch.float32, use_safetensors=True,
            local_files_only=True, trust_remote_code=False,
        ).to(self.device).eval()
        if max_tokens > self.model.config.max_position_embeddings:
            raise ValueError(f"--max-tokens 超过模型上限 {self.model.config.max_position_embeddings}。")
        if self.pooling == "last":
            self.model.config.use_cache = False

    def encode(self, texts):
        # 先读未截断长度用于统计，再按模型的分词规则截断和填充，保留其特殊 token。
        untruncated = self.tokenizer(texts, truncation=False, verbose=False)["input_ids"]
        lengths = [len(ids) for ids in untruncated]
        tokens = self.tokenizer(
            texts, padding=True, truncation=True, max_length=self.max_tokens, return_tensors="pt",
        ).to(self.device)
        torch = self.torch
        with torch.inference_mode():
            hidden = self.model(**tokens).last_hidden_state
            mask = tokens["attention_mask"]
            if self.pooling == "mean":
                valid = mask.unsqueeze(-1)
                pooled = (hidden * valid).sum(dim=1) / valid.sum(dim=1).clamp_min(1)
            else:
                # 按位置取最后一个有效 token，左填充和右填充均适用。
                positions = torch.arange(mask.shape[1], device=self.device)
                last = (mask * positions).amax(dim=1)
                pooled = hidden[torch.arange(len(texts), device=self.device), last]
            return torch.nn.functional.normalize(pooled.float(), dim=1).cpu().numpy(), lengths


def write_embeddings(output, spec, encoder, rows, metadata, batch_size):
    import numpy as np

    output.mkdir(parents=True, exist_ok=True)
    started = perf_counter()
    truncated = 0
    shape = (len(rows), spec.dimensions)
    # 三个文件先写入临时子目录。生成中断时不会留下一个看似完整的结果批次。
    with TemporaryDirectory(prefix=".building-", dir=output) as temporary:
        temp_dir = Path(temporary)
        staging = temp_dir / "result"
        staging.mkdir()
        vectors = np.lib.format.open_memmap(staging / "vectors.npy", mode="w+", dtype=np.float32, shape=shape)
        try:
            with (staging / "rows.jsonl").open("w", encoding="utf-8", newline="\n") as mapping:
                for start in range(0, len(rows), batch_size):
                    batch = rows[start:start + batch_size]
                    values, lengths = encoder.encode([row["text"] for row in batch])
                    if values.shape != (len(batch), spec.dimensions) or not np.isfinite(values).all():
                        raise ValueError(f"向量形状或数值无效，首个块 ID 为 {batch[0]['chunk_id']}。")
                    end = start + len(batch)
                    vectors[start:end] = values
                    for index, (row, length) in enumerate(zip(batch, lengths, strict=True), start):
                        record = dict(row)
                        del record["text"]
                        record["locator"] = json.loads(record["locator"])
                        record.update(row=index, original_tokens=length)
                        mapping.write(json.dumps(record, ensure_ascii=False) + "\n")
                        truncated += length > encoder.max_tokens
                    if start == 0 or end == len(rows) or end // 500 != start // 500:
                        print(f"已编码 {end:,}/{len(rows):,} 块，用时 {perf_counter() - started:.1f} 秒", flush=True)
            vectors.flush()
        finally:
            # 释放 Windows 的文件映射句柄后，才可移动目录或清理临时文件。
            del vectors

        metadata.update(
            rows=len(rows), dimensions=spec.dimensions, dtype="float32", normalization="l2",
            input="chunks.text", document_prompt="", pooling=spec.pooling,
            padding_side=spec.padding_side, max_tokens=encoder.max_tokens, truncated_rows=truncated,
            batch_size=batch_size, device=str(encoder.device), torch_version=encoder.torch.__version__,
            encoding_seconds=round(perf_counter() - started, 3),
        )
        (staging / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        label = "corpus" if metadata["limit"] is None else "sample"
        destination = output / f"{label}-{stamp}-{temp_dir.name.removeprefix('.building-')}"
        return staging.rename(destination)


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("请输入正整数。")
    return number


def main(spec, script_path):
    model_dir = Path(script_path).resolve().parent
    parser = argparse.ArgumentParser(
        description=f"使用本地 {spec.model_id} 对当前正文块分批编码。",
        epilog="默认编码全库。可用 --limit 100 试跑，结果写入当前脚本目录下的 embedding-results。",
    )
    parser.add_argument("--db", type=Path, default=model_dir.parent / "data" / "corpus.sqlite3", help="SQLite 资料库")
    parser.add_argument("--cache-dir", type=Path, default=Path.home() / ".cache" / "huggingface" / "hub", help="Hugging Face hub 缓存目录")
    parser.add_argument("--limit", type=positive_int, help="只编码按块 ID 排序的前 N 块，单独保存为样本")
    parser.add_argument("--max-tokens", type=positive_int, default=spec.max_tokens, help=f"截断长度，默认 {spec.max_tokens}")
    parser.add_argument("--batch-size", type=positive_int, default=spec.batch_size, help=f"每批块数，默认 {spec.batch_size}")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto", help="默认自动选择设备")
    parser.add_argument("--threads", type=positive_int, default=4, help="CPU 线程数，默认 4")
    args = parser.parse_args()
    if args.max_tokens < 4:
        parser.error("--max-tokens 至少为 4，以留出特殊 token 的位置。")

    snapshot = args.cache_dir / ("models--" + spec.model_id.replace("/", "--")) / "snapshots" / spec.revision
    weights = snapshot / "model.safetensors"
    try:
        if not weights.is_file():
            raise FileNotFoundError(f"找不到固定模型快照的权重文件 {weights}")
        rows = read_current_chunks(args.db, args.limit)
        if not rows:
            raise ValueError("所选资料库没有可编码的当前正文块。")
        print(f"{spec.model_id}，{len(rows):,} 块，正在核对语料并加载本地模型。", flush=True)
        metadata = {
            "model": spec.model_id, "revision": spec.revision, "limit": args.limit,
            "database": str(args.db.resolve()), "corpus_sha256": corpus_signature(rows),
            "weights_sha256": digest_file(weights),
        }
        encoder = DocumentEncoder(spec, snapshot, args.max_tokens, args.device, args.threads)
        print(f"开始编码，设备 {encoder.device}，每批 {args.batch_size} 块。", flush=True)
        destination = write_embeddings(model_dir / "embedding-results", spec, encoder, rows, metadata, args.batch_size)
    except (ImportError, OSError, RuntimeError, ValueError, sqlite3.Error) as error:
        print(f"向量化失败。{error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("编码已中止。", file=sys.stderr)
        return 130
    print(f"已保存至 {destination}")
    return 0
