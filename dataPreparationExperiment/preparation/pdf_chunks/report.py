"""对照原件与数据库中实际返回的文本，生成无需联网的审核页及简报。"""

import csv
from html import escape as esc
import json
from collections import defaultdict
from urllib.parse import quote

from ..pdf_review.report import local, preview
from ..source import DATA, require
from .audit import page_text


def examples(db, baseline):
    # 按来源与关键事实定位实例。新块编号由本次写库结果决定，不依赖上次试跑。
    material = defaultdict(list)
    for r in db.execute("""SELECT v.doc_id,v.chunk_id,v.parent_id,p.kind,p.prefix,c.text,p.body,c.locator
            FROM retrieval_chunks v JOIN chunks c ON c.id=v.chunk_id JOIN parents p ON p.id=v.parent_id
            WHERE p.kind LIKE 'pdf_%' ORDER BY v.chunk_id"""):
        material[r["doc_id"]].append(dict(r))
    cases = []

    def add(i, page, title, note, *terms, old=None, show=None):
        hits = [row for row in material[i] if json.loads(row["locator"])["page"] == page and
                all(x in row["prefix"]+"\n"+row["text"] for x in terms)]
        require(len(hits) == 1, f"样例匹配异常 {i} 第 {page} 页 {title}，匹配 {len(hits)} 条")
        row = hits[0]
        loc = json.loads(row["locator"])
        pages = show or sorted({page, loc.get("page_end", page)})
        cases.append(dict(row, title=title, note=note, old=old, before=baseline[old] if old else "",
                          pages=pages, span=page_text(loc)))

    add(2481, 10, "《研究与发展管理》归入 B 级",
        "原件第 10 页末行左格为空。等级来自本轮人工确认，第 11 页仅供核对分组。原格保持空白。",
        "期刊等级：B级", "期刊名称：研究与发展管理")
    add(2314, 14, "删除架构图，保留同号异名课程",
        "2314 第 10 页不产生子块。第 13 页大学生心理健康教育和第 14 页军事技能均保留课程号 2224001020，按原行分开检索。",
        "2224001020", "课程名：军事技能", show=[13, 14])
    add(859, 42, "专业模块的学分与比例",
        "旧块只有多行表头和值。现在按列配对，专业与班型在检索前缀中。", "创新班", "专业模块",
        "学分：20.5", "比例：12.09%", "理论：17", "实践：3.5", old=27065)
    add(859, 42, "同一学期，创新班 19.3 学分",
        "旧块只剩学期表头。现在按列取数，学分、必修门数和选修建议处于同一个子块。此处只展示旧表的一列。",
        "创新班", "学期：4-1", "总学分：19.3", "必修学分：4.8", "必修门数：2", "建议）学分：14.5", old=27075)
    add(859, 54, "同一学期，卓越班 18.3 学分",
        "同一文件内的另一份培养方案有自己的学分表。检索和取父块时都需要区分班型。",
        "卓越班", "学期：4-1", "总学分：18.3", "建议）学分：13.5")
    add(2276, 16, "附表三的毕业设计",
        "核对课程号、学分、周数和第八学期。对应补充工作表第 43 行。可结合 4.2 逐格差异表复查。",
        "8915111120", "毕业设计（论文）", "学分：12", "第八学期：12")
    add(2271, 2, "第 5 项材料跨到下一页",
        "第 2 页答辩资格审查的材料清单延续到第 3 页。展开父块可一起查看办理时间和完成方式。",
        "递交材料", "录用证明、论文首页", "学位论文知识产权情况说明")
    add(2312, 3, "毕业要求、观测点与支撑课程",
        "观测点 3.3 跨两个表组，课程列表接到第 4 页。不同观测点分别建块。",
        "观测点：3.3", "GNSS", "HSE 管理")
    add(2472, 3, "作者署名条件跨页",
        "复核第 3 页末与第 4 页首。署名单位和第二作者条件应在同一段内。",
        "署名单位为西南石油大学，硕士研究生为第二作者")
    add(7, 1, "招生目录保留学院和专业",
        "方向重复出现时，检索前缀帮助区分所属学院、专业及学位类型。合并人数格按原表语义共享。",
        "001石油与天然气工程学院", "085706", "研究方向：01(非全日制)油气井工程", "802油层物理")
    add(2473, 8, "一门课对应三条网格记录",
        "原页只有一行，课程号所在格多了两道短线。逻辑行 30–32 合并为一个子块，课程号保留。",
        "31000010019", "国际贸易专题")
    add(2272, 1, "按箭头重排转导师流程",
        "按原图整理两条发起路径、共同步骤和审核结果。建议人工核对发起人、签字和审核顺序。",
        "转导师申请", "导师发起", "A523", "审核未通过")
    add(2337, 15, "补回人文社科报告的两档分值",
        "第 15 页续表缺少表头，分值被文字层夹入说明。将两列按原图复原，展开父块可查第 14 页的 A 级和共用备注。",
        "人文社科报告类", "30分/个", "10分/个", show=[14, 15])
    require("50 分/ 个" in cases[-1]["body"], "跨页成果分级不在同一父块")
    require(any("标※的为专业限选课程" in row["text"] and json.loads(row["locator"])["page"] == 14
                for row in material[2319]), "2319 表注丢失")
    require(any("第四步：完成学校云认证后" in row["text"] for row in material[2503]), "2503 操作步骤丢失")
    require(any("社会捐助奖助学金" in row["text"] and "配套补助" not in row["prefix"]
                for row in material[189]), "同级条目沿用了前一项的小标题")
    require(sum("国际贸易专题" in r["text"] and r["kind"] == "pdf_course"
                for r in material[2473]) == 1, "国际贸易专题重复")
    require(all(r["kind"] == "pdf_team" and json.loads(r["locator"])["page"] == 1
                for i in range(2333, 2337) for r in material[i]), "研究团队纳入了指定范围外的文段")
    return cases


