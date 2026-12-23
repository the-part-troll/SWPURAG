"""2276 的四份图片附表。保留工作表原件，按原页修复识别时偏移的单元格。"""

from decimal import Decimal
import re
from string import ascii_uppercase
from xml.etree import ElementTree
from zipfile import ZipFile

from ..pdf_layout.tables import materialize, semesters
from ..source import HERE, digest, require


FOLDER = HERE / "supplements" / "pdf" / "2276"
# 表名、宽度、末条数据所在 Excel 行（含合计）、原件摘要。按文件物理页分段。
BOOKS = {
    "一": ("课程结构体系及学分要求", 7, 17, [(14, 3, 17)],
          "8ba3a508fac5664bb75dced0d51e63acf3e5a6c542be795b0e19c48d0b92e261"),
    "二": ("学期学分", 11, 7, [(14, 3, 7)],
          "04766c98cf6eb9d0d56f95bead6cb2a11cd553451960c89bec0c576d8f9ace29"),
    "三": ("课程设置", 25, 44, [(15, 3, 23), (16, 24, 44)],
          "092948ecaf12f92a591d700c9782f02ad2d50baa521740cbcfc3b5e435e610ab"),
    "四": ("课程设置", 24, 48, [(17, 3, 27), (18, 28, 48)],
          "0deb9d84d11e1b8c58fc5b9a5efe371f520f7d0c35cb8cee3cc810c206683f57"),
}


def inputs():
    files = {}
    for key, spec in BOOKS.items():
        paths = list(FOLDER.glob(f"附表{key}：新能源材料与器件专业*.xlsx"))
        require(len(paths) == 1 and digest(paths[0]) == spec[-1], f"文档 2276 附表{key}缺失或已变更")
        files[key] = paths[0]
    return files


def read_sheet(path):
    """四份附件均为 A–Y 范围内的单工作表。只读字面值，拒绝公式和未核实的合并区。"""
    def text(node):
        return "".join(t.text or "" for t in node.iterfind(".//{*}t")).strip()

    with ZipFile(path) as archive:
        def xml(name):
            return ElementTree.fromstring(archive.read(f"xl/{name}.xml"))

        sheet, = xml("workbook").findall(".//{*}sheet")
        shared = ([text(n) for n in xml("sharedStrings")]
                  if "xl/sharedStrings.xml" in archive.namelist() else [])
        page = xml("worksheets/sheet1")
        data = {}
        for c in page.iterfind(".//{*}c"):
            addr = c.get("r")
            require(c.find("{*}f") is None and re.fullmatch(r"[A-Y]\d+", addr), f"未核验的单元格 {addr}")
            s = c.findtext("{*}v", "")
            if c.get("t") == "s":
                s = shared[int(s)]
            elif c.get("t") == "inlineStr":
                s = text(c)
            if s.strip():
                data.setdefault(int(addr[1:]), {})[addr[0]] = s.strip()
        for c in page.iterfind(".//{*}mergeCell"):
            require(re.fullmatch(r"A(\d+):[A-Y]\1", c.get("ref")), "附件合并区域变动")
        require(data[1]["A"] == path.stem, "附件标题不一致")
        return sheet.get("name"), data


# 表三、四的序号从 1 起。按原页表头核对 M–T 八个学期。0 代表多学期或未逐学期列值。
TERMS = {
    "三": [1, 2, 5, 4, 0, 1, 1, 1, 1, 2, 8, 1, 1, 2, 1, 2, 1, 2, 1, 2, 2,
          3, 3, 4, 4, 6, 1, 3, 5, 3, 4, 5, 5, 6, 6, 5, 4, 3, 6, 7, 8],
    "四": [2, 2] + [0]*12 + [4, 5, 6, 6, 6, 6, 7, 6, 5, 5, 5,
          5, 6, 3, 4, 2, 3, 4, 1, 6, 6, 4, 4, 7, 7, 4, 7, 7, 7, 7, 0],
}
# 原件的纵向合并格。修读要求是组内共用的值，不能逐门累加。末尾的 X 是备注。
SPANS = {
    "三": [("U", 6, 9, "4")],
    "四": [("U", 1, 4, "8"), ("U", 7, 14, "8"), ("U", 15, 16, "2"),
          ("U", 17, 19, "4"), ("U", 20, 22, "1.5"), ("U", 23, 25, "3"),
          ("U", 26, 33, "13.5"), ("U", 34, 39, "8.5"),
          ("X", 17, 19, "三选二"), ("X", 20, 22, "三选一"), ("X", 23, 25, "三选二")],
}


