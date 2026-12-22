"""按物理页检查 PDF 表格顺序、首行重复和上下文归属。全程只读源库与 PDF。"""

import csv
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
TITLE = re.compile(r"(?m)^[ \t]*附表[一二三四五六七八九十0-9]+[：:]")
CODE = re.compile(r"[0-9]{10}")

# 这里的列定义同时生成中文字段说明，避免把复查线索误读成已确认的错误。
FIELDS = {
    "文档版本ID": "当前版本 versions.id。和文件页、页内表号一起确定一条记录。",
    "文档标题": "versions.title，可能覆盖多个专业或班型。",
    "原件路径": "相对项目根目录下 data/ 的路径。文件页为 PDF 阅读器显示的物理页序号。",
    "文件页": "locator.page，从 1 开始。可能与印刷页码不同。",
    "页内表号": "解析器在本页分配的 table 序号。相邻页同号不一定是同一张表。",
    "本页表数": "本页有普通表格行记录的表格片段数。",
    "行块数": "该页内表格片段保留的行块数量。",
    "第1行块ID": "locator.row 为 1 的记录。空白表示没有存下第 1 行，不能据此判定丢失数据。",
    "相同首行数": "本次审计中与此首行正文完全相同的第 1 行数量，含本身。",
    "复用首行数": "本表中以第 1 行全文和换行符开头的后续行数。正常的表头复用也会命中。",
    "跨表标题块ID": "仅在多表页检查。同一正文块有至少两行以附表编号和冒号开头，且纵向范围跨过整张页内表。命中时在同页各表重复展示。",
    "顺序待查块ID": "正文框顶端在该表全部行框之下，但正文块的 ordinal 小于该表最早的 ordinal。多栏布局应人工判读。",
    "首行编号待查数": "本表后续行中，开头复用了首行全文，首行单元格中有完整十位数字，本行单元格不含任何该首行十位编号的行数。",
    "首行编号待查块ID": "上一列涉及的所有 chunk_id。首行编号可能是课程号，也可能有其他含义。",
    "另有编号块ID": "上一列的子集。本行单元格另有独立的十位编号，优先对照 PDF 检查。",
    "全部行块ID": "按 ordinal 顺序列出本页该表的全部 chunk_id。不要用 ID 自增推断相邻关系。",
}


def _read(db):
    """普通 PDF 表格与招生目录由不同解析器产出，此处只分析 row_type=table 的表。"""
    rows, pages, tables = {}, defaultdict(list), defaultdict(list)
    sql = """
        SELECT c.id, c.version_id, c.ordinal, c.text, c.locator, v.title, v.raw_path, v.raw_sha256
        FROM documents d JOIN versions v ON v.id=d.current_version_id
        JOIN chunks c ON c.version_id=v.id
        WHERE CASE WHEN json_valid(c.locator) THEN json_extract(c.locator, '$.kind') END = 'pdf'
        ORDER BY c.version_id, c.ordinal
    """
    for item in db.execute(sql):
        row = dict(item)
        loc = row["loc"] = json.loads(row.pop("locator"))
        rows[row["id"]] = row
        page = (row["version_id"], loc.get("page"))
        if page[1] is None:
            continue
        if loc.get("row_type") == "text":
            pages[page].append(row)
        if loc.get("row_type") == "table" and loc.get("table") is not None:
            tables[page + (loc["table"],)].append(row)
    return rows, pages, tables


def _codes(row):
    return {cell["text"] for cell in row["loc"].get("cells", {}).values()
            if CODE.fullmatch(cell.get("text", ""))}


def _ids(rows):
    return "、".join(str(r["id"]) for r in rows)


def _bounds(row):
    loc = row["loc"]
    box = loc.get("bbox")
    if (loc.get("bbox_origin") == "top-left" and isinstance(box, list) and len(box) == 4
            and all(isinstance(v, (int, float)) for v in box)):
        return box[1], box[3]
    return None


def _records(pages, tables):
    # 相同页内的两个表格共享表外正文。按页计数，防止将同一标题重复计算。
    sizes = Counter(k[:2] for k in tables)
    heads = {k: next((r for r in group if r["loc"].get("row") == 1), None)
             for k, group in tables.items()}
    freq = Counter(r["text"] for r in heads.values() if r)
    limits = {}
    captions = defaultdict(dict)
    for k, group in tables.items():
        boxes = [_bounds(row) for row in group]
        if not all(boxes):
            continue
        top, bottom = min(b[0] for b in boxes), max(b[1] for b in boxes)
        limits[k] = bottom
        if sizes[k[:2]] > 1:
            for r in pages[k[:2]]:
                b = _bounds(r)
                if b and b[0] < top and b[1] > bottom and len(TITLE.findall(r["text"])) >= 2:
                    captions[k[:2]][r["id"]] = r

    for k, group in tables.items():
        page = k[:2]
        first = group[0]
        ahead = [r for r in pages[page] if k in limits and r["ordinal"] < first["ordinal"]
                 and _bounds(r) and _bounds(r)[0] > limits[k]]
        head = heads[k]
        copied, foreign, different = [], [], []
        if head:
            codes = _codes(head)
            for r in group:
                if r["loc"].get("row", 0) <= 1 or not r["text"].startswith(head["text"] + "\n"):
                    continue
                copied.append(r)
                if codes:
                    local = _codes(r)
                    if codes.isdisjoint(local):
                        foreign.append(r)
                        if local:
                            different.append(r)
        yield (
            k[0], first["title"], first["raw_path"], k[1], k[2], sizes[page], len(group),
            head["id"] if head else "", freq[head["text"]] if head else "", len(copied),
            _ids(captions[page].values()), _ids(ahead), len(foreign), _ids(foreign),
            _ids(different), _ids(group),
        )


