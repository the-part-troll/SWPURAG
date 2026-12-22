"""全库结构、原件覆盖、长度、重复与文本异常。全部阈值只标记复查线索。"""
import json
import re
from collections import Counter, defaultdict
from bisect import bisect_left

from audit_io import check, write_csv

SIGNALS = {
    "PDF字形占位": r"\(cid:\d+\)",
    "替换字符": r"\ufffd",
    "控制字符": r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]",
    "私用区字符": r"[\ue000-\uf8ff]",
    "疑似标签或实体": r"(?i)</?(?:tr|td|script|img|span|p|div|a|br|iframe|style)(?:\s[^>\n]*|/?)>|&(?:amp|quot|nbsp|gt|lt|#\d{2,5});",
    "仅数字符号空白": r"^[\W_\d]+$",
}
# 本轮已人工查看这些没有行定位的 PDF 页。仅在原件与基线签名都核对后使用。
REVIEWED = {(2277,14):"课程结构、学分要求及各学期分配表",
            (2277,15):"必修课程表", (2277,16):"必修课程续表",
            (2277,17):"选修课程表", (2277,18):"选修课程续表",
            (2336,7):"研究图示及图注", (2315,18):"仅页码",
            (2338,16):"仅页码", (2478,10):"仅页码"}
BINS = ("1–19","20–49","50–99","100–199","200–479","480–1,199","≥1,200")
CUTS = (19,49,99,199,479,1199)


def _distribution(lengths):
    vals = sorted(lengths)
    quantiles = [vals[int((len(vals)-1)*q/100)] for q in (10,50,90,95,99,100)]
    freq = Counter(bisect_left(CUTS,n) for n in vals)
    return {"n":len(vals), "percentiles":quantiles, "bins":[freq[i] for i in range(len(BINS))]}


def _files(docs, groups, pages, out):
    gap_lines, doc_rows = [], []
    for v, d in docs.items():
        group = groups[v]
        page_count = d.get("pages", 0)
        valid = set(range(1,page_count+1))
        check(pages[v] <= valid, f"版本 {v} 存在越界页码")
        gaps = sorted(valid - pages[v])
        ref = f"../../../data/{d['raw_path']}"
        for gap in gaps:
            gap_lines.append(f"| {v} | [{d['title']}]({ref}#page={gap}) | {gap} | "
                             f"{REVIEWED.get((v,gap),'待核对')} |")
        doc_rows.append([d["doc"],v,d["source"],d["title"],d["raw_path"],d["status"],len(group),
                         len({r["text"] for r in group}),sum(len(r["text"])<20 for r in group),
                         max((len(r["text"]) for r in group),default=0),page_count or "",
                         len(pages[v]) if page_count else "", "、".join(map(str,gaps))])
    write_csv(out/"documents.csv",["文档ID","版本ID","来源键","标题","原件路径_相对data","原件哈希校验",
                                  "块数","文档内不同正文数","不足20字符块数","最长字符数","PDF总页数",
                                  "有定位页数","缺定位文件页"],doc_rows)
    check({(v,i) for v,d in docs.items() for i in range(1,d.get("pages",0)+1) if i not in pages[v]}
          == set(REVIEWED), "未定位页与核实记录不符")
    return "\n".join(gap_lines)


