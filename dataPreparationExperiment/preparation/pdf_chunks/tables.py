"""按表格语义组织子块。始终读取 4.2 的逻辑值，物理格只提供跨度和证据。"""

from itertools import groupby
import re

from ..pdf_layout.tables import compact
from ..chunking import tokens, search_text, SOFT
from ..source import require
from .model import Unit, context, fields


def cell(book, r, j):
    idx = r["origins"].get(str(j))
    if idx is not None:
        return book.record["pages"][r["page"]-1]["tables"][r["table"]-1]["cells"][idx]
    return None


def spans(book, r, j):
    c = cell(book, r, j)
    return bool(c and c[2] - c[0] > 1)


def group_title(book, g):
    name = g["title"]
    section = g["section"]
    if g["kind"] == "招生目录":
        # 目录的总说明作为独立证据，附到每行容易占满检索预算。
        name = ""
    elif g["kind"] in ("课程设置", "课程结构", "学期学分"):
        if not name:
            name = g["rows"][0]["values"][0]+"课程设置表"
        if "方案使用" in section or "课程设置" in section:
            section = ""
    elif g["kind"] == "毕业要求" and not name:
        name = "毕业要求与观测点"
    elif "期刊等级" in g["columns"]:
        name, section = "研究生学位授予学术成果中文期刊分级标准", ""
    elif book.did == 2481 and g["id"] == 3:
        name, section = "研究生学位授予成果外文期刊分级标准", ""
    elif "成果认定" == g["kind"]:
        name, section = name or "成果分类分项计分表", ""
    elif not name and g["kind"] == "办事安排":
        name = "工作安排"
    caption = book.captions.get(g["id"], "")
    if caption and (name == "工作安排" or compact(name) in compact(caption)):
        name = ""
    return book.prefix(g["scope"], section, caption, name)


def tasks(book, g, prefix):
    """答辩工作表多行共用同一事项。共用的办理说明只索引一次，材料按原序列出。"""
    cols = g["columns"]
    for number, group in groupby(enumerate(g["rows"], 1), lambda pair: pair[1]["values"][0]):
        batch = [(n, r["values"]) for n, r in group]
        first = batch[0][1]
        require(all(v[:4] == first[:4] for _, v in batch), "答辩工作安排有不同版本")
        heading = context(prefix, first[1])
        book.add_row("pdf_schedule", heading, fields(zip(cols[:4], first[:4])),
                     [(g["id"], n) for n, _ in batch], number, part="办理事项")
        refs, materials = [], []
        for n, v in batch:
            if not v[-1]:
                continue
            trial = cols[-1]+"：\n"+"\n".join(materials+[v[-1]])
            if materials and tokens(search_text(heading, trial)) > SOFT:
                book.add_row("pdf_schedule", heading, cols[-1]+"：\n"+"\n".join(materials),
                             refs, number, part="递交材料")
                materials, refs = [], []
            materials.append(v[-1])
            refs.append((g["id"], n))
        if materials:
            book.add_row("pdf_schedule", heading, cols[-1]+"：\n"+"\n".join(materials),
                         refs, number, part="递交材料")


def terms(book, g, prefix):
    # 两份表把“总周数”排在表头第二层。与普通的 4-1、4-2 形式同样按列取值。
    refs = [(g["id"], k) for k in range(1, len(g["rows"])+1)]
    require(len(g["columns"]) == 11, "学期列数变化")
    for j, name in enumerate(g["columns"][2:], 2):
        term, _, weeks = name.partition(" / ")
        pairs = [("学期", term), ("总周数", weeks)]
        for r in g["rows"]:
            v = r["values"]
            pairs.append((compact(v[0]+v[1]), v[j]))
        book.add_row("pdf_semester", prefix, fields(pairs), refs, column=j+1, term=term)


def graduation(book, tables, prefix):
    """纵向合并的同一观测点聚合所有支撑课。跨页自由文本只接回紧邻的同一编号。"""
    requirements, points = {}, []
    current = None
    for g in tables:
        for n, r in enumerate(g["rows"], 1):
            req, point, *subjects = r["values"]
            ref = (g["id"], n)
            if req and (m := re.match(r"^(\d+)", req)):
                current = m[1]
                requirements.setdefault(current, [req, [ref]])
            elif req and not requirements[current][0].endswith(req):
                requirements[current][0] += req
                requirements[current][1].append(ref)
            require(current is not None, "缺少上文毕业要求")
            if point and re.match(r"^\d+[.．、]", point):
                if not points or (points[-1]["text"], points[-1]["req"]) != (point, current):
                    points.append(dict(req=current, text=point, refs=[], courses=[]))
            elif point and not points[-1]["text"].endswith(point):
                points[-1]["text"] += point
            require(points and points[-1]["req"] == current, f"{book.did} 观测点断句待核 {ref}")
            entry = points[-1]
            entry["refs"].append(ref)
            if any(subjects):
                # 保留同一格内的换行作为列表间隔，不凭猜测拆分汉字课程名称。
                c = cell(book, r, 2)
                if c and compact(c[4]) == compact(subjects[0]):
                    subjects[0] = re.sub(r"\s*\n\s*", " ", c[4]).strip()
                opt = "、".join(v for v in subjects[1:] if v)
                entry["courses"].append((opt, subjects[0]))
    for point in points:
        req, sources = requirements[point["req"]]
        items = [("毕业要求", req), ("观测点", point["text"])]
        for opt, members in groupby(point["courses"], key=lambda item: item[0]):
            items.append(("支撑课程"+(f"（{opt}）" if opt else ""), "、".join(s for _, s in members if s)))
        book.add_row("pdf_graduation", prefix, fields(items), point["refs"], point["req"],
                     requirement_rows=sources)