def _export(out, records):
    with (out / "pdf_tables.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(FIELDS))
        writer.writeheader()
        writer.writerows(records)
    guide = [
        "# PDF 页内表格复查索引", "",
        "每行对应一个页内表格片段。请按文档版本和文件页回查原件。表跨多页时会有多行。",
        "空白 ID 列表示没有命中该项，多个 ID 用顿号隔开。各类线索可能重叠，不宜相加。",
        "优先筛选“首行编号待查数”大于零的记录，再筛选“跨表标题块ID”非空的记录。",
        "", "| 字段 | 含义 |", "| --- | --- |",
    ]
    guide.extend(f"| {key} | {value} |" for key, value in FIELDS.items())
    (out / "pdf_tables-help.md").write_text("\n".join(guide) + "\n", encoding="utf-8")


def _example(rows, expected, text_digest):
    """人工读过原件的个案只在 ID、原文、页码和原件仍匹配时展示。"""
    if any(i not in rows or rows[i]["loc"].get("page") != page for i, page in expected.items()):
        return None
    items = [rows[i] for i in expected]
    payload = "\0".join(r["text"] for r in items).encode("utf-8")
    if hashlib.sha256(payload).hexdigest() != text_digest or len({r["version_id"] for r in items}) != 1:
        return None
    path = (DATA / items[0]["raw_path"]).resolve()
    if not path.is_relative_to(DATA.resolve()) or not path.is_file():
        return None
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != items[0]["raw_sha256"]:
            return None
    return path


def _picture(out, source, page, area, filename, alt):
    """将 PDF 原页的局部区域原样渲染。area 用页面左上角起算的点坐标。"""
    import pypdfium2 as pdfium

    left, top, right, bottom = area
    with pdfium.PdfDocument(source) as doc:
        pdf_page = doc[page - 1]
        try:
            w, h = pdf_page.get_size()
            bitmap = pdf_page.render(scale=2, crop=(left, h - bottom, w - right, top))
            try:
                bitmap.to_pil().save(out / filename)
            finally:
                bitmap.close()
        finally:
            pdf_page.close()
    return f"![{alt}]({filename})"


def _link(source, out, page):
    try:
        path = Path(os.path.relpath(source, out)).as_posix()
    except ValueError:  # Windows 上报告与原件位于不同盘符。
        path = source.as_uri()
    return path + f"#page={page}"


def _cases(rows, out, records):
    expected = {i: 42 for i in (27053, 27054, 27055, 27065, 27075, 27076, 27079)}
    expected.update({i: 54 for i in (27321, 27333, 27344, 27347)})
    path = _example(rows, expected, "99ec09f5d6867a517cb72fca6203bfe7e10421209449c3d7bc697e85c97a981f")
    if path:
        image = _picture(out, path, 42, (56, 631, 538, 770), "pdf_semesters.png",
                         "创新班原表，4-1 列总学分 19.3，选修建议 14.5")
        matches = [r for r in rows.values() if r["text"] == rows[27075]["text"]]
        scope = rows[27065]["loc"].get("college_scope", {})
        programs = "、".join(scope.get("programs") or [])
        note = f"该行的 `college_scope.programs` 记为“{programs}”，与表题不符。直接拼接这个字段也会引入错误。" if programs and "材料成型及控制工程" not in programs else ""
        yield f"""### 同一份培养方案中，哪个班的大四上学期要修 19.3 学分？

对照《2023级专业人才培养方案》[文件第 42 页]({_link(path, out, 42)})与[第 54 页]({_link(path, out, 54)})，这两页分别属于材料成型及控制工程专业创新班和卓越班。两页都有附表一、附表二。下图截自第 42 页附表二。

{image}

| 文件页与班型 | 表题所在块 | 总学分所在块 | 4-1 总学分 | 选修建议所在块 | 4-1 建议选修 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 42 · 创新班 | 27053 | 27076 | 19.3 | 27079 | 14.5 |
| 54 · 卓越班 | 27321 | 27344 | 18.3 | 27347 | 13.5 |

- **27075 只有表头。** 原文为“{' '.join(rows[27075]['text'].split())}”。这段文字在 {len({r['version_id'] for r in matches})} 份 PDF 中出现 {len(matches)} 次。年级、班型与数值均无法从这条记录单独得出。
- **27065 有数值，缺少对应列名和班型。** 第 42 页附表一的两层表头分别落在 27054、27055。27065 仅继承第一层，末尾的 `20.5 / 12.09% / 17 / 3.5` 依次对应学分、比例、理论学分、实践学分。卓越班的 27333 和它全文相同。{note}
- **相邻块也未必含正确标题。** 27053 同时收录两张表的标题。第二张表的首行 27075 紧邻第一张表的合计行 27074。按相邻位置补一行会越过表界，仍拿不到班型。"""

    expected = {68016: 13, 68017: 14, 68018: 14, 68019: 14, 68042: 14}
    path = _example(rows, expected, "a986447e690996a7a6db013b53a237ab233963819822daef7ef72c01b5f61fc3")
    sample = next((r for r in records if r["第1行块ID"] == 68017), None)
    if path and sample and sample["首行编号待查数"] == 25:
        image = _picture(out, path, 14, (74, 65, 528, 187), "pdf_continuation.png",
                         "续表原件第 15 至 17 行，军事技能、人工智能基础 I 和 Python 程序设计各占一行")
        yield f"""### “军事技能”为什么出现在 Python 课程前面？

《建筑环境与能源应用工程专业人才培养方案（2023版 2025级）》[第 13 页]({_link(path, out, 13)})的必修课程表列到第 14 门课。[第 14 页]({_link(path, out, 14)})从第 15 门课继续，页首没有重复列名。

{image}

源表中军事技能、人工智能基础 I 和 Python 程序设计各占一行。对照数据库可看到以下差异，原文换行已用空格表示。

| chunk_id | 本行课程 | 入库正文 |
| ---: | --- | --- |
| 68017 | 军事技能 | {' '.join(rows[68017]['text'].split())} |
| 68018 | 人工智能基础 I | {' '.join(rows[68018]['text'].split())} |
| 68019 | Python 程序设计 | {' '.join(rows[68019]['text'].split())} |

**该页后面 25 行都多出了军事技能及课程号 2224001020。** [通用 PDF 解析器](../../../swpurag/pdf_text.py)将页内第一行拼到后续各行。这里第一行恰好是一门课，按课程号检索时就可能把其他课程带入候选。复查时可在 `locator.cells` 中核对本行真正的课程号。"""


def analyze(db, out):
    """生成普通 PDF 表格复查明细，并返回可并入总报告的 Markdown。"""
    out = Path(out)
    rows, pages, tables = _read(db)
    records = [dict(zip(FIELDS, record, strict=True)) for record in _records(pages, tables)]
    _export(out, records)

    def page_count(field):
        return len({(r["文档版本ID"], r["文件页"]) for r in records if r[field]})

    heads = [r for r in records if r["第1行块ID"]]
    subsequent = sum(r["行块数"] - 1 for r in heads)
    copied = sum(r["复用首行数"] for r in heads)
    suspect = [r for r in records if r["首行编号待查数"]]
    other_codes = sum(len(r["另有编号块ID"].split("、")) for r in suspect if r["另有编号块ID"])
    multiple = sum(n > 1 for n in Counter(k[:2] for k in tables).values())
    section = f"""## 3. PDF 表格中的表头、班型和跨页课程

本节只统计 `locator.row_type = table` 的普通 PDF 表格。每个文档版本、文件页和页内表号组成一个**页内表格片段**。跨页长表会产生多个片段。招生目录的专业方向记录另有解析逻辑，不计入表内。页码一律从 PDF 文件的第 1 页起算。

| 观察项 | 统计结果 | 如何解读 |
| --- | --- | --- |
| 分析范围 | {len({k[0] for k in tables}):,} 份文档，{page_count('本页表数'):,} 页，{len(records):,} 个片段，{sum(map(len, tables.values())):,} 个行块 | 仅统计有普通表格行记录的页面 |
| 单独存下的第 1 行 | {len(heads):,} 条，其中 {sum(r['相同首行数'] > 1 for r in heads):,} 条与其他片段的首行全文相同 | 首行可能是列名、数据或合并单元格，不应一律删除 |
| 首行正文作为后续行前缀 | {copied:,} / {subsequent:,} 行 | 分母只含第 1 行可查的片段。正常表头复用有助于解释列值 |
| 附表标题合并 | {multiple:,} 个多表页中，{page_count('跨表标题块ID'):,} 页命中 | 同一块中至少两行以附表编号和冒号开头，且文本框纵向跨过一张表 |
| 页内顺序待查 | {page_count('顺序待查块ID'):,} 页 | 正文框完全在表格下方，入库顺序却早于该表。多栏排版需核对 |
| 首行十位编号出现在其他行前缀 | {len(suspect):,} 个片段，{sum(r['首行编号待查数'] for r in suspect):,} 行 | 这些行自身的单元格没有该编号，其中 {other_codes:,} 行另有十位编号 |

后三项是可能重叠的复查线索，不能相加作为错误总数。可在[逐表索引](pdf_tables.csv)按“首行编号待查数”降序筛选，或用“跨表标题块ID”定位合并的表题。[字段说明](pdf_tables-help.md)列出每项判定条件。"""
    return "\n\n".join([section, *_cases(rows, out, records)]) + "\n"
