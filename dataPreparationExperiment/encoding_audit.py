"""从日志回放分批边界，并以本机已存在的分词器复算。全程不加载推理模型。"""
import os
from pathlib import Path

from audit_io import SNAPSHOT, check, csv_rows, digest, read, write_csv
from embeddingExperiment.corpus import batches, fragments

# 固定词表文件内容，避免另一份同名缓存改变统计口径。
FILES = {
    "Qwen": ("Qwen--Qwen3-Embedding-0.6B", "tokenizer.json",
             "def76fb086971c7867b829c23a26261e38d9d74e02139253b38aeb9df8b4b50a"),
    "M3": ("BAAI--bge-reranker-v2-m3", "tokenizer.json",
           "69564b696052886ed0ac63fa393e928384e0f8caada38c1f4864a9bfbf379c15"),
    "中文": ("shibing624--text2vec-base-chinese", "vocab.txt",
           "45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c"),
}
LIMITS = {"Qwen": 32768, "M3": 8192, "中文": 512}
LABELS = {"Qwen": "Qwen3 三种规格", "M3": "bge-m3", "中文": "bge-large-zh-v1.5", "智谱": "embedding-3"}


def lengths(family, inputs):
    try:
        os.environ.setdefault("RAYON_NUM_THREADS", "4")
        from tokenizers import Tokenizer, BertWordPieceTokenizer
    except ImportError:
        return {}
    hub = Path.home() / ".cache/huggingface/hub"
    model, filename, expected = FILES[family]
    for path in (hub / f"models--{model}").glob(f"snapshots/*/{filename}"):
        if digest(path) != expected:
            continue
        tok = (BertWordPieceTokenizer(str(path)) if filename == "vocab.txt"
               else Tokenizer.from_file(str(path)))
        tok.no_padding()
        tok.no_truncation()
        counts = {}
        for i in range(0, len(inputs), 384):
            batch = inputs[i:i + 384]
            counts.update((s, len(e.ids)) for s, e in zip(batch, tok.encode_batch(batch), strict=True))
        return counts
    return {}