def matrix(book, g, prefix, n, r):
    cols, v = g["columns"], r["values"]
    j = next(k for k, name in enumerate(cols) if " / " in name or re.match(r"观测点\d", name))
    if v[0] == "课程名称" and not v[j-1]:
        book.excluded_rows[g["id"], n] = "矩阵中重复的两层表头"
        return
    pairs = []
    if j > 1:
        pairs.append(("序号" if cols[0] == "序号" else "课程类别", "、".join(x for x in v[:j-1] if x)))
    pairs.append(("课程名称", v[j-1]))
    for label, val in zip(cols[j:], v[j:]):
        if not val:
            continue
        # 2323 的符号字体将勾选编码成私用区的 U+F0FC，原图中的星号要保留。
        val = val.replace("\uf0fc", "√")
        if re.match(r"^\d+ / ", label):
            label = "毕业要求观测点 "+label.split(" / ")[-1]
        pairs.append((label, val))
    issue = "" if v[j-1] and any(v[j:]) else "矩阵缺少课程名或标记"
    book.add_row("pdf_matrix", prefix, fields(pairs), [(g["id"], n)], issue=issue)


def catalog(book, g, prefix):
    school = major = ""
    note = g["title"].partition("（注")[2]
    if note:
        book.units.append(header_note(g, prefix, "注"+note.removesuffix("）")))
    for n, r in enumerate(g["rows"], 1):
        v = r["values"]
        name = v[0]
        if sum(map(bool, v)) == 1:
            label = "研究方向说明"
            heading = context(prefix, school)
        elif r.get("major"):
            require(r["school"] == school and r["major"] == major, "招生方向缺少学院或专业")
            label = "研究方向"
            heading = context(prefix, school, major)
        elif re.match(r"^\d{3}\D", name):
            school, major = name, ""
            label, heading = "招生学院", prefix
        else:
            major = name
            label, heading = "招生专业", context(prefix, school)
        pairs = [(label, name)]
        for j, (col, value) in enumerate(zip(g["columns"][1:], v[1:]), 1):
            if not value:
                continue
            if "人数" in col and spans(book, r, j):
                col += "（合并格共用）"
            if col == "学制" and value.isdigit():
                value += " 年"
            pairs.append((col, value))
        book.add_row("pdf_catalog", heading, fields(pairs), [(g["id"], n)], (school, major, label))


def header_note(g, prefix, text):
    return Unit("pdf_table_note", prefix, text, ("题注", g["id"]),
                dict(page=g["fragments"][0][0], table=g["id"], header=True))


def course(book, g, n, r, prefix):
    cols, vals = list(g["columns"]), list(r["values"])
    refs = [(g["id"], n)]
    if book.did == 2473 and g["id"] == 1 and 30 <= n <= 32:
        # 原页“国际贸易专题”的课程号边框多出两道短线，其余各列均为同一物理格。
        if n != 31:
            return
        refs = [(1, j) for j in (30, 31, 32)]
        require(vals[2:4] == ["31000010019", "国际贸易专题"] and all(
            row["values"][:2]+row["values"][3:] == vals[:2]+vals[3:]
            and row["origins"]["3"] == r["origins"]["3"] and row["values"][2] in ("", vals[2])
            for row in map(book.row, refs)), "国际贸易专题的原格发生变化")
    total = bool(re.match(r"^(?:合计|总计)", vals[0]))
    if total and not any(vals[1:]):
        book.add_row("pdf_course", prefix, vals[0], [(g["id"], n)], "合计")
        return
    # 2470 第 8–9 页跨页的共享模块和选读约束。只在该份 MBA 表使用。
    if book.did == 2470:
        cols[6] = "课程模块"
        if vals[6] in ("运营管", "理模块"):
            vals[6] = "运营管理模块"
        if vals[6]:
            vals[0] = "专业选修课"
            vals[-1] = "选修"+g["rows"][15]["values"][-1]
    if cols.count("课程名称") == 2 and vals[3]:
        cols[cols.index("课程名称")] = "方向"
    if cols.count("学分") == 2:
        cols[6] = "实践学分合计"
    names = [j for j, s in enumerate(cols) if s in ("课程名", "课程名称")]
    name = vals[names[0]] if names else ""
    if book.did == 2465 and r["page"] == 10 and r["row"] == 35:
        require([x for x in vals if x] == ["补修本科主干课程", "不计学分"], "空白格内容变化")
        book.excluded_rows[g["id"], n] = "末尾空行，仅有合并格继承的类别与备注"
        return
    pairs = []
    for j, (col, value) in enumerate(zip(cols, vals)):
        if not value:
            continue
        if total and j == 0:
            col = ""
        elif col == "课程代码" and value in ("校内", "校外"):
            col = "实践地点"
        elif col == "课程代码" and not re.search(r"\d", value):
            col = "课程类别"
        elif col == "课程模块" and j == 1:
            col = "课组类别"
        elif col == "课程类别" and j == 1:
            col = "课程子类"
        elif col in ("修读要求", "备注", "学分") and spans(book, r, j):
            col += "（组内共享）"
        elif col.startswith("开课学期 / "):
            term = col.split(" / ")[1]
            if term in ("秋", "春"):
                col, value = "开课学期", term+"季 "+value
            else:
                col = f"第{term}学期"
        if col.startswith("学时 / "):
            col = col.split(" / ")[1]
            if col not in ("总学时/周", "总学时"):
                col += "学时"
        pairs.append((col, value))
    issue = "课程行缺少名称" if not name and not total else ""
    book.add_row("pdf_course", prefix, fields(pairs), refs, vals[0], issue)


