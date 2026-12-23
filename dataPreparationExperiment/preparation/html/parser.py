"""在每个页面经核验的正文容器内按 DOM 顺序取文本。定位序号从 1 开始，在识别栏目之前分配。"""
# HTML解析器
from dataclasses import dataclass
import re
import unicodedata

from swpurag.html import (
    BLOCKS,
    CONTAINERS,
    IGNORED,
    TreeParser,
    decode_html,
    elements,
    find_region,
    plain_text,
)
from ..source import require


@dataclass(frozen=True)
class Block:
    no: int
    text: str
    grid: bool = False


def clean(text):
    # NFC 保留全角标点、专业符号、上标和圈号。不跨词删除英文空格。
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"[\u200b\ufeff\u00ad]", "", text)
    return " ".join(text.split())


def _unlabelled(rows):
    """无表头的成果清单只沿表格行组合原值，绝不拿首条内容当列名。"""
    values = [[clean(plain_text(c)) for c in row] for row in rows]
    filled = [[s for s in row if s] for row in values]
    filled = [r for r in filled if r]
    # 需有多行文献、年份或项目号特征，排除嵌套版式表、简历键值表。
    if len(filled) < 2 or any(len(r) < 2 for r in filled):
        return None

    def record(row):
        if len(row) >= 3:
            return any(re.fullmatch(r"(?:19|20)\d\d|[SE]CI|EI|独著|第[一二]作者", v) for v in row[1:])
        return len(row[0]) >= 10 and bool(re.search(r"[(（][A-Za-z0-9-]{4,}[)）]", row[1]))

    if sum(map(record, filled)) < max(2, len(filled) * 0.6):
        return None
    if any(any(n.tag == "table" for n in elements(c)) for row in rows for c in row):
        return None
    # 只继承 HTML 明确声明的 rowspan。colspan 只占列宽，原值在本行只写一次。
    spans = {}
    result = []
    for index, (cells, row) in enumerate(zip(rows, values, strict=True)):
        occupied = {col: cell for col, cell in spans.items() if cell[0] > index}
        col = 0
        for c, value in zip(cells, row, strict=True):
            while col in occupied:
                col += 1
            h, w = c.attrs.get("rowspan", "1"), c.attrs.get("colspan", "1")
            if not all(x and x.isdecimal() and len(x) < 4 and 1 <= int(x) <= 100 for x in (h, w)):
                return None
            for j in range(int(w)):
                if col + j in occupied:
                    return None
                occupied[col + j] = (index + int(h), value if j == 0 else "")
            col += int(w)
        spans = occupied
        if any(row):
            result.append((" ｜ ".join(v for _, (_, v) in sorted(occupied.items()) if v), True))
    return result


def _grid(table):
    """经历/成果表需要明确列头、等宽行和独立单元格。排版表继续遍历子元素。"""
    rows = []
    for node in table.children:
        if getattr(node, "tag", "") in {"thead", "tbody", "tfoot"}:
            rows.extend(c for c in node.children if getattr(c, "tag", "") == "tr")
        elif getattr(node, "tag", "") == "tr":
            rows.append(node)
    if len(rows) < 2:
        return None
    cells = [[c for c in row.children if getattr(c, "tag", "") in {"td", "th"}] for row in rows]
    # 对名单式排版不做列推断。整张表只确定一次提取方式。
    if not cells[0] or not any(len(r) >= 2 for r in cells):
        return None
    leading = []
    # 有些经历表先用一个跨列单元格标明“教育经历”，下一行才是列名。
    if len(cells) > 2 and len(cells[0]) == 1 and len(cells[1]) >= 2:
        leading = [(clean(plain_text(cells.pop(0)[0])), False)]
    if not 2 <= len(cells[0]) <= 6:
        return None
    labels = [clean(plain_text(c)) for c in cells[0]]
    if re.sub(r"\s+", "", labels[0]) not in {
        "时间",
        "起止时间",
        "起止年月",
        "学习时间",
        "工作时间",
        "序号",
        "No.",
        "作者",
    }:
        combined = _unlabelled(cells)
        return leading + combined if combined else None
    if any(len(r) != len(cells[0]) for r in cells):
        return None
    if not all(labels) or any(len(l) > 24 for l in labels):
        return None
    if any(
        c.attrs.get("rowspan", "1") != "1" or c.attrs.get("colspan", "1") != "1"
        for row in cells
        for c in row
    ):
        return None
    data = [
        (
            " ｜ ".join(
                k + "：" + clean(plain_text(c))
                for k, c in zip(labels, row, strict=True)
                if clean(plain_text(c))
            ),
            True,
        )
        for row in cells[1:]
    ]
    return leading + data if any(t for t, _ in data) else None


def extract(doc, raw):
    tree = TreeParser()
    tree.feed(decode_html(raw, None))
    tree.close()
    node = find_region(list(elements(tree.root)), doc["selector"])
    lines, buffer = [], []

    def emit(text, grid=False):
        if value := clean(text):
            lines.append(Block(len(lines) + 1, value, grid))

    def flush():
        for part in "".join(buffer).splitlines():
            emit(part)
        buffer.clear()

    def visit(elem):
        if elem.tag in IGNORED or elem.tag in {"nav", "button", "select", "svg"}:
            return
        is_block = elem.tag in BLOCKS or elem.tag in CONTAINERS or elem.tag in {"br", "hr", "table"}
        if is_block:
            flush()
        if elem.tag == "table" and (rows := _grid(elem)):
            for row, grid in rows:
                emit(row, grid)
            return
        for value in elem.children:
            if isinstance(value, str):
                buffer.append(value)
            else:
                visit(value)
        if is_block:
            flush()

    visit(node)
    flush()
    require(lines, f"正文为空，文档 {doc['id']}")
    return lines
