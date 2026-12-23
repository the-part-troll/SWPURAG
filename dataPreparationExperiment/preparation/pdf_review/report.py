"""生成复核结果和可离线核查的原页对照。4.1 的相对路径仅用于原件证据。"""

import csv
from html import escape
import os
from pathlib import Path

import pypdfium2

from ..source import DATA, require
from .revise import INTRO, SLANTED


PENDING = []
CONFIRMED = [
    (2481, "10–11", "《研究与发展管理》的期刊等级",
     "第 10 页末行左格空白，第 11 页从 B 级开始。", "按人工结论填写逻辑行。", "确认归入 B 级。"),
    (2314, "10", "2025 级课程体系架构图",
     "与 2319 一致，仅保留课程表及教学安排文字。", "", "删除图及两处图题。"),
]


def disposition(i, page, what, d):
    if i in INTRO:
        return "按范围排除", f"只留首页“{INTRO[i]}”之前的团队介绍及成员文字"
    if what == "同号异名":
        return "保留原文", "逐行核对原页、表号、行号、课程号和名称，不按号码去重"
    if what == "版面":
        return "去除字形", "仅去掉首页异常占位字符，保留紧随其后的培养方案标题"
    if what == "图片":
        if i == 2276:
            return "已补表", "、".join(t["caption"].split("：")[0] for t in d["pages"][page-1]["tables"])
        if i == 2319:
            return "去图", "去掉彩色架构图及图题，原页课程表和表注保留"
        if i == 2503:
            return "保留文字", "不引入截图，保留通知和网页端、移动端的步骤"
        require((i, page) == (2314, 10), "未识别的图像")
        return "去图", "删除 2025 级架构图及图题，保留课程设置表"
    if what == "正文":
        if i == 1957:
            return "转回表格", "9、10 页是同一必修表，非两段正文"
        if i == 191:
            return "接续", "圈号归位，跨页接回“美国研究生入学考试”"
        if i == 2485:
            return "接续", "将定稿检测后的括号时限接回同一句"
        link, = [e for e in d["text_links"] if e["end"] == page and not e["linked"]]
        return "独立段落", link["excerpt"]
    require(what == "表格", f"未知线索 {what}")
    detail = {
        859: "补齐备注格，收回“无损检测大赛”文字",
        190: "闭合共享格，085412 与上页共用加试科目，下一行单列",
        2271: "保留工作事项分组及跨页材料的原行引用",
        2276: "恢复支撑矩阵边线，未印权重的空格保持空白",
        2314: "接续国防教育类、专业模块和专业基础课，保留各门课独立编号",
        2324: "课程模块占两列，按原表序号对齐其余列，接续专业模块",
        2327: "课程模块占两列，按原表序号对齐其余列，接续专业模块",
        2337: "核对成果序号、类别、断开的分值和单位，保留引用",
        2469: "续页首格沿用专业选修课，仅作用于该格覆盖范围",
        2473: "保留合并的备注列，按相邻分类和同版课程旁证补齐知识产权类别",
        2481: "第 11 页表框闭合，上一页末行《研究与发展管理》按人工确认列入 B 级",
    }
    return "网格已核验", detail[i]


def decisions(rows, records):
    result = []
    for no, row in enumerate(rows, 1):
        level, did, pn, what, loc, reason, url = row.values()
        i, p = int(did), int(pn)
        action, note = disposition(i, p, what, records[i])
        result.append((no, level, i, p, what, loc, reason, action, note, url))
    require(len(result) == 108 and len({r[2:4] for r in result}) == 99, "未覆盖 4.1 全部线索")
    return result


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields.split())
        writer.writerows(rows)


def local(path, folder):
    return Path(os.path.relpath(path, folder)).as_posix()


def preview(folder, base, records, i, page):
    """复用已有截图，仅为新增的审核页渲染本地预览。"""
    key = f"{i}-{page}.png"
    src = base / "previews" / key
    if not src.exists():
        src = folder / "previews" / key
        if not src.exists():
            src.parent.mkdir(exist_ok=True)
            with pypdfium2.PdfDocument(DATA / records[i]["document"]["raw_path"]) as pdf:
                pg = pdf[page-1]
                bitmap = pg.render(scale=2.4)
                bitmap.to_pil().save(src)
                bitmap.close()
                pg.close()
    return local(src, folder)


def detail(folder, records, i, pn, box):
    """直接从 PDF 按点坐标渲染审核区域。用户点局部图仍可看整页。"""
    path = folder / "previews" / f"{i}-{pn}-detail.png"
    path.parent.mkdir(exist_ok=True)
    x0, y0, x1, y1 = box
    with pypdfium2.PdfDocument(DATA / records[i]["document"]["raw_path"]) as pdf:
        pg = pdf[pn-1]
        w, h = pg.get_size()
        bitmap = pg.render(scale=3, crop=(x0, h-y1, w-x1, y0))
        bitmap.to_pil().save(path)
        bitmap.close()
        pg.close()
    return local(path, folder)