def analyze(db, rows, docs, counts, splits, out):
    per_doc, by_source, pages = defaultdict(list), defaultdict(list), defaultdict(set)
    lenses, occurrences = defaultdict(list), defaultdict(list)
    flags = {key:re.compile(p) for key,p in SIGNALS.items()}
    hits, sizes = defaultdict(list), Counter()
    for r in rows:
        cid, v, s = r["chunk_id"], r["version_id"], r["text"]
        loc = json.loads(r["locator"])
        kind = loc["kind"].upper()
        check(r["raw_path"].endswith("."+kind.lower()), f"来源类型不符 {cid}")
        if kind == "PDF":
            pages[v].add(loc["page"])
        per_doc[v].append(r)
        by_source[docs[v]["source"]].append(r)
        occurrences[s].append(r)
        lenses[kind].append(len(s))
        for f, regex in flags.items():
            if regex.search(s):
                hits[f].append(cid)
        sizes["text"] += len(s.encode())
        sizes["locator"] += len(r["locator"].encode())
        for k,value in loc.items():
            # 原字段使用 json.dumps 默认分隔符，以下仅作字段贡献的近似比较。
            sizes[k] += len(json.dumps({k:value}, ensure_ascii=False).encode())
    n = len(rows)
    dist = {k:_distribution(vals) for k,vals in {"全部":lenses["HTML"]+lenses["PDF"],**lenses}.items()}
    gaps = _files(docs,per_doc,pages,out)
    bad_ord = [v for v,g in per_doc.items() if sorted(r["ordinal"] for r in g)!=list(range(1,len(g)+1))]
    empty = sum(not r["text"].strip() for r in rows)
    blank_docs = sum(not g for g in per_doc.values())
    distinct = len(occurrences)
    reused = {s:len({r["version_id"] for r in g}) for s,g in occurrences.items()}
    cross = [s for s,k in reused.items() if k>1]
    num_shared = sum(len(occurrences[s]) for s in cross)
    repeated = sum(len(g)>1 for g in occurrences.values())
    ws = len({re.sub(r"\s+","",s) for s in occurrences})
    stats = dict(rows=n,documents=len(docs),sources=len(by_source),distinct_texts=distinct,
                 repeated_texts=repeated,repeat_extra=n-distinct,cross_document_texts=len(cross),
                 cross_document_rows=num_shared,distinct_ignoring_whitespace=ws,
                 duplicate_row_exposure=n-distinct+repeated,short_rows=dist["全部"]["bins"][0],
                 raw_sha_passed=len(docs),pdf_pages=sum(d.get("pages",0) for d in docs.values()),
                 pdf_pages_missing=len(REVIEWED),pdf_files_missing=len({v for v,_ in REVIEWED}),
                 empty_texts=empty,empty_documents=blank_docs,noncontinuous_versions=bad_ord,
                 distribution=dist,bin_labels=BINS,signal_counts={k:len(hits[k]) for k in SIGNALS},
                 text_bytes=sizes["text"],locator_bytes=sizes["locator"])
    sorted_sources = sorted(by_source.items(),key=lambda t:-len(t[1]))
    source_rows = []
    for key,g in sorted_sources:
        short = sum(len(r["text"])<20 for r in g)
        source_rows.append([key,len({r["version_id"] for r in g}),len(g),short,round(short/len(g),6),
                            len({r["text"] for r in g}),sum(len(r["text"])>1200 for r in g)])
    write_csv(out/"sources.csv",["来源键","文档数","块数","不足20字符块数","短块占比_0至1",
                                 "来源内不同正文数","超过1200字符块数"],source_rows)
    def chunk_detail():
        flagged = defaultdict(list)
        for name,ids in hits.items():
            for i in ids:
                flagged[i].append(name)
        for r in rows:
            cid, v, s = r["chunk_id"], r["version_id"], r["text"]
            loc = json.loads(r["locator"])
            yield [cid,v,r["ordinal"],loc["kind"],loc.get("page"),loc.get("table"),loc.get("row"),
                   len(s),len(occurrences[s]),reused[s],occurrences[s][0]["chunk_id"],
                   *[counts[k].get(s) for k in ("Qwen","M3","中文")],
                   "、".join(k for k,ids in splits.items() if cid in ids),
                   "、".join(flagged.get(cid,()))]
    write_csv(out/"chunk_audit.csv",["块ID","版本ID","文内序号","类型","PDF页","页内表号","表内行",
              "字符数","同文块数_含自身","同文文档数","同文最小块ID","Qwen估算Token","M3估算Token",
              "BGE中文估算Token","实际预切模型组","字符复查信号"],chunk_detail())
    sorted_dupes=sorted((g for g in occurrences.values() if len(g)>1),key=lambda g:(-len(g),g[0]["chunk_id"]))
    write_csv(out/"same_text.csv",["组内最小块ID","同文块数","文档数","字符数","前10个块ID"],
              ([g[0]["chunk_id"],len(g),reused[g[0]["text"]],len(g[0]["text"]),
                "、".join(str(r["chunk_id"]) for r in g[:10])] for g in sorted_dupes))
    total = db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    def mib(k):
        return sizes[k]/2**20
    quant = "\n".join("| "+k+" | "+" | ".join(f"{x:,}" for x in [d['n'],*d['percentiles']])+" |"
                      for k,d in dist.items())
    bins = "\n".join(f"| {b} | "+" | ".join(f"{dist[k]['bins'][i]:,}" for k in ("HTML","PDF","全部"))
                     +f" | {dist['全部']['bins'][i]/n:.2%} |" for i,b in enumerate(BINS))
    source_table = "\n".join(f"| {key} | {num} | {length:,} | {short:,} | {ratio:.1%} |"
                             for key,num,length,short,ratio,*_ in source_rows[:6])
    signal_table = "\n".join(f"| {key} | {len(hits[key]):,} | {'、'.join(map(str,hits[key][:4])) or '—'} |"
                             for key in SIGNALS)
    first = f"""## 1. 从原件到正文，先检查有没有漏掉内容

### 1.1 数据范围与完整性

从 `documents.current_version_id` 选出 {len(docs):,} 份当前文档，涉及 {len(by_source)} 个来源。所有版本共 {total:,} 块，本次分析 {n:,} 块，排除 {total-n} 个历史块。SQLite 完整性与外键检查通过。没有正文的当前文档 {blank_docs} 份，空白正文 {empty} 块，文内序号未从 1 连续排列的版本 {len(bad_ord)} 个。序号连续只能验证记录顺序，无法保证版面阅读顺序正确。

{len(docs)-sum('pages' in d for d in docs.values()):,} 份 HTML 和 {sum('pages' in d for d in docs.values()):,} 份 PDF 的本地原件均可读取，逐文件 SHA-256 与数据库一致。现存原件足以支持下一轮解析实验。此检查不涵盖尚未收录的网页，也无法证明官网内容仍是最新版本。

### 1.2 逐页对照发现了什么

逐份读取 PDF 的物理页数，把文件页与 `locator.page` 求差。{stats['pdf_pages']:,} 页中，{stats['pdf_pages']-len(REVIEWED):,} 页至少有一个块指向，另有 **{len(REVIEWED)} 页无块指向**。本次逐页打开原件核对这 9 页，看到 5 页课程与学分表、1 页研究图示和 3 页仅有页码。已命中一页同样不代表这页的全部信息都已入库。

| 版本 ID | 原件链接 | 文件页 | 目视核对 |
| ---: | --- | ---: | --- |
{gaps}

**值得优先复核的断点在 65663。** 这是版本 2277 的最后一块。它列出了附表名称，但第 14 至 18 页的表格没有任何对应页的块。若提问涉及学期学分或具体课程，扩大 Top K 无法让这些原页数据进入候选。其他来源是否有同样的证据，还要另查。

### 1.3 长度在不同资料间相差多大

长度使用 Python 字符数，含空白与换行。分位数取升序数组下标 ⌊(块数−1)×比例⌋。模型的 Token 长度另见第 4 节。

| 来源 | 块数 | P10 | 中位数 | P90 | P95 | P99 | 最长 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{quant}

| 字符区间 | HTML | PDF | 合计 | 全库占比 |
| --- | ---: | ---: | ---: | ---: |
{bins}

不足 20 字符的块中，HTML 占 {dist['HTML']['bins'][0]/stats['short_rows']:.2%}。下表按块数列出最大的六个来源。比较时既要看比例，也要看受影响的绝对数量。来源键由历史采集清单指定，可能同时容纳多个主题。

| 来源键 | 文档数 | 块数 | 不足 20 字符 | 来源内占比 |
| --- | ---: | ---: | ---: | ---: |
{source_table}

[所有来源](sources.csv) · [逐文档核对](documents.csv) · [逐块指标](chunk_audit.csv)

### 1.4 正文重复，有多少发生在不同文档之间

共有 **{distinct:,} 种**逐字不同的正文。出现两次及以上的有 {repeated:,} 种，涉及 {stats['duplicate_row_exposure']:,} 个块。按每种正文只计第一处的口径，其余共有 {n-distinct:,} 个位置，占 {1-distinct/n:.2%}。其中有 {len(cross):,} 种正文跨文档出现，跨文档同文组共覆盖 {num_shared:,} 个位置，含各组首次出现。

仅在内存中忽略全部空白作敏感性对照，不同字符串数量降到 {ws:,}，比逐字比较少 {distinct-ws:,} 种。空白可能区分英文单词、表格单元或编号，因此不能按这个数估算可删除量。建议从[同文分组](same_text.csv)回查不同出处，优先关注表头、教师栏目和跨专业条款。

### 1.5 字符异常是否真的影响理解

| 定向筛查条件 | 命中块数 | 示例 ID（至多四个） |
| --- | ---: | --- |
{signal_table}

- **69137** 中 `(cid:65535)` 出现 60 次。打开[该 PDF 首页](../../../data/{docs[2322]['raw_path']}#page=1)能读到“土木工程专业（应用型）人才培养方案”。同页的 69138 仍能读出培养目标，说明同一页可以局部失真。
- **42586** 的论文题名出现 `��-wave-paired`，**47627** 的网址中含 U+0002。核查时需比较原始网页、字符编码与解析结果，不能仅凭数据库断定异常发生在哪一步。
- **2285** 的私用区字符可能是项目符号。**4365** 只有数字和连字符，内容具有电话格式。相同的筛查条件可能命中有价值的信息。

### 1.6 出处信息的存储开销

按 UTF-8 字节计算，正文 {mib('text'):.2f} MiB，`locator` {mib('locator'):.2f} MiB，约为正文的 {mib('locator')/mib('text'):.2f} 倍。把各字段独立序列化作近似比较，`faculty_scope` 占 {mib('faculty_scope'):.2f} MiB，`college_scope` 占 {mib('college_scope'):.2f} MiB，`selector` 占 {mib('selector'):.2f} MiB，`cells` 占 {mib('cells'):.2f} MiB，`line / column / paragraph` 合计 {sum(mib(k) for k in ('line','column','paragraph')):.2f} MiB。以上量不包含 SQLite 索引、页和文件空闲空间。

如果后续精简，优先核对哪些教师、学院信息可以在同文档内共享。文件路径已由版本表记录。保留版本关系、文内顺序及原件页表行定位，才能区分同文不同出处，并支持第 3 节的复查。
"""
    return first, stats
