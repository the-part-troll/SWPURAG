"""将既有 Top 50 排名和当前语料、标注、切分记录交叉核对，不执行检索。"""

import csv
import json
import math
from collections import Counter
from statistics import mean

# 统一用已有的 Top 30 比较各组。固定案例只在原题和证据仍可核对时展示。
K = 30
FOCUS = ("Qwen/Qwen3-Embedding-4B", 1024)


def _records(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        if path.suffix == ".csv":
            yield from csv.DictReader(source)
        else:
            for line in source:
                if line.strip():
                    yield json.loads(line)


def _export(out, stem, notes, explanations, records):
    path = out / f"{stem}.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=explanations)
        writer.writeheader()
        writer.writerows(records)
    lines = [f"# {path.name} 字段说明", "", notes, "", "| 字段 | 含义 |", "| --- | --- |"]
    lines.extend(f"| `{field}` | {desc} |" for field, desc in explanations.items())
    (out / f"{stem}-help.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _model(row):
    return row["model"], int(row["dimensions"])


def _summaries(evaluation, blocks, gold, splits):
    """只截取已保存排名的前 K 个 ID，逐档与上次实际发布的得分核对。"""
    orders = {key: {} for key in splits}
    aliases = {}
    for row in _records(evaluation / "rankings.jsonl"):
        key, qid, ids = _model(row), row["qid"], row["chunk_ids"]
        if (key not in orders or qid not in gold or qid in orders[key]
                or len(set(ids)) != len(ids) or any(i not in blocks for i in ids)):
            raise ValueError(f"排名有重复、未知配置、题号或正文 ID，请检查 {key} / {qid}")
        aliases[key] = row["alias"]
        orders[key][qid] = ids
    if any(ranks.keys() != gold.keys() for ranks in orders.values()):
        raise ValueError("排名未覆盖全部配置和题目。")
    results = {}
    for row in _records(evaluation / "summary.csv"):
        key, k = _model(row), int(row["top_k"])
        ranks = orders[key]
        if (key, k) in results or k <= 0 or any(len(ids) < k for ids in ranks.values()):
            raise ValueError(f"汇总重复或候选不足，无法核验 {key} / Top{k}")
        hits, recalls, repeats, split_hits = [], [], [], 0
        for qid, ranking in ranks.items():
            chosen = ranking[:k]
            hits.append(len(gold[qid].intersection(chosen)))
            recalls.append(hits[-1] / len(gold[qid]))
            # 按原字符串比较，同一道题内首次以外的位置计为重复。不同问题分开计数。
            repeats.append(k - len({blocks[i]["text"] for i in chosen}))
            split_hits += len(splits[key].intersection(chosen))
        if sum(hits) != int(row["hit_count"]) or not math.isclose(mean(recalls), float(row["mean_recall"])):
            raise ValueError(f"逐题命中与已保存的汇总表不符，请核对 {key} / Top{k}")
        results[key, k] = dict(
            model=key[0], dimensions=key[1], top_k=k, questions=len(gold),
            slots=len(gold) * k, mean_recall=float(row["mean_recall"]),
            hit_pairs=sum(hits), missed_questions=hits.count(0),
            repeat_questions=len(repeats) - repeats.count(0), repeat_slots=sum(repeats),
            repeat_share=sum(repeats) / (len(gold) * k), split_slots=split_hits,
        )
    ks = {k for _, k in results}
    if K not in ks or len(results) != len(orders) * len(ks):
        raise ValueError(f"汇总表的组合或 K 值不完整，诊断至少需要 Top {K}。")
    max_k = max(ks)
    if any(len(ids) != max_k for ranks in orders.values() for ids in ranks.values()):
        raise ValueError("已保存排名的长度与最大 K 不一致。")
    return orders, aliases, results, max_k


def _cases(orders, gold, blocks, max_k):
    """基于 v1 的定点复核。只在能还原例证时使用相应解读。"""
    if FOCUS not in orders:
        return []
    ranks = orders[FOCUS]
    cases = []
    ids = ranks.get("q0001", [])
    if (ids[:2] == [2950, 3137] and 2988 in ids and gold["q0001"] == {2988}
            and "软件工程" in blocks[2950]["text"] and "网络空间安全" in blocks[3137]["title"]
            and "167 学分" in blocks[3137]["text"] and "169.5 学分" in blocks[2988]["text"]
            and "软件工程" not in blocks[2988]["text"]):
        position = ids.index(2988) + 1
        cases += [
            f"- **q0001 · 软件工程毕业学分**。第 1 名 `2950` 有专业和版本，第 2 名 `3137` "
            f"给出网络空间安全专业的 167 学分。标注的 `2988` 写有“至少获得 169.5 学分”，"
            f"却没写专业名，排第 {position}。若只把前 {position - 1} 条交给重排，该证据已不在候选内。"
        ]
    ids = ranks.get("q0009", [])
    if ({19180, 64314} <= set(ids) and gold["q0009"] == {19180, 64314}
            and blocks[19180]["text"] == blocks[64314]["text"]
            and "油气产业机器人" in blocks[19180]["text"] and "苟如意" not in blocks[19180]["text"]):
        n = sum(bool(set(r["q0009"]) & gold["q0009"]) for r in orders.values())
        cases += [
            f"- **q0009 · 教师研究方向**。`19180` 和 `64314` 的正文均有“油气产业机器人”，"
            f"教师姓名“苟如意”在文档标题中。两条分别排第 {ids.index(19180)+1}、{ids.index(64314)+1}。"
            f"{len(orders)} 组中仅 {n} 组在 Top {max_k} 找到该题任一正例，可用于复查姓名能否和栏目正确关联。"
        ]
    ids = ranks.get("q0028", [])
    if (50896 in ids and gold["q0028"] == {50896, 50898} and 50897 in blocks
            and blocks[50898]["text"] == "2025年11月5日" and "补测时间" in blocks[50897]["text"]
            and "2025年11月5日" in blocks[50896]["text"]
            and not any(50898 in r["q0028"] for r in orders.values())):
        cases += [
            f"- **q0028 · 体测补测日期**。`50897` 是“补测时间”小标题，`50898` 仅有“2025年11月5日”。"
            f"后者在全部配置的 Top {max_k} 均未命中。但同一通知的 `50896` 排第 {ids.index(50896)+1}，"
            f"已明确给出补测事项和这一天。按两个标注 ID 计算，Top {max_k} 召回率只有 50%，仍可找到答案。"
        ]
    ids = ranks.get("q0003", [])
    if (len(ids) >= 4 and set(ids[:4]) == gold["q0003"] and len({blocks[i]["text"] for i in ids[:4]}) == 1
            and len({blocks[i]["version_id"] for i in ids[:4]}) == 4):
        cases += [
            "- **q0003 · 专业代码**。前四名 " + "、".join(f"`{i}`" for i in ids[:4]) +
            " 来自四份培养方案，正文完全相同，均为该题正例。它们占四个名次，按 ID 算命中四次，"
            "按正文算只有一种表述。直接合并并丢弃其余出处会改变原评测口径。"
        ]
    return cases


def _neighborhood(ranks, gold, blocks, summaries, out):
    """只比较已入选的块与正例在同一版本中的序号，不扩写候选或改变原排名。"""
    pairs = sum(map(len, gold.values()))
    records = []
    lines = ["", "### 5.4 漏掉的正例离候选有多远", "",
             f"仍用 Qwen3-Embedding-4B 的 1024 维排名。对 {pairs} 对题目与正例，分别在本题前 K 名中"
             "寻找同版本、序号最近的块。每对只放进一列，距离按文档内的 ordinal 计算，不用 ID 相减。", "",
             "| Top K | 直接命中 | 仅差 1 块 | 同版本序号差 ≥ 2 | 无同版本候选 |",
             "| ---: | ---: | ---: | ---: | ---: |"]
    for k in sorted(k for model, k in summaries if model == FOCUS):
        counts = Counter()
        for qid, ids in gold.items():
            for cid in sorted(ids):
                target = blocks[cid]
                # 同距离时选名次靠前者。若该版本无候选，距离及对应 ID、名次都留空。
                candidates = ((abs(blocks[i]["ordinal"] - target["ordinal"]), rank, i)
                              for rank, i in enumerate(ranks[qid][:k], 1)
                              if blocks[i]["version_id"] == target["version_id"])
                distance, rank, nearest = min(candidates, default=(None, None, None))
                counts[distance] += 1
                records.append(dict(qid=qid, chunk_id=cid, top_k=k, version_id=target["version_id"],
                                    nearest_id=nearest, nearest_rank=rank, distance=distance))
        if counts[0] != summaries[FOCUS, k]["hit_pairs"]:
            raise ValueError(f"同版本位置与正例命中数不一致，请检查 Top {k}")
        far = pairs - counts[0] - counts[1] - counts[None]
        lines.append(f"| {k} | {counts[0]} | {counts[1]} | {far} | {counts[None]} |")
        if k == K:
            note = (f"Top {K} 漏掉 {pairs - counts[0]} 对。假设每个候选都保留，向前后各取一个相邻块，"
                    f"最多能多覆盖其中 **{counts[1]} 对**。另有 {far} 对虽有同版本候选，却离得更远。"
                    "相邻不保证语义相关，远处也可能跨章节。该统计只衡量原标注 ID 的位置覆盖，"
                    "无法推断重排前后扩展对答案质量的实际收益。")
    _export(out, "ranking_distance", "Qwen3-Embedding-4B，1024 维。每个 K 下每题每个正例一行。"
            "若本题前 K 名中没有同版本候选，最后三列留空。", {
        "qid": "题号。", "chunk_id": "标注正例 ID。", "top_k": "每题取前 K 名。",
        "version_id": "正例所在文档版本。", "nearest_id": "同版本内 ordinal 最接近的候选 ID。",
        "nearest_rank": "该候选在原始排名中的名次，距离相同时取排名靠前者。",
        "distance": "同版本内 ordinal 之差的绝对值。0 表示直接命中，1 表示相邻。",
    }, records)
    return lines + ["", note, "", "[逐题距离明细](ranking_distance.csv) · [距离字段](ranking_distance-help.md)"]


def analyze(db, out, snapshot, evaluation, dataset) -> str:
    """在只读连接上核验当前正文与历史排名，返回可嵌入总报告的 Markdown。"""
    blocks = {r["id"]: r for r in db.execute("""
        SELECT c.id, c.version_id, c.ordinal, c.text, v.title,
               json_extract(c.locator, '$.kind') AS kind,
               json_extract(c.locator, '$.row_type') AS row_type,
               json_extract(c.locator, '$.page') AS page
        FROM documents d JOIN versions v ON d.current_version_id = v.id
        JOIN chunks c ON c.version_id = v.id
    """)}
    questions = {q["qid"]: q for q in _records(dataset / "questions.jsonl")}
    gold = {qid: {c["chunk_id"] for c in q["relevant_chunks"]} for qid, q in questions.items()}
    all_gold = set().union(*gold.values())
    if not questions or not all(gold.values()) or not all_gold <= blocks.keys():
        raise ValueError("题集为空、题目没有正例，或正例无法回指当前语料。")
    splits = {}
    for job in _records(snapshot / "summary.csv"):
        ids = {r["chunk_id"] for r in _records(snapshot / job["directory"] / "splits.jsonl")}
        if len(ids) != int(job["split_rows"]) or not ids <= blocks.keys():
            raise ValueError(f"切分明细与快照不一致，请核对 {job['directory']}")
        splits[_model(job)] = ids
    orders, aliases, summaries, max_k = _summaries(evaluation, blocks, gold, splits)
    _export(out, "ranking_summary", "每个模型、维度与 K 值一行。不同题独立计数。同一位置可以同时属于重复、分段和命中。", {
        "model": "模型 ID。", "dimensions": "向量维度。", "top_k": "每题取前 K 名。",
        "questions": "参与评测的题数。", "slots": "候选总位置数，题数乘以 K。",
        "mean_recall": "逐题正例召回率的算术平均值，范围 0 到 1。",
        "hit_pairs": "各题命中的正例 ID 数之和。", "missed_questions": "未命中任一正例 ID 的题数。",
        "repeat_questions": "前 K 名包含完全相同正文的题数。",
        "repeat_slots": "题内与此前候选正文逐字相同的额外位置数之和，保留首次出现。",
        "repeat_share": "重复位置数除以总位置数，范围 0 到 1。",
        "split_slots": "该配置下正文建库时经分段合成的候选位置数，含未标注的正文。",
    }, summaries.values())

    cols = {k: f"{aliases[k]}_{k[1]}" for k in orders}
    evidence = []
    for qid, ids in gold.items():
        for cid in sorted(ids):
            row = blocks[cid]
            positions = {cols[k]: v[qid].index(cid)+1 if cid in v[qid] else "" for k, v in orders.items()}
            evidence.append(dict(
                qid=qid, chunk_id=cid, title=row["title"], version_id=row["version_id"],
                kind=row["kind"], row_type=row["row_type"], page=row["page"],
                chars=len(row["text"]), hit_configs=sum(bool(v) for v in positions.values()), **positions,
            ))
    _export(out, "ranking_evidence", f"每题每个正例 ID 一行。排名从 1 开始，空白表示该组合 Top {max_k} 未命中。", {
        "qid": "题号。", "chunk_id": "正例正文块 ID。", "title": "所在文档的标题。",
        "version_id": "文档版本 ID。", "kind": "正文来源类型。",
        "row_type": "PDF 内容类型，HTML 留空。", "page": "PDF 文件页序，HTML 留空。",
        "chars": "正文字符数，包含空白。", "hit_configs": f"命中该正例的配置数量，最多 {len(orders)}。",
        **{field: f"{model} 的 {dim} 维向量中，该正例在本题的名次。" for (model, dim), field in cols.items()},
    }, evidence)

    types = Counter((blocks[i]["kind"], blocks[i]["row_type"]) for i in all_gold)
    tables = {i for i, r in blocks.items() if r["row_type"] == "table"}
    table_q = [q for q in gold if gold[q] & tables]
    touched = set().union(*splits.values())
    pending = sum(q.get("review_status") == "pending" for q in questions.values())
    sizes = [len(blocks[i]["text"]) for i in all_gold]
    missed = [f"`{r['qid']} / {r['chunk_id']}`" for r in evidence if not r["hit_configs"]]
    repeated_gold = sum(len(ids) > len({blocks[i]["text"] for i in ids}) for ids in gold.values())
    total = len(questions) * K
    lines = [
        "## 5. 标注覆盖与候选重复", "",
        f"按已保存的 {len(orders)} 组 Top {max_k} 排名逐题复算，{len(summaries)} 行汇总的命中数和平均召回率均与原评测一致。"
        f"共 {len(questions)} 题，" + ("全部" if pending == len(questions) else f"其中 {pending} 题") +
        "仍待人工复核。未标注块也可能支持回答。", "",
        "### 5.1 哪些情况在现有评测中缺少正例", "",
        f"- {len(evidence)} 对题目与正例涉及 {len(all_gold)} 个不同 ID、"
        f"{len({blocks[i]['text'] for i in all_gold})} 种正文、{len({blocks[i]['version_id'] for i in all_gold})} 份当前文档。"
        f"其中 HTML {sum(n for (kind, _), n in types.items() if kind == 'html')} 块，"
        f"PDF 普通文本 {types['pdf', 'text']} 块，普通表格行 {types['pdf', 'table']} 块。"
        f"全库有 {len(tables):,} 个普通 PDF 表格行，题集中只有 {len(table_q)} 题标注了这类证据"
        + (f"（{'、'.join(table_q)}）" if 0 < len(table_q) <= 4 else "") + "。",
        f"- 正例长度为 {min(sizes)}～{max(sizes)} 字符。全库至少被一种配置分段过的 {len(touched):,} 个 ID 中，"
        f"{len(touched & all_gold)} 个属于标注正例。分段块会作为候选参与竞争，本轮结果难以单独衡量长正例经过分段合成后的可检索性。",
        f"- 所有配置的 Top {max_k} 都没有命中的题目与正例组合共 {len(missed)} 对"
        + ("，分别为 " + "、".join(missed) if 0 < len(missed) <= 8 else "") + "。"
        "建议先对照原件确认这些 ID 单独表达了什么，再区分标注范围与切块问题。", "",
        f"### 5.2 同样的 Top {K} 能看到多少种正文", "",
        f"每组有 {total:,} 个候选位置。每题从前往后看，原始正文逐字相同的第 2 次及后续出现记为重复，跨题重新计数。"
        f"{repeated_gold} 题自身就有同文不同 ID 的正例，因此重复率衡量候选多样性，不能直接解释为可删除比例。", "",
        "| 模型 | 维度 | 平均召回率 | 零命中题数 | 有重复的题数 | 重复位置 | 重复占比 | 分段位置 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for (key, k), r in summaries.items():
        if k == K:
            lines.append(f"| {key[0].removeprefix('Qwen/')} | {key[1]} | {r['mean_recall']:.2%} | "
                         f"{r['missed_questions']} | {r['repeat_questions']} | {r['repeat_slots']} | "
                         f"{r['repeat_share']:.2%} | {r['split_slots']} |")
    lines += ["", "分段位置按该配置自己的分段记录统计，包含未标注的候选。零命中题指没有任何标注 ID 进入该题候选。"]
    if (FOCUS, K) in summaries:
        r = summaries[FOCUS, K]
        lines += ["", f"以 Qwen3-Embedding-4B 的 1024 维结果为例，{r['repeat_questions']} 道题的前 {K} 名中有重复，"
                  f"扣除题内重复后，平均每题能看到 {(total-r['repeat_slots']) / len(questions):.1f} 种正文。"
                  "该数字只描述现有结果，不能预测去重后再补足候选的实际召回率。"]
    examples = _cases(orders, gold, blocks, max_k)
    if examples:
        lines += ["", "### 5.3 从排名回查实际片段", "",
                  "以下名次取自 Qwen3-Embedding-4B 的 1024 维结果。排名与片段能定位待检查之处，改动后的收益仍需对照实验。", "",
                  *examples]
    if (FOCUS, K) in summaries:
        lines += _neighborhood(orders[FOCUS], gold, blocks, summaries, out)
    lines += ["", "[逐配置与 K 统计](ranking_summary.csv) · [统计字段](ranking_summary-help.md) · "
              "[逐正例名次](ranking_evidence.csv) · [名次字段](ranking_evidence-help.md)"]
    return "\n".join(lines) + "\n"
