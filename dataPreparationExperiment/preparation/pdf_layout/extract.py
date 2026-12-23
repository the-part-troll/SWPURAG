"""从原件提取页内几何。缓存只含本层结果，便于重复核对续表和跨页规则。"""

from bisect import bisect_right
from collections import defaultdict
import gzip
import hashlib
from importlib.metadata import version
from io import BytesIO
import json
import os
from pathlib import Path
from statistics import median

import pdfplumber
from pdfplumber.table import Table, edges_to_intersections, intersections_to_cells, cells_to_tables
from pdfplumber.utils import extract_text

from ..source import digest, dump, read_raw, require


def cache_key(doc):
    return [doc["raw_sha256"], digest(Path(__file__)), pdfplumber.__version__, version("pdfminer.six")]


def box(obj):
    return [round(obj[k], 2) for k in ("x0", "top", "x1", "bottom")]


def white_background(obj):
    # Word 导出的白色文字底框会制造大量伪行。保留黑色细矩形表线及所有字符。
    if obj["object_type"] != "rect" or obj["stroke"] or not obj["fill"]:
        return False
    color = obj.get("non_stroking_color")
    return color == 1 or color in ((1,), (1, 1, 1), (0, 0, 0, 0))


def grid(table, chars):
    """用所有边界建立网格。一个合并格只存一次，矩形端点为从 0 开始的半开区间。"""
    xs = sorted({v for a, _, b, _ in table.cells for v in (a, b)})
    ys = sorted({v for _, a, _, b in table.cells for v in (a, b)})
    cells, owner, overlaps = [], {}, 0
    for x0, y0, x1, y1 in sorted(table.cells, key=lambda b: (b[1], b[0])):
        r, c, end, right = ys.index(y0), xs.index(x0), ys.index(y1), xs.index(x1)
        for i in range(r, end):
            for j in range(c, right):
                overlaps += (i, j) in owner
                owner[i, j] = len(cells)
        cells.append([r, c, end, right, ""])
    # 换页处开口的左侧类别栏可能不构成闭合框。按列收回框内字符，不把它们
    # 和相邻列串成正文。保留原始缺口数及补出的边界，供下游逐格核对。
    gaps = (len(xs)-1)*(len(ys)-1)-len(owner)
    opened = []
    if gaps and len(xs) >= 4:
        last = len(ys)-1
        for c in range(2):
            for start, step in [(0, 1), (last-1, -1)]:
                missing = []
                while 0 <= start < last and (start, c) not in owner:
                    missing.append(start)
                    start += step
                if missing and len(missing) < last:
                    opened.append(len(cells))
                    for i in missing:
                        owner[i, c] = len(cells)
                    cells.append([min(missing), c, max(missing)+1, c+1, ""])
    contents, claimed = defaultdict(list), set()
    for idx, (x, y, char) in enumerate(chars):
        if xs[0] <= x < xs[-1] and ys[0] <= y < ys[-1]:
            cell = owner.get((bisect_right(ys, y)-1, bisect_right(xs, x)-1))
            if cell is not None:
                contents[cell].append(char)
                claimed.add(idx)
    for idx, group in contents.items():
        cells[idx][-1] = extract_text(group, x_tolerance=2, y_tolerance=3).strip()
    xs = [round(x, 2) for x in xs]
    ys = [round(y, 2) for y in ys]
    return dict(box=[xs[0], ys[0], xs[-1], ys[-1]], xs=xs, ys=ys, cells=cells,
                gaps=gaps, opened=opened, overlaps=overlaps), claimed


def lines_outside(page, excluded):
    # 字符按中心点互斥分配。只排除实际进入单元格的字符，表框缺口里的文字仍可回查。
    region = page.filter(lambda c: c["object_type"] == "char" and id(c) not in excluded)
    lines = []
    for line in region.extract_text_lines(x_tolerance=2, y_tolerance=3):
        chars = line["chars"]
        text = line["text"].strip()
        if text and chars:
            lines.append(dict(text=text, box=box(line), size=round(median(c["size"] for c in chars), 1),
                              bold=sum("bold" in c["fontname"].lower() for c in chars) > len(chars)/2))
    return lines