FILES = [
    ("pdf_chunks", "PDF 子块", "按文档或子块 ID 筛选，查看检索前缀、正文、来源和含前缀的词元数。"),
    ("statistics", "逐份统计", "每份 PDF 的页数、表格、段落、父子块、跨页和短正文数量。"),
    ("examples", "原页对照索引", "本报告各例的父子块 ID、文件页与旧例编号。"),
    ("table_rows", "原表行去向", "按文件页、页内表、原行核对逻辑行及关联子块。多条编号用顿号分隔。"),
    ("structure", "结构与排除记录", "不单列的段落、进入前缀的标题和排除表行的依据。"),
    ("same_codes", "同号异名", "保留的原课程号、名称和位置，可直接按子块 ID 回查。"),
    ("duplicates", "文档内重复", "同一 PDF 内前缀与正文都完全相同的检索输入。"),
    ("long_inputs", "较长输入", "含前缀超过 480 个字符或 400 词元的 PDF 子块。字符数与模型词元数口径不同。"),
    ("review", "待核项目", "隔离的 PDF 子块及原因。只有标题行时表示本轮没有触发隔离。"),
]


def findings(m):
    f = m["pdf"]
    b, c, p = f["baseline"], f["child_tokens"], f["parent_tokens"]
    return [
        ("人工结论", "2314 已删除架构图和两处图题，第 10 页没有检索块。2319 同页课程及表注保留。2481 的《研究与发展管理》按人工确认记为 B 级。"),
        ("正文", f'{f["paragraphs"]:,} 段逐项检查。{f["structural"]:,} 段作为标题、表题或版面信息处理，其余段落均有文本去向。'
         '2272 流程与 2337 续表按原页重新组织，建议优先对照。'),
        ("表格", f'{f["tables"]} 张逻辑表中 {f["cross_tables"]} 张跨页。{f["rows"]:,} 行中 '
         f'{f["rows"]-f["excluded_rows"]:,} 行有子块，另排除 2328 的两行重复表头和 2465 的一行空白。'
         f'{f["cross"]:,} 条子块的主定位跨页，含跨页正文、表行及关联的复核格。'),
        ("检索上下文", f'{f["directions"]} 个招生方向均带学院和专业。{f["same_code_rows"]} 行同号异名课程的原号和名称都在对应子块内。'
         '学分表按学期取列，支撑课程按观测点归组，纵向合并格的组内学分不能按课程累加。'),
        ("短正文", f'旧版 {b["count"]:,} 块中有 {b["short"]:,} 条不足 20 个字符（{b["short"]/b["count"]:.1%}），'
         f'新版 {c["count"]:,} 条中有 {f["short"]} 条（{f["short"]/c["count"]:.1%}）。'
         '两者均按去掉首尾普通空格的正文计，保留了主干学科、期刊等级和学分小计等短事实。'
         f'新版拼入前缀后有 {f["short_input"]} 条不足 20 个字符。'),
        ("词元预算", f'按本地 Qwen 分词器计算，子块含前缀的中位数为 {c["p50"]}，最大 {c["maximum"]}，'
         f'超过 400 的有 {c["over"]} 条。父块含前缀的中位数为 {p["p50"]}，最大 {p["maximum"]:,}，'
         f'超过 1,500 的有 {p["over"]} 条。{f["long_inputs"]} 条列入长度抽查表。'
         '未调用云端模型，不保证其他分词器的计数相同。'),
        ("核验边界", f'同一 PDF 内有 {f["duplicate_groups"]} 组原表重复，保留各自来源。规则隔离 {f["review_count"]} 条。'
         '覆盖检查能发现漏行、重复归属和定位问题，不能代替逐格语义审核，也不能证明召回率提高。'),
        ("合并结果", f'{m["documents"]:,} 份来源已处理，{len(m["source_only"])} 份 HTML 按此前审核只保留来源。'
         f'完整库共 {m["total_parents"]:,} 个父块，{m["ready"]:,} 条可检索子块。'
         f'对原有 {m["html_ready"]:,} 条 HTML 的编号、父子关联、文档和检索文本逐条计算摘要，结果与复核版相同。')
    ]


