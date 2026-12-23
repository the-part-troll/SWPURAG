"""本机离线报告。首页只列关键对照，详细表格和原行按文档、文件页分开。"""

from collections import Counter, defaultdict
import csv
from html import escape
import os
from pathlib import Path
from urllib.parse import quote

import pypdfium2 as pdfium

from .quality import group_at, semester
from ..source import DATA, require


FIELDS = {
    "documents": "文档ID 旧版本ID 题名 文件页数 逻辑表组 待核页数 原件路径 SHA256",
    "pages": "文档ID 文件页 页面类型 去重后字符数 图片数 白色底框数 默认候选表框数 页内表数 方案范围 章节 版面或表格线索 原件路径",
    "tables": "文档ID 文件页 页内表号 逻辑表号 类型 方案范围 逻辑表题 物理行数 网格列数 本页表头行数 表头来源页 列名路径 本页起始的数据行数 待核原因",
    "links": "文档ID 前页 后页 对象 逻辑表号 已接续 判据 字段或正文断点",
    "images": "文档ID 文件页 页内图号 原图宽像素 原图高像素 页面占比百分数 页面类型 页级线索",
    "review": "优先级 文档ID 文件页 对象 位置 复核线索 本地对照页",
    "codes": "文档ID 逻辑表号 文件页 页内表号 表内行号 课程号 课程名称",
    "cases": "文档ID 文件页 通过的核对项",
    "baseline": "文档ID 文件页 旧诊断可疑行数 新表页首课程号 新表后续行含此号的行数",
}


def link(i,p):
    return f"viewer/{i}.html#p{p}"


def thumb(i,p):
    return f"previews/{i}-{p}.png"


def render(out, records, screens):
    (out/"previews").mkdir()
    for i in sorted({i for i,_ in screens}):
        record = records[i]
        with pdfium.PdfDocument(DATA/record["document"]["raw_path"]) as pdf:
            require(len(pdf)==len(record["pages"]), f"渲染器与解析器页数不一致 {i}")
            for pn in sorted(n for did,n in screens if did==i):
                page = pdf[pn-1]
                bitmap = page.render(scale=1580/max(page.get_size()))
                im = bitmap.to_pil()
                im.save(out/thumb(i,pn))
                im.close()
                bitmap.close()
                page.close()


def frame(title,body,prefix=""):
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(title)}</title><link rel="stylesheet" href="{prefix}report.css"></head>'
            f'<body>{body}</body></html>')


def grid(headers, rows, wide=False, trusted=False):
    parts = ['<div class="scroll"><table'+(' class="wide"' if wide else '')+'><thead><tr>']
    parts.extend(f"<th>{escape(str(h))}</th>" for h in headers)
    parts.append("</tr></thead><tbody>")
    for row in rows:
        parts.append("<tr>")
        for value in row:
            content = str(value) if trusted else escape(str(value))
            style = ' class="long"' if wide and len(content) > 20 else ""
            parts.append(f"<td{style}>{content}</td>")
        parts.append("</tr>")
    return "".join(parts)+"</tbody></table></div>"


def figure(i,p,base=""):
    image = base+thumb(i,p)
    return (f'<figure><a href="{image}" target="_blank"><img src="{image}" loading="lazy" '
            f'alt="文档 {i} 第 {p} 页原件"></a><figcaption>文档 {i} · 文件第 {p} 页 · 点击放大原页</figcaption></figure>')


def page_table(record,t):
    g = record["tables"][t["logical_id"]-1]
    n = t["page"]
    title = escape(g["title"] or g["section"] or g["scope"])
    number = t["index"]
    first = g["fragments"][0][0]
    reason = (f"表头来自第 {first} 页" if g["known"] else "列名未确认，按原列号保留")
    span = "、".join(f'<a href="#p{p}">{p}</a>' for p,_ in g["fragments"])
    result = [f'<h3>{title}</h3><small>{g["kind"]} · 逻辑表 {g["id"]} · 本页表 {number} · {reason} · 涉及页 {span}</small>']
    if g.get("terms"):
        terms = g["terms"]
        keys = list(dict.fromkeys(k for field in terms for k in field["fields"]))
        result.append(grid(["学期",*keys],[[a["term"],*(a["fields"].get(k,"") for k in keys)] for a in terms]))
    visible = []
    for row in g["rows"]:
        if [row["page"],row["table"]] == [n,number]:
            label = str(row["row"])
            if "continued_at" in row:
                label += " ↪"
        elif row.get("continued_at",[])[:2] == [n,number]:
            label = f'↩ {row["page"]} 页'
        else:
            continue
        visible.append([label,*row["values"]])
    if visible:
        result.append(grid(["原行",*g["columns"]],visible,wide=True))
    elif len(t["ys"]) == t["header_rows"]+1:
        result.append(grid(g["columns"],[]))
    if g["kind"] == "招生目录":
        directions = [[r["school"],r["major"],r["values"][0]] for r in g["rows"]
                      if "major" in r and r["page"]==n]
        result.append('<details><summary>方向归属</summary>'+grid(["学院","专业","方向"],directions)+'</details>')
    return "".join(result)


