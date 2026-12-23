"""从非教师页面的规范化行构建有主题边界的父块，再按完整条款、记录或段落提供子块。"""

from dataclasses import replace
import re

from .pages import compact
from ..chunking import Segment, build_parents, tokens, search_text, TARGET, SOFT


NUM = "一二三四五六七八九十百零〇两"
CHAPTER = re.compile(rf"^第\s*[{NUM}\d\s]+[章节]")
ARTICLE = re.compile(rf"^第\s*[{NUM}\d\s]+条(?![款项])")
TOP = re.compile(rf"^[{NUM}]+(?:\s*[、.．]|\s+)")
SUB = re.compile(rf"^[（(][{NUM}]+[)）]")
NUMBERED = re.compile(r"^\d{1,2}\s*[、.．](?!\d)")
QUESTION = re.compile(r"^(?:\d{1,2}[.．、]|问[：:]).{1,110}[?？]$")
CAPTION = re.compile(r"^(?:附?表\s*[一二三四五\d]+[ .、：:]?|Attached Table \d+|附录[一二三\d])", re.I)
BAD = re.compile(r"[\ufffd\x00-\x08\x0b\x0c\x0e-\x1f\ue000-\uf8ff]|\(cid:\d+\)")
YEAR = re.compile(r"(?<!\d)20\d{2}(?=年)")
LEADER = re.compile(r"^[\u4e00-\u9fff ]{2,6}\s+(?:党委|纪委|副?院长)")
PROGRAM = re.compile(r".{2,36}[（(](?:成都|南充)校区[）)]$")


def heading(doc, b, article):
    """数字是标题的层级。条款内部的分项不能把上位条款截断。"""
    text = b.text
    if b.role in {"person", "contact", "row", "standalone"}:
        return None
    if b.role == "section":
        return 1
    if b.role == "caption":
        return 5
    if QUESTION.match(text):
        return 1
    if CHAPTER.match(text) and len(text) <= 64:
        return 0
    if doc["doc_type"] == "program" and PROGRAM.fullmatch(text):
        return 1
    if re.fullmatch(r"(?:附件|附录)\s*\d+(?:[：:].{1,24})?", text):
        return 0
    if b.role == "heading" and len(text) < 56 and "。" not in text:
        return 1
    if len(text) > 44 or re.search(r"[。！？!?；;]|[：:]\s*[^：:\s]", text):
        return None
    if TOP.match(text):
        return 1
    if article:
        return None
    if SUB.match(text):
        return 2
    if NUMBERED.match(text) and len(text) < 36:
        return 3
    if text.endswith(("：", ":")) and len(text) <= 20:
        return 4
    if doc["topic"] == "student_aid" and text.endswith(("体系", "一览表", "政策简介")):
        return 1
    return None


def base_prefix(doc, page):
    pieces = [doc["unit"], doc["title"], *page.references]
    if doc["topic"] == "library" and doc["page_type"] not in doc["title"]:
        pieces.append(doc["page_type"])
    stamp = doc["published_at"] or page.displayed
    if stamp:
        pieces.append("发布于" + stamp)
    elif doc["updated_at"]:
        pieces.append("更新于" + doc["updated_at"])
    return list(dict.fromkeys(pieces))


def paragraphs(blocks, prefix):
    """较短条文或同一问答先整体保留。长段交给共用的安全切分器。"""
    def section(row):
        return Segment("\n".join(b.text for b in row), row[0].no, row[-1].no)

    complete = section(blocks)
    if tokens(search_text(prefix, complete.text)) <= SOFT:
        yield complete
        return
    buf = []
    budget = tokens(prefix)
    for b in blocks:
        cost = tokens(b.text) + 1
        if buf and budget + cost > TARGET and (
            budget + cost > SOFT or not buf[-1].text.endswith(("：", ":"))
        ):
            yield section(buf)
            buf = []
            budget = tokens(prefix)
        buf.append(b)
        budget += cost
    if buf:
        yield section(buf)