def markdown(out, m, cases, duplicates):
    f = m["pdf"]
    md = [
        "# 阶段 4.3 · PDF 清洗与父子分块质量报告", "",
        "[原页与检索文本对照](report.html) · [完整实验库](corpus.sqlite3) · [运行与字段说明](../../PDF_PREPARATION.md)", "",
        f'本轮从 {f["docs"]} 份 PDF 的 {f["pages"]:,} 个原件页中整理出 **{f["parents"]:,} 个父块和 '
        f'{f["ready"]:,} 条可检索子块**。建议先看 2272 的流程和 2337 的分值，再看 859 的两组旧块对照。', "",
        "## 核验结果", ""]
    for label, text in findings(m):
        md.extend([f"- **{label}**　{text}"])
    md.extend(["", "## 原页抽查", "", "| 文档 | 文件页 | 父块 | 子块 | 观察点 |", "|---|---|---|---|---|"])
    for r in cases:
        md.append(f'| {r["doc_id"]} | {r["span"]} | {r["parent_id"]} | [{r["chunk_id"]}](report.html#c{r["chunk_id"]}) | {r["title"]} |')
    md.extend(["", "## 旧表对照", ""])
    for r in cases:
        if r["old"]:
            md += [f'### 旧块 {r["old"]} 对照新子块 {r["chunk_id"]}', "",
                   "> " + " / ".join(r["before"].splitlines()), "", r["prefix"], "", r["text"], "", r["note"], ""]
    md += ["## 两处按原图整理的内容", ""]
    for r in cases:
        if r["doc_id"] in (2272, 2337):
            md += [f'### 文档 {r["doc_id"]} · 子块 {r["chunk_id"]}', "", r["note"], "",
                   "> " + r["text"].replace("\n", "\n> "), ""]
    md.extend(["## 原表本身的重复", ""])
    for i, ids, pages, full in duplicates:
        md += [f'- 文档 {i} 第 {pages.split("、")[0]} 页，子块 {ids}。{full.splitlines()[-1]}']
    md += ["", "## 子块类型与导出文件", "", "| 类型 | 数量 |", "|---|---:|"]
    md.extend(f"| {name} | {n:,} |" for name, n in sorted(f["kinds"].items(), key=lambda x: -x[1]))
    md += [""]
    md.extend(f"- [{label}]({key}.csv)　{desc}" for key, label, desc in FILES)
    md += ["", "检索读取 retrieval_chunks 的 search_text。旧版题集的相关块 ID 和旧向量绑定旧库，不能直接用于本次快照。"
           "本轮不做向量化和检索评测。", ""]
    (out/"quality_report.md").write_text("\n".join(md), encoding="utf-8")