def viewer(out, record, screens, warnings):
    doc = record["document"]
    i = doc["id"]
    pdf = quote(os.path.relpath(DATA/doc["raw_path"],out/"viewer").replace(os.sep,"/"),safe="/")
    pages = record["pages"]
    parts = [f'<main class="viewer"><nav><a href="../report.html">← 解析报告</a>'
             f'<a href="../report.html#review">待核清单</a><a href="../parsed/{i}.json.gz">完整结构数据</a></nav>'
             f'<h1>{escape(doc["title"])}</h1><small>文档 {i} · 共 {len(pages)} 页 · 浅橙为待核页</small><div>']
    for n in range(1,len(pages)+1):
        cls = "num warn" if warnings.get((i,n)) else "num"
        parts.append(f'<a href="#p{n}" class="{cls}">{n}</a>')
    parts.append('</div>')
    for p in pages:
        n = p["page"]
        parts.append(f'<section id="p{n}" class="chapter"><nav><a href="../report.html">← 报告</a>'
                     f'<a href="#">页码目录</a><b>文档 {i} · 第 {n} 页</b>')
        for target, name in [(n-1,"上一页"),(n+1,"下一页")]:
            if 1<=target<=len(pages):
                parts.append(f'<a href="#p{target}">{name}</a>')
        parts.append(f'<a href="{pdf}#page={n}" target="_blank">打开原始 PDF ↗</a></nav>')
        screenshot = (i,n) in screens
        if screenshot:
            parts.append('<div class="columns">'+figure(i,n,"../"))
        parts.append(f'<div class="panel"><div class="kicker">{p["category"]} · {escape(p["scope"])}</div>')
        if p["section"]:
            parts.append(f'<small>{escape(p["section"])}</small>')
        if warnings.get((i,n)):
            parts.append('<div class="mark">'+"<br>".join(escape(x) for x in warnings[i,n])+'</div>')
        for e in record["table_links"]+record["text_links"]:
            if n in (e["start"],e["end"]):
                other = e["end"] if e["start"]==n else e["start"]
                marks = "、".join(dict.fromkeys(x["reason"] for x in e.get("cells",[])))
                notes = marks or e.get("excerpt","")
                parts.append(f'<p class="example"><a href="#p{other}">对照第 {other} 页</a> · '
                             f'{e["decision"]}　{escape(notes)}</p>')
        if p["images"]:
            parts.append(f'<p class="muted">本页有 {len(p["images"])} 个图像对象。图内内容未做 OCR。</p>')
        seen = set()
        for what,k in p["order"]:
            if what=="table":
                parts.append(page_table(record,p["tables"][k-1]))
                continue
            line = p["lines"][k-1]
            block = record["paragraphs"][line["block"]-1]
            if block["id"] in seen or block["role"]=="表题" and any(t.get("caption_line")==k for t in p["tables"]):
                continue
            seen.add(block["id"])
            tag = "h3" if block["role"] in ("章节","方案标题") else "p"
            note = ' class="example"' if block["refs"][0][0]!=block["refs"][-1][0] else ""
            parts.append(f'<{tag}{note}>{escape(block["text"])}</{tag}>')
        if p["lines"]:
            parts.append('<details><summary>原始文字行与分类</summary>'+
                         grid(["行","分类","文字"],[[l["line"],l["role"],l["text"]] for l in p["lines"]])+'</details>')
        parts.append('</div>'+('</div>' if screenshot else '')+'</section>')
    (out/f"viewer/{i}.html").write_text(frame(doc["title"],"".join(parts)+"</main>","../"),encoding="utf-8")