def other(book, g, prefix):
    kind = g["kind"]
    cols = list(g["columns"])
    if kind == "课程结构" and cols[:2] == ["类别", "类别"]:
        cols[1] = "子类"
    if kind == "其他表格" and cols[:2] == ["课程类别", "课程类别"]:
        cols[1] = "课程子类"
    if book.did == 2510:  # 空白申请表是材料要求的一部分，不能把空格解释成申请人的取值。
        t = book.record["pages"][6]["tables"][0]
        labels = [compact(c[-1]) for c in t["cells"] if c[0] < t["header_rows"] and c[-1]]
        labels += [v for r in g["rows"] for v in r["values"] if v]
        book.add_row("pdf_form", prefix, "申请表栏目和声明\n"+"\n".join(labels),
                     [(g["id"], n) for n in range(1, len(g["rows"])+1)])
        return
    section = prev = ""
    for n, r in enumerate(g["rows"], 1):
        v, refs = r["values"], [(g["id"], n)]
        group, sub, issue = "", "", ""
        if book.did == 2502:
            for j in (0, 2):
                book.add_row("pdf_schedule", prefix, fields(zip(cols[j:j+2], v[j:j+2])), refs, column=j+1)
            continue
        if kind == "成果认定":
            if prev != v[0]:
                section = ""
            prev = v[0]
            if not v[3]:
                section = v[2]
            else:
                sub = section
            group = v[0]
        elif kind == "课程结构":
            if sum(map(bool, v)) == 1:
                section = v[0]
            elif not v[0].startswith(("总计", "合计")):
                sub = section
            group = section
        elif kind == "办事安排":
            group = v[0] if cols[0] == "序号" else ""
        elif "期刊等级" in cols:
            group = v[0]
        pairs = list(zip(cols, v))
        if kind == "课程结构":
            pairs = [(c.replace("学分修读要求 / ", "").replace("理论/实践 / ", ""), s) for c, s in pairs]
        if "期刊等级" in cols:
            pairs[0] = ("期刊等级", compact(v[0]))
            if not v[0]:
                issue = "期刊未定级"
        label = {"办事安排": "schedule", "成果认定": "score", "课程结构": "credits"}.get(kind, "table")
        book.add_row("pdf_"+label, context(prefix, sub), fields(pairs), refs, group, issue)


def emit(book, g):
    prefix = group_title(book, g)
    gid, kind = g["id"], g["kind"]
    book.seen.add(gid)
    if book.did == 2271:
        tasks(book, g, prefix)
    elif kind == "毕业要求":
        # 2312 因支撑课列的合并方式不同被识别为四个表组，实为同一张跨页表。
        groups = book.record["tables"] if book.did == 2312 else [g]
        require(all(x["kind"] == kind and x["scope"] == g["scope"] for x in groups), "观测点跨方案")
        book.seen.update(x["id"] for x in groups)
        graduation(book, groups, prefix)
    elif kind == "学期学分":
        terms(book, g, prefix)
    elif kind == "招生目录":
        catalog(book, g, prefix)
    elif kind in ("课程设置", "支撑矩阵") or book.did == 2323:
        for n, r in enumerate(g["rows"], 1):
            if kind == "课程设置":
                course(book, g, n, r, prefix)
            else:
                matrix(book, g, prefix, n, r)
    else:
        other(book, g, prefix)
    # 2276 的表注来自手工转写附件，其余表注由原页段落负责，不能重复索引。
    notes = [e for e in g["notes"] if "sheet_row" in e]
    if notes:
        book.units.append(Unit("pdf_table_note", prefix, "\n".join(n["text"] for n in notes),
                               ("表注", gid), dict(page=notes[0]["page"], table=gid,
                                                sheet_rows=[n["sheet_row"] for n in notes])))
