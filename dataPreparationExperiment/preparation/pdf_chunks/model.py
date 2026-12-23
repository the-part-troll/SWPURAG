"""一个单元是一条可以独立回查的证据。组号限制父块边界，定位只存来源索引。"""

from collections import Counter
from dataclasses import dataclass, field
import re

from ..chunking import Segment, build_parents, tokens, search_text, SOFT, PARENT
from ..pdf_layout.tables import compact
from ..source import require


def context(*parts):
    # 不把发布单位、文件标题、同一方案名机械重复三次。局部专业及班型必须保留。
    result = []
    for s in parts:
        if s and compact(s) not in compact("｜".join(result)):
            result.append(s.strip())
    return "｜".join(result)


def fields(pairs):
    result = ""
    for k, v in pairs:
        if not v:
            continue
        if result:
            result += "\n" if result.endswith(("。", "；", "！", "？")) else "；"
        result += f"{k}：{v}" if k else v
    return result


def pages_for(g, row):
    result = {row["page"]}
    if "continued_at" in row:
        result.add(row["continued_at"][0])
    for f in row.get("reviewed_fields", {}).values():
        result.update(src[0] for src in f["sources"])
    return result


def page_range(pages):
    loc = {"page": min(pages)}
    if min(pages) != max(pages):
        loc["page_end"] = max(pages)
    return loc


@dataclass
class Unit:
    kind: str
    prefix: str
    text: str
    group: tuple
    loc: dict
    rows: tuple = ()
    issue: str = ""


@dataclass
class Book:
    record: dict
    units: list = field(default_factory=list)
    structural: dict = field(default_factory=dict)
    # 下标从 1 开始，物理页和表内行由 4.2 回查。一条逻辑行可支撑多个学期。
    excluded_rows: dict = field(default_factory=dict)
    seen: set = field(default_factory=set)
    scope_alias: dict = field(default_factory=dict)
    captions: dict = field(default_factory=dict)

    @property
    def meta(self):
        return self.record["document"]

    @property
    def did(self):
        return self.meta["id"]

    def prefix(self, scope, *parts):
        return context(self.meta["unit"], self.meta["title"], self.scope_alias.get(scope, scope), *parts)

    def row(self, pair):
        g, n = pair
        return self.record["tables"][g-1]["rows"][n-1]

    def add_row(self, kind, prefix, text, refs, key="", issue="", **attrs):
        gid, first = refs[0]
        pages = set()
        for table, n in refs:
            pages.update(pages_for(self.record["tables"][table-1], self.row((table, n))))
        if "requirement_rows" in attrs:
            # 观测点的主定位仍指向本行，另标上文“毕业要求”来自哪几页。
            context_pages = {self.row(ref)["page"] for ref in attrs["requirement_rows"]}
            if context_pages - pages:
                attrs["requirement_pages"] = sorted(context_pages)
        loc = dict(page_range(pages), table=gid, row=first, **attrs)
        if len(refs) > 1:
            if list(refs) == [(gid, first+k) for k in range(len(refs))]:
                loc["row_end"] = refs[-1][1]
            else:
                loc["other_rows"] = list(refs[1:])
        r = self.row(refs[0])
        if "sheet_row" in r and len(refs) == 1:
            loc["sheet_row"] = r["sheet_row"]
        self.units.append(Unit(kind, prefix, text, ("表", gid, key), loc, tuple(refs), issue))

    def verify(self):
        d = self.record
        ids = Counter(self.structural.keys())
        rows = Counter()
        for u in self.units:
            require(u.text.strip() and u.prefix and u.loc["page"] >= 1, f"空单元 {self.did}")
            ids.update(u.loc.get("paragraphs", []))
            rows.update(u.rows)
        require(ids == Counter(b["id"] for b in d["paragraphs"]), f"{self.did} 段落漏失或重复")
        require(not set(rows).intersection(self.excluded_rows), "排除行混入正文")
        for g in d["tables"]:
            for k in range(1, len(g["rows"])+1):
                ref = (g["id"], k)
                expected = 9 if g["kind"] == "学期学分" else 2 if self.did == 2502 else 1
                if self.did == 2271:
                    expected += bool(self.row(ref)["values"][-1])
                if ref in self.excluded_rows:
                    expected = 0
                require(rows[ref] == expected, f"{self.did} 表 {ref} 归属异常 {rows[ref]}")
        require(self.units and self.seen == {g["id"] for g in d["tables"]}, f"{self.did} 缺少表格或正文")


def parents(book):
    """只在相同内容类型、语义分组、检索前缀中组父块，复用 HTML 的分词和隔离规则。"""
    from itertools import groupby
    for (kind, prefix, _), group in groupby(enumerate(book.units), lambda item:
                                            (item[1].kind, item[1].prefix, item[1].group)):
        segments = [Segment(u.text, k, k, issue=u.issue) for k, u in group]
        for p in build_parents(kind, prefix, None, segments):
            require(tokens(search_text(prefix, p.body)) <= PARENT or len(p.children) == 1,
                    f"{book.did} 父块超限")
            for child in p.children:
                require(child.issue or tokens(search_text(prefix, child.text)) <= SOFT, "子块超限未隔离")
            yield p


def child_locator(book, child):
    u = book.units[child.first]
    loc = dict(u.loc)
    if child.start or child.end is not None:
        loc.update(start=child.start, end=child.end)
    require(u.text[child.start:child.end] == child.text, "切片回查失败")
    return loc


def parent_locator(book, p):
    refs = [book.units[c.first].loc for c in p.children]
    loc = page_range([n for ref in refs for n in (ref["page"], ref.get("page_end", ref["page"]))])
    if "table" in refs[0]:
        loc["table"] = refs[0]["table"]
    return loc