def showcase(records):
    g = group_at(records,2314,14)
    sample = [r["values"] for r in g["rows"] if r["page"]==14][:3]
    yield 2314,14,"无表头续页 · 三门课分别对应哪个课程号？",(
        "第 13 页的表头沿用到第 14 页。类别栏跨页合为“国防教育类”，军事理论和军事技能仍分属两行。"
        "“通识模块”在页首的共享范围是推断值，已列入复核。"
        +grid(["序号","课程号","课程名","学分","开课"],[[r[2],r[3],r[4],r[5],r[-1]] for r in sample])
        +f'<a href="{link(2314,13)}">对照前页末行</a>')
    row = next(r["values"] for r in group_at(records,859,42)["rows"]
               if r["values"][1]=="专业模块" and "20.5" in r["values"])
    yield 859,42,"同页两张表 · 班型与列名能否对应？",(
        "上表按两层列名读取专业模块，下表按学期转列。第 54 页专业相同，班型不同。"
        +grid(["模块","学分","比例","理论","实践"],[[row[1],*row[3:7]]])
        +grid(["4-1","总学分","必修","建议选修"],[[name,vals["总学分"],vals["必修学分"],vals["选修（建议）学分"]]
         for name,vals in [("创新班",semester(records,42)),("卓越班",semester(records,54))]])
        +f'<a href="{link(859,54)}">对照卓越班原表</a>')
    p = records[859]["pages"][14]
    g = group_at(records,859,15)
    rows = [r["values"] for r in g["rows"] if r["page"]==15]
    yield 859,15,"表格误识别 · 还原毕业要求、观测点与支撑课程",(
        f'默认检测到 {p["before"]} 个候选片段。排除白色无描边底框后，本页恢复为一张三列表，共 {len(rows)} 条观测点。下表节选前两行。'
        +grid(g["columns"],[r[:3] for r in rows[:2]]))
    passage = next(b["text"] for b in records[2472]["paragraphs"] if "署名单位为西南石油大学，硕士研究生为第二作者" in b["text"])
    yield 2472,3,"普通正文 · 跨页校名是否接全？", (
        '第 3 页止于“西”，第 4 页从“南石油大学”接续。下方为恢复的完整分项。'
        +f'<p class="example">{escape(passage)}</p><a href="{link(2472,4)}">查看第 4 页开头</a>')
    yield 2276,14,"图片表格 · 仍需核对和转写", (
        "文档 2276（旧版本 2277）第 14 至 18 页只有嵌入图片。第一张含课程结构和学期学分表，"
        "后四张为必修、选修课程及续页。本轮登记图像位置和尺寸，未生成数值记录。<p>"
        +"　".join(f'<a href="{link(2276,p)}">第 {p} 页</a>' for p in range(15,19))+"</p>")


