"""页内阅读顺序、标题作用范围、跨页正文和图文复核线索。物理原行始终保留。"""

from collections import Counter
import re

from .tables import assemble, clean, compact
from ..source import require


NUM = "一二三四五六七八九十百〇零"
HEADING = re.compile(fr"^(?:[{NUM}]+[、．]|第[{NUM}\d]+[章节])")
START = re.compile(fr"^(?:[（(][{NUM}\d]+[）)]|第[{NUM}\d]+条|\d+([.．][0-9]+)*[.、）)．]|[①-⑳])")
CAPTION = re.compile(fr"^(?:附?表[{NUM}\d]+(?:[-－.]\d+)?(?!\d)|续表|附件\d*[：:])")
NUMBER = re.compile(r"^[-—–]*\d{1,4}[-—–]*$|^第?\d+页?[，,]?[/共]\d+页?$|^第\d+页$")
NOISE = re.compile(r"\(cid:\d+\)|�|[\x00-\x08\x0b\x0c\x0e-\x1f]")


def margin(p, line):
    x, y, _, bottom = line["box"]
    return "页眉" if bottom < .10*p["height"] else "页脚" if y > .87*p["height"] else ""


def role(p, line, repeats, doc):
    s = compact(line["text"])
    edge = margin(p, line)
    if (edge or (line["box"][1] > .84*p["height"] and s == str(p["page"]))) and NUMBER.fullmatch(s):
        return "页码"
    if NOISE.search(s):
        return "异常字形"
    if CAPTION.search(s) and len(s) < 100:
        return "表题"
    if re.match(fr"^附?图[{NUM}\d]+", s):
        return "图题"
    if (doc["doc_type"] == "curriculum" and len(s) < 66 and "培养方案" in s and
            line["box"][1] < .32*p["height"] and not re.search("。|；|根据|有关", s)):
        return "方案标题"
    if edge and len(s) < 56 and repeats[edge,s] >= 3 and not HEADING.search(s):
        return edge
    if len(s) <= 46 and HEADING.search(s) and not re.search(r"[。；]",s):
        return "章节"
    if re.match(r"^(?:说明|注|备注)[：:]",s):
        return "注释"
    return "正文"


def assign(doc, pages):
    repeats = Counter((margin(p,l),compact(l["text"])) for p in pages for l in p["lines"] if margin(p,l))
    scope, section = doc["title"], ""
    for p in pages:
        p["issues"] = []
        items = []
        for n,l in enumerate(p["lines"],1):
            l.update(line=n, role=role(p,l,repeats,doc))
            if l["role"] not in ("页码","页眉","页脚"):
                items.append((l["box"][1],l["box"][0],"line",n))
        for n,t in enumerate(p["tables"],1):
            t.update(page=p["page"], index=n, issues=[], notes=[], caption="", above=False, below=False)
            items.append((t["box"][1],t["box"][0],"table",n))
            if t["gaps"] or t["overlaps"]:
                t["issues"].append("网格边界未闭合" if not t["overlaps"] else "网格重叠")
            if any(t["box"][1]-3 <= y <= t["box"][3]+3 and
                   t["box"][0] < x1 and t["box"][2] > x0 for x0,y,x1 in p["assisted"]):
                t["issues"].append("根据纵线端点补表框")
            if doc["doc_type"] == "team":
                t["issues"].append("科研图文疑似表格")
            if any(NOISE.search(c[-1]) for c in t["cells"]):
                t["issues"].append("单元格字形异常")
        if any(l["role"] == "异常字形" for l in p["lines"]):
            p["issues"].append("文本层字形异常")
        if any(ig["reason"] == "重叠表区" for ig in p["ignored"]):
            p["issues"].append("表区重叠")
        p["order"] = []
        preceding, previous = [], None
        for _,_,what,n in sorted(items):
            p["order"].append([what,n])
            if what == "line":
                l = p["lines"][n-1]
                if l["role"] == "方案标题":
                    scope, section = clean(l["text"]), ""
                if l["role"] == "章节":
                    section = clean(l["text"])
                l.update(scope=scope, section=section)
                preceding.append(l)
                if previous and l["role"] == "注释":
                    previous["notes"].append(dict(page=p["page"], line=n, text=l["text"]))
                continue
            t = p["tables"][n-1]
            t.update(scope=scope, section=section)
            # 每张表只取它与上一张表之间的题名，防止跨越第一个表框吸走第二张表题。
            if preceding:
                l = preceding[-1]
                label = compact(l["text"])
                if l["role"] == "表题" or (len(label)<65 and label.endswith(("表","清单","一览"))):
                    l["role"] = "表题"
                    t.update(caption=clean(l["text"]), caption_line=l["line"])
                t["above"] = any(a["role"] in ("方案标题","章节") for a in preceding)
            preceding, previous = [], t
        if previous:
            previous["below"] = any(l["box"][1] >= previous["box"][3] and
                                     l["role"] in ("章节","方案标题","注释","正文") for l in preceding)
        p.update(scope=scope, section=section)
        # “有文字”并不意味着图中证据已被提取。按图片实际显示面积分流。
        top = max([im["ratio"] for im in p["images"]] or [0])
        if not items and p["images"]:
            p["category"] = "图片页"
            p["issues"].append("无正文文字层，待转写")
        elif not items:
            p["category"] = "仅页码" if p["lines"] else "空白"
        elif p["tables"]:
            p["category"] = "含表格"
        else:
            p["category"] = "正文或图文"
        if items and (top >= .20 or (top >= .04 and any(l["role"]=="图题" for l in p["lines"]))):
            p["issues"].append("图中文字或关系待核")