def detect(page):
    """有些续页未印首条横线。从同高的纵线端点恢复候选边界，避免漏掉整行和两侧列。"""
    finder = page.debug_tablefinder()
    edges = finder.edges
    horizontal = [e for e in edges if e["orientation"] == "h"]
    vertical = [e for e in edges if e["orientation"] == "v" and e["bottom"]-e["top"] >= 20]
    assisted = []
    if not finder.tables or not horizontal or len(vertical) < 3:
        return finder.tables, assisted
    for side, fn in [("top", min), ("bottom", max)]:
        y = fn(e[side] for e in vertical)
        if side == "top" and y > .23*page.height or side == "bottom" and y < .76*page.height:
            continue
        xs = [e["x0"] for e in vertical if abs(e[side]-y) < 2]
        if len(xs) < 3 or max(xs)-min(xs) < .35*page.width:
            continue
        near = [e for e in horizontal if abs(e["top"]-y) < 2]
        if near and any(e["x0"] <= min(xs)+2 and e["x1"] >= max(xs)-2 for e in near):
            continue
        # 仅补原页表框范围内的横线。已有短横线时延长它，不产生极窄伪行。
        y = near[0]["top"] if near else y
        if not any(a <= y+3 and b >= y-3 and l <= max(xs) and r >= min(xs)
                   for l,a,r,b in (t.bbox for t in finder.tables)):
            if min(abs(y-t.bbox[1 if side=="top" else 3]) for t in finder.tables) > 100:
                continue
        edges = [e for e in edges if e not in near or e["x0"]<min(xs)-2 or e["x1"]>max(xs)+2]
        edges.append(dict(orientation="h", x0=min(xs), x1=max(xs), top=y, bottom=y))
        assisted.append([round(min(xs),2),round(y,2),round(max(xs),2)])
    if not assisted:
        return finder.tables, []
    cells = intersections_to_cells(edges_to_intersections(edges,3,3))
    return [Table(page,g) for g in cells_to_tables(cells)], assisted


def extract_page(page):
    base = page.dedupe_chars(tolerance=0.6)
    chars = [((c["x0"]+c["x1"])/2, (c["top"]+c["bottom"])/2, c) for c in base.chars]
    white = sum(white_background(r) for r in base.rects)
    plain = base.filter(lambda obj: not white_background(obj)) if white else base
    candidates, assisted = detect(plain)
    found = sorted(candidates, key=lambda t: (t.bbox[1], t.bbox[0]))
    before = len(base.find_tables()) if white or assisted else len(found)
    tables, occupied, ignored = [], set(), []
    for candidate in found:
        t, used = grid(candidate, chars)
        reason = ""
        if not any(c[-1] for c in t["cells"]):
            reason = "无文字网格"
        elif len(t["xs"]) <= 2 or (len(t["ys"]) <= 2 and len(t["xs"]) < 4):
            reason = "单列或单行框转正文"
        elif used & occupied:
            reason = "重叠表区"
        if reason:
            ignored.append(dict(box=t["box"], reason=reason))
            continue
        occupied.update(used)
        tables.append(t)
    lines = lines_outside(base, {id(chars[idx][2]) for idx in occupied})
    w, h = round(page.width, 2), round(page.height, 2)
    images = []
    for im in page.images:
        x, y, right, bottom = box(im)
        area = max(0, min(right,w)-max(0,x)) * max(0,min(bottom,h)-max(0,y))
        if area:
            images.append(dict(box=box(im), pixels=list(im["srcsize"]), ratio=round(area/(w*h), 5)))
    return dict(page=page.page_number, width=w, height=h, rotation=page.rotation,
                chars=len(chars), duplicates=len(page.chars)-len(chars), in_cells=len(occupied),
                white=white, before=before, assisted=assisted, ignored=ignored,
                images=images, lines=lines, tables=tables)


def write_gz(path, value):
    data = gzip.compress(dump(value).encode("utf-8"), compresslevel=5, mtime=0)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def read_gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def parse_file(doc, cache, refresh=False):
    # 即使命中缓存，仍从受控的原件目录读取并验证 SHA-256。
    raw = read_raw(doc)
    key = cache_key(doc)
    path = cache / f"{doc['id']}.json.gz"
    if path.is_file() and not refresh:
        try:
            record = read_gz(path)
            if record["key"] == key and record["checksum"] == checksum(record["pages"]):
                return doc["id"], len(record["pages"]), True
        except (KeyError, OSError, ValueError, EOFError):
            pass
    pages = []
    with pdfplumber.open(BytesIO(raw)) as pdf:
        for page in pdf.pages:
            try:
                pages.append(extract_page(page))
            except Exception as exc:
                raise RuntimeError(f"文档 {doc['id']} 第 {page.page_number} 页") from exc
            finally:
                page.close()
    require(pages, f"空 PDF {doc['id']}")
    write_gz(path, dict(key=key, checksum=checksum(pages), pages=pages))
    return doc["id"], len(pages), False


def checksum(pages):
    return hashlib.sha256(dump(pages).encode("utf-8")).hexdigest()