def summary(out, records, s, data):
    priority = sum(row[0]=="优先" for row in data["review"])
    code_count = len({(i,tid,code) for i,tid,_,_,_,code,_ in data["codes"]})
    remaining = sum(r[-1] for r in data["baseline"])
    intro = (f'共核对 {s["文件"]} 份 PDF、{s["页"]:,} 页。{s["含表格页"]} 页保留了 {s["表片段"]} 个页内表格片段，'
             f'合成 {s["逻辑表组"]} 个候选表组，其中 {s["跨页表组"]} 组跨页。另接续正文 {s["正文接续"]} 处。')
    checks = (f'旧诊断标出的 12 个片段涉及 188 行。新结果逐页核对，后续行仍带页首课程号的有 {remaining} 行。'
              f'另检出 {code_count} 组同表同号异名，按原件保留，未改课程号。')
    pending = (f'{s["待核页"]} 页共 {s["线索"]} 条线索，其中 {priority} 条优先。'
               '线索包括未接续的断点、辅助恢复的网格、同号异名、图片及异常字形，不能当作错误率。')
    result = ['<main><header class="hero"><div class="kicker">SWPU　/　数据准备实验　·　阶段 4.1</div>'
              '<h1>PDF 版面与跨页解析</h1>'
              f'<p>{intro}</p><nav><a href="#compare">原页对照</a><a href="#review">待核清单</a>'
              '<a href="#all">全部文档</a><a href="quality_report.md">文字简报</a>'
              '<a href="review.csv">导出清单 CSV</a></nav></header><div class="metrics">']
    for label,k in [("页内表格片段","表片段"),("候选表组","逻辑表组"),("表格接续处","表格接续"),("待核页","待核页")]:
        result.append(f'<div><b>{s[k]:,}</b>{label}</div>')
    result += ['</div>',f'<p>{checks}</p>', '<p class="muted">原文件的页码从 1 算起。'
               '仅恢复结构，尚未 OCR、父子分块或写入检索库。点开任一案例可查看完整表格。</p>',
               '<h2 id="compare">原页与解析结果</h2>']
    for n,(i,p,title,body) in enumerate(showcase(records)):
        expanded = " open" if not n else ""
        result.append(f'<details{expanded}><summary>0{n+1}　{title}</summary><div class="columns">'+
                      figure(i,p)+f'<div><h3>{escape(records[i]["document"]["title"])}</h3>{body}'
                      f'<p><a href="{link(i,p)}">打开逐页对照 →</a></p></div></div></details>')
    result += ['<h2 id="review">需要判断的内容</h2>',f'<p>{pending}</p>']
    for pr in ("优先","复查"):
        items = [row for row in data["review"] if row[0] == pr]
        inner = [[f'<a href="{url}">{i} · 第 {pn} 页</a>',cat,escape(loc),escape(reason)]
                 for _,i,pn,cat,loc,reason,url in items]
        result.append(f'<details><summary>{pr}　{len(items)} 条</summary>'+
                      grid(["文档与页码","对象","位置","核对内容"],inner,trusted=True)+'</details>')
    result.append('<h2 id="all">文档索引</h2><p class="muted">点击文档可逐页浏览。重点页附截图，其余页面可打开本地 PDF。</p>')
    result.append(grid(["文档","题名","页数","表组","待核页"],
                       [[i,f'<a href="{link(i,1)}">{escape(title)}</a>',pn,count,num]
                        for i,_,title,pn,count,num,*_ in data["documents"]],trusted=True))
    result.append('<small>结构核对与原件抽查不等于逐格人工校对。未调用外部接口。'
                  '　<a href="manifest.json">运行记录</a>　<a href="../../../PDF_LAYOUT.md">方法及字段说明</a></small></main>')
    (out/"report.html").write_text(frame("PDF 版面与跨页解析","".join(result)),encoding="utf-8")
    text = f"""# 第四阶段 4.1 · PDF 解析简报

[原页与恢复结果对照](report.html) · [待核清单](review.csv) · [同号异名](codes.csv) · [全部文档](documents.csv)

{intro} 本轮只恢复结构，保留 HTML 复核库，不生成检索块。

| 重点核对 | 解析结果 |
| --- | --- |
| [文档 859 第 15 页](viewer/859.html#p15) | 白色底框曾产生 17 个候选片段，现恢复为一张三列表、19 条观测点 |
| [第 42 页](viewer/859.html#p42) 与 [第 54 页](viewer/859.html#p54) | 同一专业的创新班、卓越班分开，4-1 总学分分别为 19.3、18.3 |
| [文档 2314 第 14 页](viewer/2314.html#p14) | 从第 13 页取表头。跨页的“国防教育类”连读，三门课分别保留。原件两处 2224001020 请核对 |
| [文档 2472 第 3–4 页](viewer/2472.html#p3) | 恢复跨页的“西南石油大学”，保留条目和两页原行 |
| [文档 2276 第 14–18 页](viewer/2276.html#p14) | 5 页图表待转写，另有 [2335 第 7 页](viewer/2335.html#p7) 研究图示。旧库缺页中的另外 3 页仅有页码 |

{checks} [对照明细](baseline.csv)

{pending} 设有 {len(data['cases'])} 项[样例核验](cases.csv)，本次均通过。未对图片做 OCR，未逐格人工核定所有表格。

[页级检查](pages.csv) · [表格](tables.csv) · [跨页记录](links.csv) · [图片](images.csv) · [字段与方法](../../../PDF_LAYOUT.md)
"""
    (out/"quality_report.md").write_text(text,encoding="utf-8")


def export(out, records, stats, data, screens):
    for name,columns in FIELDS.items():
        with (out/f"{name}.csv").open("w",encoding="utf-8-sig",newline="") as f:
            writer = csv.writer(f)
            writer.writerow(columns.split())
            writer.writerows(data[name])
    (out/"report.css").write_bytes(Path(__file__).with_name("report.css").read_bytes())
    warnings = defaultdict(list)
    for priority,i,p,kind,where,why,_ in data["review"]:
        warnings[i,p].append(f"{priority} · {kind} {where}　{why}")
    screens.update({(i,p) for i,p,_ in data["cases"]})
    screens.update({(859,43),(2314,13),(2314,15),(2472,4),(2250,8),(2337,5)})
    screens.update({(i,n) for i,n,*_ in data["baseline"]})
    render(out,records,screens)
    stats["截图"] = len(screens)
    (out/"viewer").mkdir()
    for record in records.values():
        viewer(out,record,screens,warnings)
    summary(out,records,stats,data)
