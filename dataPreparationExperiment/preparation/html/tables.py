"""非教师 HTML 表格。按 DOM 网格还原行列，继承范围只取自显式跨行、跨列声明。"""

from dataclasses import dataclass
import re

from swpurag.html import elements, plain_text
from swpurag.contacts import clean_label, EMAIL, PHONE
from .parser import clean


def direct_rows(table):
    for node in table.children:
        tag = getattr(node, "tag", "")
        if tag == "tr":
            yield node
        elif tag in {"thead", "tbody", "tfoot"}:
            yield from direct_rows(node)


def cells(row):
    return [c for c in row.children if getattr(c, "tag", "") in {"td", "th"}]


def value(c):
    return clean(plain_text(c))


def label(s):
    # Word 导出的表格常把“课程 类别”排成两行。英文列名继续保留词间空格。
    return re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", s).strip(" ：:")


def contact(parts):
    """保留号码、分机和邮箱的原写法。点线不构成科室，严禁从上一行猜测。"""
    if len(parts) == 1:
        t = parts[0]
        if not (EMAIL.search(t) or PHONE.search(t)):
            return clean_label(t), "section", ""
        split = re.split(r"[…．.]{2,}|\s+(?=\d{7,})", t, maxsplit=1)
        if len(split) == 1:
            split = ["", t]
        parts = split
    office = clean_label(parts[0])
    channel = " ｜ ".join(t for s in parts[1:] if (t := s.strip("…．. ")))
    issue = "" if office else "通讯录缺少科室名"
    if not (EMAIL.search(channel) or PHONE.search(channel)):
        issue = "通讯录联系渠道待核"
    return " ｜ ".join(filter(None, (office, channel))), "contact", issue


@dataclass(frozen=True)
class Cell:
    text: str
    origin: int
    left: int
    right: int
    bottom: int


def span(node, name):
    s = node.attrs.get(name, "1")
    if not s or not s.isdecimal() or len(s) > 3 or not 1 <= int(s) <= 512:
        raise ValueError("无效跨行或跨列")
    return int(s)


def expand(rows):
    """同一跨列单元格在逻辑网格中可以占多列，写出时每行仅使用一次。"""
    occupied = {}
    result = []
    for i, row in enumerate(rows):
        current = {k: v for k, v in occupied.items() if v.bottom > i}
        col = 0
        for node in row:
            while col in current:
                col += 1
            end = col + span(node, "colspan")
            cell = Cell(value(node), i, col, end, i + span(node, "rowspan"))
            for j in range(col, end):
                if j in current:
                    raise ValueError("跨列单元格重叠")
                current[j] = cell
            col = end
        occupied = current
        result.append(current)
    return result


def render(row, headers, width):
    # 没有明确列名的行保留原顺序。表头出现歧义时不把值硬套进错误的列。
    issue = ""
    if headers and set(row) != set(range(width)):
        issue = "表格列数与表头不符"
    parts = []
    for k, cell in sorted(row.items()):
        if k != cell.left or not cell.text:
            continue
        names = list(dict.fromkeys(n for n in headers[k:cell.right] if n))
        if len(names) > 1 and cell.text in {"√", "✓", "✔", "●"}:
            issue = "一个勾选跨多个列名"
        # 多列合并成“备注/说明”时原文适用于整个区域，不重复贴上每一列的名称。
        title = names[0] if len(names) == 1 else ""
        content = label(cell.text) if title in {"分类", "类别", "课程类别"} else cell.text
        if title == "课程类别" and parts and parts[-1].startswith("课程类别："):
            parts[-1] += " / " + content
            continue
        if title and not issue:
            parts.append(f"{title}：{content}")
        else:
            parts.append(content)
    if issue and issue.startswith("表格列数"):
        parts = [c.text for k, c in sorted(row.items()) if k == c.left and c.text]
    return " ｜ ".join(parts), issue


