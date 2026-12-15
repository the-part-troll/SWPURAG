"""F2LLM 全库向量相似度测试：返回与 QUERY 最相似的 TOPK 个正文块及余弦分数。"""

import json
import sqlite3
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer
from time import perf_counter as pf

# 改这两行即可
QUERY = "保研政策"
TOPK = 5

MODEL = Path.home() / ".cache/huggingface/hub/models--codefuse-ai--F2LLM-v2-330M/snapshots/de3ccdfa5c7cd698e70f3161b8c211323ed41c15"
INDEX = Path(__file__).resolve().parent / "embedding-results" / "corpus-20261211-002430-qgxnd18g"
DB = Path(__file__).resolve().parents[1] / "data" / "corpus.sqlite3"
PROMPT = "Instruct: Given a question, retrieve passages that can help answer the question.\nQuery: "


def main():
    A1=pf()
    metadata = json.loads((INDEX / "metadata.json").read_text(encoding="utf-8"))
    vectors = np.load(INDEX / "vectors.npy", mmap_mode="r")
    tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
    tokenizer.padding_side = "right"
    model = AutoModel.from_pretrained(
        MODEL, dtype=torch.float32, use_safetensors=True,
        local_files_only=True, trust_remote_code=False,
    ).eval()
    model.config.use_cache = False

    tokens = tokenizer(
        [PROMPT + QUERY], padding=True, truncation=True,
        max_length=int(metadata["max_tokens"]), return_tensors="pt",
    )
    with torch.inference_mode():
        hidden = model(**tokens).last_hidden_state
        mask = tokens["attention_mask"]
        positions = torch.arange(mask.shape[1])
        last = (mask * positions).amax(dim=1)
        query = hidden[torch.arange(1), last]
        query = torch.nn.functional.normalize(query.float(), dim=1).numpy()[0]

    scores = np.asarray(vectors @ query, dtype=np.float32)
    top = np.argsort(-scores)[:TOPK]
    wanted = {int(index) for index in top}
    A3=pf()
    rows = {}
    with (INDEX / "rows.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if int(row["row"]) in wanted:
                rows[int(row["row"])] = row
            if len(rows) == len(wanted):
                break

    db_path = Path(metadata.get("database") or DB)
    if not db_path.is_file():
        db_path = DB
    texts = {}
    if db_path.is_file():
        with sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True) as db:
            for index in top:
                chunk_id = int(rows[int(index)]["chunk_id"])
                hit = db.execute("SELECT text FROM chunks WHERE id = ?", (chunk_id,)).fetchone()
                if hit:
                    texts[chunk_id] = hit[0]

    print(f"查询：{QUERY}")
    print(f"模型：{metadata['model']}，语料块：{vectors.shape[0]:,}，维数：{vectors.shape[1]}\n")
    for rank, index in enumerate(top, 1):
        row = rows[int(index)]
        chunk_id = int(row["chunk_id"])
        print(f"[{rank}] score={float(scores[index]):.6f}  chunk_id={chunk_id}")
        print(f"    标题：{row.get('title', '')}")
        print(f"    URL：{row.get('url', '')}")
        print(f"    定位：{json.dumps(row.get('locator', {}), ensure_ascii=False)}")
        print(f"    正文：{texts.get(chunk_id, '')[:800]}\n")
    A4=pf()
    print(A4-A1,A4-A3,A3-A1)
if __name__ == "__main__":
    main()