def group(doc, page, stack, buf):
    if not buf:
        return
    first = buf[0]
    labels = base_prefix(doc, page)
    if first.building:
        labels.append(first.building)
    labels.extend(b.text for _, b in stack)
    title = stack[-1][1].no if stack else None
    kind = doc["doc_type"]
    if first.role in {"row", "contact", "person"}:
        kind = {"row": "table", "contact": "contact", "person": "leader"}[first.role]
    elif ARTICLE.match(first.text):
        kind = "article"
        # 长条文重复其上位条件或结论，避免后半段只剩“（四）……”。
        if len(buf) > 1 and len(first.text) <= 140 and tokens(
            search_text(" ｜ ".join(labels), "\n".join(b.text for b in buf))
        ) > SOFT:
            labels.append(first.text)
            title = first.no
            page.removed[title] = "栏目标题"
            buf = buf[1:]
        elif tokens("\n".join(b.text for b in buf)) > TARGET:
            labels.append(ARTICLE.match(first.text).group())
    elif stack and QUESTION.match(stack[-1][1].text):
        kind = "qa"
    elif doc["topic"] == "school_calendar":
        kind = "holiday"
    prefix = " ｜ ".join(labels)
    if first.role in {"row", "contact", "person"} or first.issue:
        records = [Segment(b.text, b.no, b.no, issue=b.issue) for b in buf]
    else:
        records = paragraphs(buf, prefix)
    if first.role == "row":
        # 特长表格行需要切片时，后续片段必须仍能辨认是哪一项工作、哪一个项目。
        pending = []
        for r in records:
            if tokens(search_text(prefix, r.text)) <= SOFT:
                pending.append(r)
                continue
            if pending:
                yield from build_parents(kind, prefix, title, pending)
                pending.clear()
            keys = [s for s in r.text.split(" ｜ ")[:3] if 0 < len(s) <= 35 and not s.startswith("序号：")]
            scoped = " ｜ ".join([prefix, *keys])
            yield from build_parents(kind, scoped, title, [r])
        records = pending
    yield from build_parents(kind, prefix, title, records)


def flagged(doc, b):
    if b.issue:
        return b
    if BAD.search(b.text):
        return replace(b, issue="乱码或异常字符")
    if re.fullmatch(r"详见附件\d*[。.]?", b.text):
        return replace(b, issue="仅指向附件，缺少具体条款")
    # 只标出明显的同一通知预约年份冲突，不把其他年份的政策引用改写成当年。
    years = set(YEAR.findall(doc["title"]))
    if len(years) == 1 and "预约" in b.text and YEAR.match(b.text) and YEAR.match(b.text).group() not in years:
        return replace(b, issue="预约年份与通知标题不一致")
    return b


def prepare(doc, page, as_content=frozenset()):
    """所有正文和结构行均保留原件行号。遇到表格、条款、读者类型和名片边界时换组。"""
    stack, buf, parents = [], [], []
    candidates, used = set(), set()
    article = False
    building = ""

    def flush():
        if buf:
            used.update(h.no for _, h in stack)
        parents.extend(group(doc, page, stack, buf))
        buf.clear()

    for b in page.lines:
        if b.no in page.removed:
            flush()
            continue
        if b.building != building:
            flush()
            stack.clear()
            building = b.building
        b = flagged(doc, b)
        if b.no in page.before_image and len(b.text) <= 20 and (
            b.role == "section" or b.text.endswith(("：", ":"))
        ):
            b = replace(b, issue="短标题紧邻图片，需查看图文原件")
        level = heading(doc, b, article) if not b.issue else None
        if level == 4 and b.no < len(page.lines) and page.lines[b.no].text.endswith(("：", ":")):
            level = 3
        # 连续编号的短名录与同级标题不同，不把下一项误接到上一项名下。
        if level == 3 and b.no < len(page.lines) and NUMBERED.match(page.lines[b.no].text):
            level = None
        if b.role == "text" and b.no < len(page.lines) and page.lines[b.no].role == "columns":
            # 仅实际跟着表格时才将“附表一”等作为表题，目录中的条目仍是正文。
            if len(b.text) <= 85 and (CAPTION.match(b.text) or b.text.endswith((
                "一览表", "记分标准", "计分标准", "见下表。", "授权点", "专业领域", "招生专业", "困难补助项目"
            ))):
                level = 5
                if doc["doc_type"] == "curriculum":
                    flush()
                    stack.clear()
        if level is not None:
            if b.no not in as_content or (stack and stack[-1][0] >= level):
                flush()
            article = False
            while stack and stack[-1][0] >= level:
                stack.pop()
            if b.no not in as_content:
                candidates.add(b.no)
                stack.append((level, b))
                page.removed[b.no] = "栏目标题"
                continue
        if b.role == "standalone":
            flush()
            stack.clear()
        if ARTICLE.match(b.text):
            flush()
            article = True
            stack[:] = [(k, h) for k, h in stack if k <= 1]
        if (buf and (b.table != buf[-1].table or b.role != buf[-1].role
                     or b.issue or buf[-1].issue or b.role == "person"
                     or doc["topic"] == "school_calendar"
                     or (doc["doc_type"] == "leadership" and LEADER.match(b.text)))):
            flush()
        if not b.table and stack and stack[-1][0] == 5 and not buf and parents:
            if parents[-1].kind == "table":
                stack.pop()
        buf.append(b)
    flush()
    # 连续编号可能是名录而非小标题。未提供任何子块上下文的候选项回到正文，
    # 避免丢掉学术期刊名、材料清单等仅一行的有效信息。
    if candidates - used:
        page.removed = {k: v for k, v in page.removed.items() if v != "栏目标题"}
        return prepare(doc, page, as_content | (candidates - used))
    return parents