def records(table, topic, kind):
    """返回表类型、物理行数、(行号、正文、角色、复核原因) 序列。None 表示排版表，需继续遍历。"""
    rs = [cells(row) for row in direct_rows(table)]
    rows = [[value(c) for c in row] for row in rs]
    out = []
    if topic == "contacts":
        for i, parts in enumerate(rows, 1):
            if any(parts):
                out.append((i, *contact(parts)))
        return "通讯录", len(rs), out
    if not rows or not any(any(row) for row in rows):
        return "无文字", len(rs), None
    if kind == "leadership":
        if len(rows) >= 2 and label(rows[1][0]) == "姓名":
            # 一人一表，首行职务，末行常有重复的照片说明。
            parts = [v for v in rows[0] if v]
            for row in rows[1:]:
                if len(row) >= 2:
                    parts.append(label(row[0]) + "：" + " ｜ ".join(row[1:]))
                elif row and row[0].rstrip(" 。") != rows[1][-1].rstrip(" 。"):
                    parts += row
            return "领导名片", len(rs), [(1, " ｜ ".join(filter(None, parts)), "person", "")]
        if label(rows[0][0]) != "姓名":
            for i, row in enumerate(rows, 1):
                if any(row):
                    out.append((i, " ｜ ".join(filter(None, row)), "person", ""))
            return "领导名片", len(rs), out

    # 含导航的版式表、混排图文和单格排版继续解析其中的段落。
    if (len(rows) == 1 or not any(len(row) >= 2 for row in rows)
            or any("当前位置" in v for v in rows[0])
            or (kind in {"program", "team"} and not rows[0][0])):
        return "排版", len(rs), None
    if len(rows[0]) == 1 and len(rows) > 2 and len(rows[1]) > 1:
        if rows[0][0]:
            out.append((1, rows[0][0], "caption", ""))
        start = 1
    else:
        start = 0
    first = rows[start]
    keyed = (len(first) >= 2 and sum(bool(v) for v in first) >= 2
             and all(len(v) <= 48 for v in first)
             and not any(re.search(r"加试科目[：:]|^T[B-Z]?（", v) for v in first))
    try:
        grid = expand(rs)
    except ValueError as exc:
        return "网格异常", len(rs), [
            (i, " ｜ ".join(filter(None, row)), "row", str(exc))
            for i, row in enumerate(rows, 1) if any(row)
        ]
    width = len(grid[start])
    depth = 0
    headers = []
    if keyed:
        depth = 1
        # 只有明确的跨行列头与分组列头同时存在，才将第二行当下层列名。
        if (len(rows) > start + 2 and any(c.bottom == start + 2 for c in grid[start].values())
                and any(c.right - c.left > 1 and c.bottom == start + 1 for c in grid[start].values())):
            depth = 2
        for col in range(width):
            names = [label(grid[i][col].text) for i in range(start, start + depth) if col in grid[i]]
            headers.append("/".join(dict.fromkeys(filter(None, names))))
        for j in range(start, start + depth):
            out.append((j + 1, " ｜ ".join(filter(None, rows[j])), "columns", ""))
    for j in range(start + depth, len(grid)):
        if not any(rows[j]):
            continue
        # 同一张学位表中，空行后可改用另一套列名。只有明确的下一组表头才重设。
        if (headers and j > 0 and not any(rows[j - 1]) and len(rows[j]) >= 2
                and label(rows[j][-1]) in {"培养方向", "学科方向", "研究方向"}
                and all(0 < len(x) < 32 for x in rows[j]) and len(grid[j]) == width):
            headers = [label(grid[j][k].text) for k in range(width)]
            out.append((j + 1, " ｜ ".join(rows[j]), "columns", ""))
            continue
        text, issue = render(grid[j], headers, width)
        if text.startswith("课程类别：") and " ｜ " not in text:
            issue = "课程行仅有类别"
        if text:
            out.append((j + 1, text, "row", issue))
    mode = ("无表头" if not keyed else "两级表头" if depth == 2 else "单级表头")
    return mode, len(rs), out