def paragraphs(pages):
    """遇到表格、条目或标题强制断开。跨页时还要求字号、页边位置和句法连续。"""
    blocks, links = [], []
    last, last_page, current = None, None, None
    for p in pages:
        for what, n in p["order"]:
            if what == "table":
                current = None
                continue
            line = p["lines"][n-1]
            text, role = clean(line["text"]), line["role"]
            merge = False
            if current and role == current["role"] == "正文" and not START.match(compact(text)):
                before = last["text"].rstrip()
                open_end = not re.search(r"[。！？；：:！;!?…][）〉》”’]*$",before)
                cross = last_page != p["page"]
                font = abs(last["size"]-line["size"]) < 1.3
                if cross and open_end and last_page+1 == p["page"]:
                    prev = pages[last_page-1]
                    edge = last["box"][3] > prev["height"]*.73 and line["box"][1] < p["height"]*.25
                    aligned = line["box"][0] < .22*p["width"] and last["box"][2] > prev["width"]*.71
                    merge = (edge and aligned and font and last["bold"] == line["bold"]
                             and len(compact(before)) > 8 and not re.match(r"^[（(]\d+",text))
                    links.append(dict(start=last_page, end=p["page"], linked=merge,
                                      start_line=last["line"], end_line=n, block=current["id"],
                                      decision="正文接续" if merge else "页末未完，保留分段",
                                      excerpt=before[-26:]+" ┆ "+text[:26]))
                elif not cross:
                    merge = (open_end and font and line["box"][1]-last["box"][3] < 1.75*line["size"]
                             and line["box"][0] <= last["box"][0]+line["size"]*1.3)
            if not merge:
                current = dict(id=len(blocks)+1, scope=line["scope"], section=line["section"],
                               role=role, text=text, refs=[])
                blocks.append(current)
            else:
                space = " " if re.search(r"[A-Za-z]$",current["text"]) and re.match("[A-Za-z]",text) else ""
                current["text"] += space+text
            current["refs"].append([p["page"],n])
            line["block"] = current["id"]
            last, last_page = line, p["page"]
    return blocks, links


def validate(record):
    pages, groups = record["pages"], record["tables"]
    expected, actual = set(), []
    for n,p in enumerate(pages,1):
        require(n == p["page"], "页序错误")
        for t in p["tables"]:
            group = groups[t["logical_id"]-1]
            require([n,t["index"]] in group["fragments"], "逻辑表缺失原表")
            expected.update((n,t["index"],j) for j in range(t["header_rows"]+1,len(t["ys"])))
    for g in groups:
        for r in g["rows"]:
            actual.append((r["page"],r["table"],r["row"]))
            if "continued_at" in r:
                actual.append(tuple(r["continued_at"]))
            require(len(r["values"]) == len(g["columns"]), "逻辑列数量异常")
    require(len(actual) == len(expected) and expected == set(actual), "原表数据行遗漏或重复")
    require([ref for b in record["paragraphs"] for ref in b["refs"]] ==
            [[p["page"],n] for p in pages for kind,n in p["order"] if kind=="line"], "正文回查顺序异常")


def analyze(doc, pages):
    assign(doc,pages)
    tables, joins = assemble(pages)
    blocks, prose = paragraphs(pages)
    record = dict(document={k:doc[k] for k in ("id","version_id","title","unit","url","landing_url",
                                                "doc_type","raw_path","raw_sha256")},
                  pages=pages, paragraphs=blocks, tables=tables, table_links=joins, text_links=prose)
    validate(record)
    return record