STYLE = """
*{box-sizing:border-box}
:root{--ink:#162e39;--teal:#006b61;--muted:#506673;--line:#d8e2e5}
body{margin:0;color:var(--ink);font:16px/1.72 'Microsoft YaHei UI','Microsoft YaHei',sans-serif;background:#f2f5f6}
a{color:var(--teal);text-decoration-thickness:1px;text-underline-offset:.2em}
a:hover{text-decoration:underline;color:#b35b1b}
main,header>div{max-width:1240px;margin:auto;padding:28px 4%}
header{background:#14343e;color:white;border-top:5px solid #50c5ad}
header a,header small{color:#a2e6d7}
h1,h2,h3,p{margin:0 0 12px}h1{font-size:clamp(24px,3vw,34px);line-height:1.34;margin-top:6px}
h2{font-size:23px;margin-top:22px}h3{font-size:20px;line-height:1.5}
small,.meta{font-size:14px;color:var(--muted)}
header .grid{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin:20px 0 0}
.grid div{border-top:1px solid #55707a;padding-top:10px}
strong{font-size:29px;line-height:1.25;display:block;font-variant-numeric:tabular-nums}
article,.panel{padding:22px 24px;background:white;border:1px solid var(--line);border-radius:10px;margin-bottom:20px}
section,article{scroll-margin-top:12px}
article:target{border-color:var(--teal);box-shadow:0 0 0 2px #a2e6d7}
nav{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:15px}
nav a{text-decoration:none}
label,.label{font-size:14px;font-weight:600;color:var(--teal)}
.flex{display:flex;gap:24px;align-items:flex-start;margin-top:14px}
.pages{flex:0 0 35%;display:flex;gap:10px;flex-wrap:wrap}
.pages a{min-width:100px;flex:1;color:var(--muted);font-size:13px;text-align:center}
.pages img{width:100%;display:block;border:1px solid #cedadd;margin:0 0 5px}
.evidence{min-width:0;flex:1}
.txt,.pref,code{overflow-wrap:anywhere;white-space:pre-wrap}
.txt{padding:14px 16px;background:#f4f8f9;margin:8px 0 12px;border-left:3px solid #147868}
.pref{font-size:15px;color:var(--muted);margin:4px 0 12px}
.old{background:#fcf6ee;border-left-color:#bf8548;font-size:15px}
.mark{display:inline-block;margin-right:10px;color:var(--teal);font-weight:600}
summary{cursor:pointer;color:var(--teal);font-weight:600}
details{padding:8px 0;border-top:1px solid var(--line)}
details>.txt{font-size:15px;border-left:0}
.note{color:var(--muted);font-size:15px;margin:5px 0}
.gridlinks{display:grid;grid-template-columns:1fr 1fr;gap:10px 30px;margin-top:10px}
.gridlinks a{display:block;font-size:15px;text-decoration:none}
dl{display:grid;grid-template-columns:8em 1fr;margin:0}dt{font-weight:600}dd{margin:0}
dt,dd{padding:11px 0;border-top:1px solid var(--line)}footer{text-align:right;font-size:14px}
@media(max-width:760px){.flex{display:block}.pages{margin-bottom:15px}.pages img{max-height:240px;object-fit:contain}
header .grid,.gridlinks{grid-template-columns:1fr 1fr}.gridlinks{display:block}article,.panel{padding:17px}dl{display:block}
dd{border:0;padding-top:0}main,header>div{padding:20px 4%}}
@media print{body{background:white;font-size:12px}.panel,article{break-inside:avoid}nav,footer{display:none}}
"""


def page_links(out, records, i, pages):
    links = []
    for page in pages:
        # 本快照自带全页预览，移动上级目录后仍可单独查看图文对照。
        src = preview(out, out, records, i, page)
        links.append(f'<a href="{src}" target="_blank"><img loading="lazy" src="{src}" '
                     f'alt="文档 {i} 第 {page} 页">第 {page} 页 · 放大</a>')
    return "".join(links)