def analyze(rows, out):
    import json
    texts = {r["chunk_id"]: r["text"] for r in rows}
    source = list(texts.values())
    jobs = csv_rows(SNAPSHOT / "summary.csv")
    check(len(jobs) == len({(r["model"], r["dimensions"]) for r in jobs}) == 14, "实验组合不全")
    info = read(SNAPSHOT / "corpus.json")
    groups, dims, all_jobs = {}, {}, []
    for job in jobs:
        folder = SNAPSHOT / job["directory"]
        meta = read(folder / "metadata.json")
        model = meta["model"]
        family = "Qwen" if model.startswith("Qwen/") else {
            "BAAI/bge-m3": "M3", "BAAI/bge-large-zh-v1.5": "中文", "embedding-3": "智谱"}[model]
        check(meta["status"] == "completed" and meta["rows_sha256"] == info["rows_sha256"]
              and meta["rows"] == len(source) and model == job["model"]
              and str(meta["dimensions"]) == job["dimensions"], f"元数据不一致 {folder}")
        calls = csv_rows(folder / "requests.csv")
        ok = [(int(r["inputs"]), int(r["chars"]), int(r["prompt_tokens"]))
              for r in calls if r["status"] == "ok"]
        check(len(ok) == meta["successful_requests"] and len(calls) == meta["requests"]
              and sum(t for _, _, t in ok) == meta["observed_tokens"]
              and sum(r["status"] == "too_large" for r in calls) == meta["size_errors"] == 0,
              f"请求记录不符合基线 {folder}")
        parts = {}
        with (folder / "splits.jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                item = json.loads(line)
                i, cid = item["row"], item["chunk_id"]
                check(0 <= i < len(rows) and rows[i]["chunk_id"] == cid and cid not in parts
                      and len(item["part_chars"]) > 1 and all(n > 0 for n in item["part_chars"])
                      and sum(item["part_chars"]) == len(texts[cid]), f"分段记录异常 {cid}")
                parts[cid] = item["part_chars"]
        check(len(parts) == meta["split_rows"] == int(job["split_rows"]), "分段数不符")
        runs = {(r["batch_size"], r["batch_chars"]) for r in meta["runs"]}
        check(len(runs) == 1, "历史组批参数发生了变化")
        settings = (meta["part_chars"], runs.pop(), parts, ok)
        # 多个维度的成功请求须逐批一致，才能合并为同一行统计。
        check(groups.setdefault(family, settings) == settings, f"{family} 的分段或 Token 口径不一致")
        dims[family] = dims.get(family, 0) + 1
        all_jobs.append([model, meta["dimensions"], meta["part_chars"], len(parts),
                         sum(map(len, parts.values())), max(map(len, parts.values()), default=0),
                         len(calls), len(ok), meta["size_errors"], meta["observed_tokens"]])
    write_csv(out / "embedding_jobs.csv",
              ["模型","维度","预切阈值_字符","被分段原始块数","这些块拆出的片段数_未去重",
               "单块最多分段数_仅分段块","总请求","成功请求","超长错误","记录Token"], all_jobs)

    counts, summary, lines, details = {}, {}, [], []
    for key, label in LABELS.items():
        limit, batch, splits, usage = groups[key]
        unique = list(dict.fromkeys(source))
        parts = list(dict.fromkeys(p for s in unique for p in fragments(s, limit, {})))
        inputs = list(batches(parts, *batch))
        check([(len(g),sum(map(len,g))) for g in inputs] == [(n,c) for n,c,_ in usage],
              f"{key} 无法按条数及字符数重现请求")
        check({cid: list(map(len, fragments(text,limit,{}))) for cid,text in texts.items()
               if len(text)>limit} == splits, "分段与历史策略不符")
        result = summary[key] = {"jobs": dims[key], "threshold_chars": limit, "split_rows": len(splits),
                                  "max_parts": max(map(len, splits.values()), default=1)}
        item_a = f"| {label} | {dims[key]} | {limit:,} | {len(splits):,} | {result['max_parts']} |"
        if key == "智谱":
            # 只统计单条独占批次的已知用量，混合批次无法精确分摊。
            singles = {g[0]:u[2] for g,u in zip(inputs,usage) if len(g)==1}
            used = [singles[p] for p in fragments(texts[2245],limit,{}) if p in singles]
            lines.append(item_a + " 3,072 | 未估算 | — |")
            details.append(f"智谱将 2245 拆成 {len(splits[2245])} 段，其中 {len(used)} 段各自独占一次请求，"
                           f"累计 {sum(used):,} Token。剩余片段与其他输入合批。不能据此还原未分段整块的准确 Token 数。")
            continue
        measured = lengths(key,list(dict.fromkeys(unique+parts)))
        counts[key] = measured
        if not measured:
            lines.append(item_a + f" {LIMITS[key]:,} | 缺少本地词表 | — |")
            details.append(f"{label} 未找到锁定版本的本地分词器，保留请求原始统计。")
            continue
        cap = LIMITS[key]
        delta = [sum(measured[t] for t in g)-u[2] for g,u in zip(inputs,usage)]
        over = {cid for cid,t in texts.items() if measured[t]>cap}
        peak = max(texts,key=lambda k:measured[texts[k]])
        max_token = measured[texts[peak]]
        result.update(max_tokens=max_token, max_token_id=peak, over_limit=len(over),
                      over_limit_unsplit=len(over-splits.keys()), pre_split_within_limit=len(splits.keys()-over),
                      matched_batches=delta.count(0), batches=len(delta), diff_tokens=sum(delta))
        lines.append(item_a + f" {cap:,} | {max_token:,}（{peak}） | {len(over):,} |")
        details.append(f"按 {label} 的一组请求对账，{delta.count(0):,}/{len(delta):,} 批的 Token 数完全相符，"
                       f"本地合计与平台的差值为 {sum(delta):,} Token。按此分词器估算，{len(splits.keys()-over):,} 个已预切块"
                       f"的整块长度仍在窗口内，超限且未经预切的有 {len(over-splits.keys()):,} 个。")
    q_parts = [u[2] for u in groups["Qwen"][3] if u[:2] == (1,len(texts[2245]))]
    check(len(q_parts)==1 and source.count(texts[2245])==1, "最长块未独占请求")
    report = f"""## 4. 哪些块在向量化时被拆开了

相同模型不同维度的分段清单和成功请求用量逐批一致，表中按模型系列统计原始块。各行有重叠，不能相加。全部 {len(jobs)} 组的超长报错数均为 **0**。[逐组原始统计](embedding_jobs.csv)保留了失败尝试和成功请求的区别。

| 配置 | 组数 | 预切阈值（字符） | 被拆块数 | 单块最多段数 | Token 上限 | 整块最大 Token 估算（ID） | 估算超限块数 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(lines)}

**把两类分块分开看。** 教师主页中的 2245 原本就是一个 {len(texts[2245]):,} 字符的大块。Qwen 成功请求中它独占一批，平台返回 {q_parts[0]:,} Token。但一次接收全文并不能保证向量突出其中某一项专利。另一端，27065、27075 远在各组预切阈值之内，缺失的表名在编码前已经丢失。

原程序按字符数预切，分别编码后按段长加权、归一化，写回原行号对应的**一个**向量。分段没有增加可独立命中的 ID。已核对每段长度、总长度及分段边界，未发现程序裁掉后半段的记录。成功响应不足以证明服务端内部的处理细节。

### 分词估算的可信范围

{chr(10).join("- "+item for item in details)}

对每组按首见顺序回放去重、切分与组批，逐批比对输入条数和字符数。离线估算含分词器特殊符号，关闭补齐与截断。Qwen 用本机 0.6B 分词器，M3 用同系列重排器词表，中文 BGE 用兼容的中文 BERT 词表。兼容词表和批次总数的对账不能替代服务端逐条计量。词表版本由 `encoding_audit.py` 中的文件摘要锁定。

本轮参考 [Qwen 系列模型卡](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B)、[M3 模型规格](https://www.siliconflow.cn/models/BAAI%2Fbge-m3)、[BGE 中文序列长度](https://huggingface.co/BAAI/bge-large-zh-v1.5/blob/main/sentence_bert_config.json)及[智谱嵌入接口](https://docs.bigmodel.cn/api-reference/模型-api/文本嵌入)。智谱按单条请求的限制统计。

"""
    return report, summary, counts, {k:set(g[2]) for k,g in groups.items()}