def table(headings, rows):
    def cells(tag, row):
        return "<tr>"+"".join(f"<{tag}>{escape(str(s))}</{tag}>" for s in row)+"</tr>"
    return ('<div class="scroll"><table><thead>'+cells("th", headings)+"</thead><tbody>"
            +"".join(cells("td", row) for row in rows)+"</tbody></table></div>")


def html_report(folder, base, records, metrics):
    def picture(i, pn):
        href = preview(folder, base, records, i, pn)
        boxes = {(2314, 10): (68, 114, 758, 500), (2481, 10): (78, 596, 518, 762),
                 (2481, 11): (78, 68, 518, 408)}
        box = boxes.get((i, pn))
        src = detail(folder, records, i, pn, box) if box else href
        return (f'<a href="{href}" target="_blank"><img src="{src}" loading="lazy" '
                f'alt="文档 {i} 第 {pn} 页">第 {pn} 页原图 ↗</a>')

    out = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>PDF 复核 · 阶段 4.2</title>
<style>
*{box-sizing:border-box}body{background:#f3f6f8;color:#1c3345;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;margin:0}
main{max-width:1280px;margin:auto;padding:3vw}h1,h2,h3,p{margin:.4em 0}h1{line-height:1.3}
small,summary{color:#006b65;font-weight:650}a{color:#006b65;text-underline-offset:3px}
nav{margin:1.5em 0;display:flex;gap:1.4em;flex-wrap:wrap}article,details{background:#fff;border:1px solid #d6e0e5;
padding:1.2rem;margin:1em 0;border-radius:12px}article{border-left:5px solid #b76b27}
summary{cursor:pointer}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:1.5em}
section a{display:block;text-align:center}img{width:100%;max-height:410px;object-fit:contain;display:block;margin:.8em auto}
#case1 section{align-items:start}#case1 img{max-height:none}
.scroll{max-height:66vh;overflow:auto;margin:1em 0}table{border-collapse:separate;border-spacing:0;
font:14px/1.5 system-ui,"Microsoft YaHei",sans-serif;white-space:nowrap;min-width:100%}
td,th{text-align:left;border:1px solid #e5ebef;padding:.45em .7em;white-space:normal;min-width:4em;max-width:24em;width:max-content}
th{position:sticky;top:0;background:#234858;color:white;z-index:1}td{min-width:max-content}
td:first-child{position:sticky;left:0;background:#ecf6f4}tr:nth-child(even){background:#f4f7fa}
td:nth-child(5),td:nth-child(6){min-width:10em}td:nth-child(2){min-width:6em}
</style><main><small>西南石油大学 · 数据准备实验 / 4.2</small><h1>PDF 复核结果</h1>""",
           f'<p>120 份原件 · 1,089 页 · {metrics["逻辑表组"]} 张逻辑表。原清单 108 条及新增的期刊等级问题均已处理。</p>',
           '<nav><a href="#confirmed">补充确认 2 项</a><a href="#annex">补充附表</a>'
           '<a href="#details">其他修订</a><a href="reviewed.csv">全部 108 条记录</a>'
           '<a href="2276_changes.csv">附表逐格差异</a></nav><h2 id="confirmed">补充确认</h2>']
    for n, (i, pages, title, text, state, prompt) in enumerate(CONFIRMED, 1):
        out.append(f'<article id="case{n}"><small>0{n}　文档 {i} · 第 {pages} 页</small>'
                   f'<h3>{title}</h3><p>{text}{state}</p><strong>{prompt}</strong><section>')
        if i != 2314:
            out.extend(picture(i, int(pn)) for pn in pages.split("–"))
        out.append("</section></article>")
    out.append('<h2 id="annex">2276 · 新能源材料与器件专业（复合型）</h2>'
               '<p>第 14 页有两张表。第 15–16 页和第 17–18 页各续成一张表。点原图可放大，表格可横向滚动。'
               '同组修读要求会在各行展开，不能重复相加。空白和横线均按原页保留。</p>')
    for g in records[2276]["tables"][1:]:
        out.append(f'<details><summary>{g["title"]}　·　{len(g["rows"])} 行（含合计）</summary><section>')
        out.extend(picture(2276, p) for p, _ in g["fragments"])
        out.append("</section>")
        out.append(table(["页 / Excel 行", *g["columns"]],
                         [[f'{r["page"]} / {r["sheet_row"]}', *r["values"]] for r in g["rows"]]))
        out.extend(f'<p>{escape(note["text"])}</p>' for note in g["notes"])
        out.append("</details>")
    out.append('<h2 id="details">其他修订</h2><details><summary>四份团队介绍 · 保留文字</summary>')
    for i in INTRO:
        out.append(f"<h3>{i}　{escape(records[i]['document']['title'])}</h3>")
        out.extend(f'<p>{escape(b["text"])}</p>' for b in records[i]["paragraphs"])
    out.append("</details>")
    for i, pn, note in [(859, 57, "备注回归原格"), (190, 7, "跨页共享加试科目"),
                        *((i, p, "重新恢复课程表") for i, ns in SLANTED.items() for p in ns),
                        (2337, 10, "类别、计分单位及备注公式")]:
        g = records[i]["tables"][records[i]["pages"][pn-1]["tables"][0]["logical_id"]-1]
        out.append(f'<details><summary>{i} · 第 {pn} 页　{note}</summary><section>{picture(i, pn)}</section>')
        rr = [r["values"] for r in g["rows"] if r["page"] == pn or r.get("continued_at", [0])[0] == pn]
        out.append(table(g["columns"], rr))
        out.append("</details>")
    out.append('<details><summary>2503 · 注册与认证步骤</summary>')
    out.extend(f'<p>{escape(b["text"])}</p>' for b in records[2503]["paragraphs"]
               if b["section"] == "五、注册与认证办法")
    out.append('</details><p>本轮仅复核 PDF 结构。原图来自本地归档，内容以原件为准。未生成检索块。</p></main></html>')
    (folder / "report.html").write_text("\n".join(out), encoding="utf-8")


def export(folder, base, records, decisions_list, edits, metrics):
    write_csv(folder / "reviewed.csv", "原序号 优先级 文档ID 文件页 对象 位置 原线索 处理 依据或说明 原对照页",
              [(*r[:-1], local(base / r[-1], folder)) for r in decisions_list])
    write_csv(folder / "review.csv", "文档ID 文件页 对象 原因 当前处理 需确认", PENDING)
    write_csv(folder / "2276_changes.csv", "文件页 附表 课程序号 课程名 工作表地址 原列名 附件值 复核值", edits)
    html_report(folder, base, records, metrics)
    write_csv(folder / "confirmed.csv", "文档ID 文件页 对象 原因 处理 结论", CONFIRMED)
    n = len({(r[0], r[2]) for r in edits})
    summary = f"""# 阶段 4.2 · PDF 复核简报

[原页与处理结果](report.html) · [补充确认](confirmed.csv) · [原 108 条逐项处理记录](reviewed.csv)

120 份 PDF、1,089 页均完成结构检查，原清单 99 页的 108 条线索全部处理。2314 的架构图及图题按确认删除。2481 的《研究与发展管理》按确认归入 B 级，原件空格不变。

| 对象 | 结果 |
| --- | --- |
| 课程号 | 4 个同号异名的号码涉及 6 个表组、12 行。逐行比对 4.1 的表号、页码、行号、号码和名称，全部一致 |
| 研究团队 | 2333–2336 均以首页第一个研究方向为截止位置，保留之前的文字及成员，不采集配图。删除后文中的 10 个伪表片段 |
| 异常字形及图片 | 2321、2322、2325、2326 只删首页异常占位符。2319 删除指定图和图题，保留同页的课程及其说明。2503 保留通知和操作步骤，去掉截图 |
| 表格 | 复查 21 个补线页。859 第 57 页闭合末列，原本独立的“无损检测大赛”归入“无损检测”备注。全量 {metrics["表片段"]} 个表片段无网格缺口或重叠，组成 {metrics["逻辑表组"]} 张逻辑表，其中 {metrics["跨页表组"]} 张跨页 |
| 正文断点 | 原 44 处中 10 处随团队后文排除，1 处恢复为表格。191、2485 各接回一句，其余 31 处按标题、条目或落款等保留边界 |
| 跨页字段 | 190 的加试科目、2314 等的课程模块和 2337 的成果类别按原格衔接。2337 第 10、14 页备注公式按原图转写。2473 的“知识产权”类别依据相邻分组和同版同代码课程补齐，未套用其他文件的学期或备注 |

## 2276 的五页附表

[查看四张附表](report.html#annex) · [逐格差异](2276_changes.csv)

第 14 页同时包含学分结构与学期分配。第 15–16 页为 41 条必修记录，第 17–18 页为 45 条选修记录，含课组和跨学科项目，不含末尾合计。保留四份 Excel 原件和六条表注。按 PDF 核对后，{n} 条记录有 {len(edits)} 个单元格差异，包含移列时的一增一减、补录横线和展开共享要求，不能当作识别错误数。

必修课按外语共享组只计一次，八个学期逐项与附表二及附表三合计相符。必修 110.5 学分、建议选修 59.5 学分，总计 170 学分。选修课存在组内选读要求，未将全部可选课程的学分当成毕业要求。

## 额外发现

1956 第 11 页、1957 第 9–10 页、1959 第 11、13 页的表线有极小倾斜。重读这五页后，原先混在正文中的课程回到了网格。1959 第 13 页原表连续两个序号 42，课程号不同，原样保留。合并“课程号”和“课程名”的“跨学科选修课程”只写入名称列。

阶段 4.1、PDF 原件及现有数据库均未改动。以上统计验证的是表格覆盖、原行引用和指定案例，不能证明每个单元格均无识别误差。正文和逻辑表保存在 [parsed](parsed/)，暂未进行 PDF 父子分块或向量化。
"""
    (folder / "quality_report.md").write_text(summary, encoding="utf-8")