def card(out, records, r, number):
    i, cid = r["doc_id"], r["chunk_id"]
    src = quote(local(DATA/records[i]["document"]["raw_path"], out)) + f'#page={r["pages"][0]}'
    old = ""
    if r["old"]:
        old = f'<div class="label">旧块 {r["old"]}</div><div class="txt old">{esc(" / ".join(r["before"].splitlines()))}</div>'
    return f"""<article id="c{cid}">
    <div class="meta"><span class="mark">{number:02d}</span>文档 {i}　·　文件页 {r["span"]}　·　
    <a href="{src}" target="_blank">打开原 PDF</a></div>
    <h3>{esc(r["title"])}</h3><p class="note">{esc(r["note"])}</p>
    <div class="flex"><div class="pages">{page_links(out, records, i, r["pages"])}</div>
    <div class="evidence">{old}<div class="label">检索前缀</div><div class="pref">{esc(r["prefix"])}</div>
    <div class="label">子块 {cid}　·　{r["kind"]}</div><div class="txt">{esc(r["text"])}</div>
    <details><summary>展开父块 {r["parent_id"]}</summary><div class="txt">{esc(r["body"])}</div></details>
    <details><summary>查看原文定位</summary><code>{esc(r["locator"])}</code></details>
    </div></div><footer><a href="#index">回到示例目录</a></footer></article>"""


def export(out, metrics, docs, cases, duplicates):
    records = {d["id"]: {"document": d} for d in docs}
    f = metrics["pdf"]
    with (out/"examples.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["文档ID", "文件页", "父块ID", "子块ID", "对照旧块ID", "观察点", "核验说明"])
        for r in cases:
            writer.writerow([r[k] for k in ("doc_id", "span", "parent_id", "chunk_id", "old", "title", "note")])
    markdown(out, metrics, cases, duplicates)
    items = [("原件 / 文件页", f'{f["docs"]} / {f["pages"]:,}'), ("PDF 父块", f'{f["parents"]:,}'),
             ("PDF 可检索子块", f'{f["ready"]:,}'), ("全库可检索子块", f'{metrics["ready"]:,}')]
    stats = "".join(f"<div><small>{title}</small><strong>{val}</strong></div>" for title, val in items)
    checks = "".join(f'<dt>{title}</dt><dd>{esc(t)}</dd>' for title, t in findings(metrics))
    index = "".join(f'<a href="#c{r["chunk_id"]}"><span class="mark">{n:02d}</span>{esc(r["title"])}</a>'
                    for n, r in enumerate(cases, 1))
    cards = "".join(card(out, records, r, n) for n, r in enumerate(cases, 1))
    dupes = "".join(f'<div class="flex"><div class="pages">{page_links(out, records, i, [int(pages.split("、")[0])])}'
                    f'</div><div class="evidence"><div class="label">文档 {i}　·　子块 {ids}</div>'
                    f'<div class="txt">{esc(full)}</div></div></div>' for i, ids, pages, full in duplicates)
    links = "".join(f'<dt><a href="{key}.csv">{label}</a></dt><dd>{desc}</dd>' for key, label, desc in FILES)
    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>4.3 · PDF 清洗与父子分块质量报告</title>
    <style>{STYLE}</style></head><body id="top">
    <header><div><small>西南石油大学问答语料　/　数据准备实验　/　阶段 4.3</small>
    <h1>PDF 清洗与父子分块质量报告</h1>
    <nav><a href="#index">原页抽查</a><a href="#checks">核验结果</a><a href="#dupes">原表重复</a>
    <a href="#data">数据文件</a><a href="quality_report.md">文字简报</a></nav>
    <div class="grid">{stats}</div></div></header>
    <main><section id="index" class="panel"><h3>原页抽查</h3>
    <p>两项确认已落实。建议优先看第 12、13 例的流程顺序和续表分值。点缩略图看整页，展开父块可核对相邻内容。</p>
    <div class="gridlinks">{index}</div></section>
    <p class="note">页码从 PDF 第一页起算。检索输入由前缀和子块正文组成，父块供后续扩展上下文使用。</p>
    {cards}
    <section id="checks" class="panel"><h2>核验结果</h2><dl>{checks}</dl></section>
    <section id="dupes" class="panel"><h2>原表重复</h2>
    <p>这两份矩阵的原页均有两个独立的高数行。保留原文与各自的行号，评测标注时留意两行证据等价。</p>{dupes}</section>
    <section id="data" class="panel"><h2>数据文件</h2>
    <p>下列明细只统计 PDF。完整实验库包含此前复核的 HTML。31 道旧题的相关块标签和旧向量不能直接沿用。</p>
    <dl>{links}</dl><nav><a href="manifest.json">快照清单</a><a href="corpus.sqlite3">完整 SQLite</a>
    <a href="../../PDF_PREPARATION.md">运行与字段说明</a><a href="#top">返回页首</a></nav></section>
    </main></body></html>"""
    (out/"report.html").write_text(html, encoding="utf-8")
