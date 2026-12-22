"""读取初评标注并按固定规则处理并列分数，与本地推理环境无关。"""

import json
from pathlib import Path

import numpy as np

DATASET = Path(__file__).resolve().parent / "datasets" / "v1"
TOP_KS = (15, 20, 25, 30, 35, 50)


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


def top_k_ids(scores, chunk_ids, k):
    """先找第 K 大的分数，同分时取 ID 小的段落，避免相同正文随机进出前 K。"""
    cutoff = np.partition(scores, -k)[-k]
    above = np.flatnonzero(scores > cutoff)
    tied = np.flatnonzero(scores == cutoff)
    tied = tied[np.argsort(chunk_ids[tied])[:k - len(above)]]
    rows = np.concatenate((above, tied))
    order = np.lexsort((chunk_ids[rows], -scores[rows]))
    return chunk_ids[rows[order]].tolist()