def courses(key, data, edits):
    """校正 PDF 中能逐格确认的列。课程号、课名、学分和总计行保留附件字面值。"""
    required = key == "三"
    require("".join(data[2][c] for c in "MNOPQRST") == "一二三四五六七八", "学期列位置不符")
    remarks = {n: r.get("X", "") for n, r in data.items()}
    for n, term in enumerate(TERMS[key], 1):
        row = data[n+2]
        require(row["C"] == str(n) and row["E"], f"附表{key}序号异常 {n}")
        old = row.copy()
        # Excel 偏移区从第 K 列或更右侧开始。只在指定的原页范围重建这些列。
        if required:
            for col in "LMNOPQRSTUVWX":
                row.pop(col, None)
            if n in (1, 2, 3, 4, 6, 10, 14, 15, 26):
                row["L"] = row.pop("K")           # 实践
            if n in (39, 40):
                row["J"] = row.pop("K")           # 实验
            if n == 5:
                row.update(dict(zip("MNOPQRST", ["0.3", "0.2"] * 4)))
            if n == 11:
                row.update(dict.fromkeys("MNOPQRS", "——"))
            row["U"] = row["G"]
            if 28 <= n <= 35:
                row.update(V="●", W="◎")
            if n == 34:
                row["X"] = "△"
        else:
            for col in "MNOPQRSTU":
                row.pop(col, None)
            if n == 1:
                row["L"] = row.pop("K")
            if n == 30:
                row["K"] = row.pop("J")
            if n in (5, 6, 40, 41, 42, 43, 44, 45):
                row["U"] = {5: "2", 44: "2", 45: "2"}.get(n, "1")
            if 41 <= n <= 43:
                row.pop("V", None)
                row.update(dict.fromkeys("NOPQR", "——"))
            # 第 17 页后三条备注分别对齐法律、管理、数学与自然科学类课组。
            if n in (11, 12, 13, 14):
                row.pop("X", None)
                if n > 11:
                    row["X"] = remarks[n+1]
        if term:
            row["MNOPQRST"[term-1]] = row["G"]
        for col, first, last, value in SPANS[key]:
            if first <= n <= last:
                row[col] = value
        page = next(p for p, a, b in BOOKS[key][3] if a <= n+2 <= b)
        for col in sorted(set(old) | set(row)):
            if old.get(col) != row.get(col):
                edits.append((page, key, n, row["E"], f"{col}{n+2}", data[2][col],
                              old.get(col, ""), row.get(col, "")))


def check_totals(sheets):
    """用附表二独立核对附表三，四种外语仅计同一合并要求一次。选修按原表保留。"""
    a, b, c, d = sheets.values()
    require(a[17]["C"] == b[4]["K"] == "170" and c[44]["U"] == b[5]["K"] == "110.5"
            and d[48]["U"] == b[7]["K"] == "59.5", "学分合计异常")
    for col, term in zip("CDEFGHIJ", "MNOPQRST"):
        values = [c[n+2].get(term, "") for n in range(1, 42) if n not in (7, 8, 9)]
        total = sum(Decimal(v) for v in values if v and v != "——")
        require(total == Decimal(b[5][col]) == Decimal(c[44][term]), f"必修学分未对齐 {term}")
        require(total+Decimal(b[7][col]) == Decimal(b[4][col]), f"学期合计异常 {term}")


def add_annexes(record, files, edits):
    """以工作表行列为坐标，绝不把 Excel 的列号当成 PDF 点坐标。"""
    pages = record["pages"]
    sheets = {}
    for key, path in files.items():
        kind, width, last, fragments, sha = BOOKS[key]
        sheet, data = read_sheet(path)
        sheets[key] = data
        if key in TERMS:
            courses(key, data, edits)
        letters = ascii_uppercase[:width]
        columns = [data[2][c] for c in letters]
        if key in TERMS:
            columns[7:12] = [f"学时 / {s}" for s in columns[7:12]]
            columns[12:20] = [f"开课学期 / {s}" for s in columns[12:20]]
        source = dict(file=path.relative_to(HERE).as_posix(), sha256=sha, sheet=sheet)
        xs = list(range(width+1))
        group = dict(id=len(record["tables"])+1, title=data[1]["A"], source=source,
                     scope=pages[13]["scope"], section=pages[13]["section"], known=True,
                     kind="课程结构" if key == "一" else kind, xs=xs, columns=columns,
                     fragments=[], rows=[], notes=[])
        record["tables"].append(group)
        for pn, start, end in fragments:
            p = pages[pn-1]
            idx = len(p["tables"])+1
            sheet_rows = [2, *range(start, end+1)]
            cells = []
            for r, n in enumerate(sheet_rows):
                for j, col in enumerate(letters):
                    span = next(((a+2, b+2) for k, a, b, _ in SPANS.get(key, [])
                                 if col == k and a+2 <= n <= b+2), (n, n))
                    if span[0] == n:
                        cells.append([r, j, r + span[1]-n + 1, j+1, data[n].get(col, "")])
            t = dict(page=pn, index=idx, logical_id=group["id"], scope=p["scope"], section=p["section"],
                     coordinate_space="worksheet", source=source, sheet_rows=sheet_rows,
                     xs=xs, ys=list(range(len(sheet_rows)+1)), box=[0, 0, width, len(sheet_rows)],
                     cells=cells, header_rows=1, own_columns=columns, caption=group["title"],
                     gaps=0, overlaps=0, edges=xs, issues=[], notes=[], opened=[], above=False, below=False)
            p["tables"].append(t)
            p["order"].append(["table", idx])
            p.update(category="含表格", issues=[], images=[])
            for row in materialize(t, columns):
                row["sheet_row"] = sheet_rows[row["row"]-1]
                group["rows"].append(row)
            group["fragments"].append([pn, idx])
            if start != 3:
                record["table_links"].append(dict(start=pn-1, end=pn, linked=True, table=group["id"],
                                                  decision="同一附表，核对续页首尾序号", cells=[]))
            if end == last:
                for n in sorted(k for k in data if k > last):
                    note = dict(page=pn, sheet_row=n, text=data[n]["A"])
                    group["notes"].append(note)
                    t["notes"].append(note)
        if key == "二":
            group["terms"] = semesters(group)
    check_totals(sheets)
