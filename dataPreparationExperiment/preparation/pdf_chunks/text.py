"""按文件中的原始阅读顺序消费段落和逻辑表。页码仅作回查，不作为硬切点。"""

import re

from ..chunking import TARGET, SOFT, tokens, search_text
from ..pdf_layout.tables import compact
from ..source import require
from .model import Book, Unit, page_range, context
from . import tables


SIGN = re.compile(r"^(专业负责人|学院主管领导)[（(]签字[）)]")
DATE = re.compile(r"二[〇○零]\S{2}年[一二三四五六七八九十]+月")
COURSE = re.compile(r"^.{1,55}[（(][A-Z0-9]{9,11}[）)]")
SUB = re.compile(r"^([（(][一二三四五六七八九十]+[）)]|\d+[、.．](?!\d)|第[一二三四五六七八九十百\d]+条)")
ATTACHMENT = re.compile(r"^附件\s*\d+[：:]?$|^附件[：:]$")
BREAK = re.compile(r"^第[一二三四五六七八九十百\d]+条")
CAPTION = re.compile(r"(?:专业方向|科目如下|参考书目如下|第一批次复试（第一志愿考生）|调剂开通时间|招生计划|"
                     r"毕业要求对应关系矩阵|学位论文工作流程|期刊分级标准|检测安排及处理办法如下|"
                     r"毕业论文时间安排|复试自选专项技能测试目录)[：:]?$")


def numbering(s):
    """同级编号终止上一小节。长条款也有编号，未必能充当下一节的小标题。"""
    if not SUB.match(s):
        return ""
    if s[0] in "（(":
        return "括号"
    return "条" if s[0] == "第" else "序号"


def events(d):
    emitted = set()
    for page in d["pages"]:
        for kind, idx in page["order"]:
            if kind == "table":
                n = page["tables"][idx-1]["logical_id"]
                yield "table", d["tables"][n-1]
            else:
                n = page["lines"][idx-1]["block"]
                if n not in emitted:
                    emitted.add(n)
                    yield "paragraph", d["paragraphs"][n-1]


def source(book, ids):
    ps = {p for n in ids for p, _ in book.record["paragraphs"][n-1]["refs"]}
    return dict(page_range(ps), paragraphs=ids)


def flow(book):
    """2272 的 PDF 文本层将两侧说明交叉读取。按原图的两个分支及箭头恢复阅读次序。"""
    blocks = book.record["paragraphs"]
    require(len(blocks) == 15 and "转导师" in blocks[0]["text"] and "A523" in blocks[8]["text"],
            "流程图锚点变化")
    book.structural[1] = "流程图标题进入前缀"
    text = "\n".join([
        "转导师申请（每学期开学四周内受理）",
        "1、在研究生院培养工作资料下载中下载“转导师申请表”。若学生发起申请，则填写学生申请用表。若导师发起申请，则填写导师申请用表。",
        "2、同时，学生在研究生系统学籍异动模块发起转导师申请。",
        "导师审核，转出导师、转入导师签字。", blocks[8]["text"],
        "学院审核并登记备案。审核未通过将及时反馈师生。审核通过后，研究生院培养办公室审核并登记备案（进入研究生系统更改）。",
        blocks[-1]["text"],
    ])
    loc = source(book, list(range(2, 16)))
    loc["transcription"] = "流程图"
    book.units.append(Unit("pdf_flow", book.prefix(blocks[0]["text"]), text, ("流程",), loc))


def report_scores(book):
    """2337 第 15 页无独立表头，两个分值夹入名称。按截图把分值移回对应档次。"""
    g = book.record["tables"][0]
    v = g["rows"][-1]["values"]
    original = compact("".join(p["text"] for p in book.record["paragraphs"][42:45]))
    grades = [
        ("B级：获得国家部委、省级主要领导批示（采纳）、被中央办公厅、国务院办公厅信息刊物录用、"
         "入选省重要成果专报、以及被部省级政策、法规、制度制订采纳的人文社科报告；获得中央国企等领导人批示（采纳）的人文社科报告等", "30分/个"),
        ("C级：获得地级市（州，旗）、县（区，县级市）以及省级国企领导批示（采纳）的人文社科报告", "10分/个"),
    ]
    from collections import Counter
    require(v[:2] == ["12", "人文社科报告类"] and
            Counter(original) == Counter("".join(k+s for k, s in grades)), "续表字词发生变化")
    loc = dict(source(book, [43, 44, 45]), transcription="跨页续表", table=1,
               category_row=len(g["rows"]))
    text = "序号：12；成果分类：人文社科报告类\n" + "\n".join(k+"；分值："+s for k, s in grades)
    book.units.append(Unit("pdf_score", tables.group_title(book, g), text, ("表", 1, "12"), loc))


def structural(book, b):
    role, s = b["role"], b["text"]
    if role in ("方案标题", "小标题") or (role == "章节" and len(s) <= 25):
        return "标题进入上下文"
    if role == "表题" and not s.startswith("附件"):
        return "表题或附表目录"
    if ATTACHMENT.fullmatch(s):
        return "附件序号"
    if re.fullmatch(r"[（(]续附表\s*1[）)]", s):
        return "重复的续表标记"
    if SIGN.match(s):
        return "空签字栏"
    if book.meta["doc_type"] == "curriculum" and DATE.fullmatch(compact(s)):
        return "方案落款日期"
    if s == "★":
        return "公文分隔符"
    if b["id"] <= 4 and compact(s) == compact(book.meta["title"]):
        return "文件标题进入上下文"
    return ""


def prose(book, blocks, prefix, topic):
    """连续正文按主题内的自然段合并。保留独立课程介绍与法条，不单独索引标题。"""
    pieces = []
    for b in blocks:
        s = b["text"]
        if book.did == 2607 and b["id"] == 1:
            s = "西南石大艺〔2026〕1 号"
        if book.did == 2607 and b["id"] == 2:
            pieces[-1][0].append(b["id"])
            continue
        # 前页只剩半句的条文标题、电话号码、时刻均接回原条目。
        if pieces and ((b["id"] == 44 and book.did == 2608) or
                       (b["id"] == 28 and book.did == 2508) or
                       (b["id"] == 93 and book.did == 2509) or
                       pieces[-1][2] == "方案正文" or
                       (len(pieces[-1][1]) > 25 and pieces[-1][2] == "章节") or
                       (len(s) < 8 and s.startswith(("的办法", "件为准。", "求》的通知")))):
            pieces[-1][0].append(b["id"])
            pieces[-1][1] += s
        else:
            pieces.append([[b["id"]], s, b["role"]])
    windows = []
    for ids, text, _ in pieces:
        single = bool(COURSE.match(text) or (BREAK.match(text) and len(text) > 24))
        if windows and not single and not windows[-1][2]:
            before = windows[-1][1]
            trial = before + "\n" + text
            # 条款和分项在同一子块内出现时，始终让引导句紧邻第一项。
            cut = (tokens(trial) > TARGET and tokens(before) > 100 and tokens(text) > 40
                   and not before.endswith(("：", ":"))) or tokens(search_text(prefix, trial)) > SOFT
            if not cut:
                windows[-1][0].extend(ids)
                windows[-1][1] = trial
                continue
        windows.append([ids, text, single])
    for ids, text, single in windows:
        kind = "pdf_team" if book.meta["doc_type"] == "team" else "pdf_text"
        if COURSE.match(text):
            kind = "pdf_course_text"
        if blocks[0]["role"] == "注释":
            kind = "pdf_table_note"
        issue = "" if re.search("[A-Za-z\u3400-\u9fff]", text) else "仅数字或符号"
        # 只有一句话就已表达完整事实时，无须在检索前缀再照抄一次。
        before, sep, last = prefix.rpartition("｜")
        heading = before if sep and last == text else prefix
        if tokens(search_text(prefix, text)) > SOFT:
            # 长条款的后半段仍携带主体。前置主题取自本条，不引用其他段落。
            lead = re.split(r"[。：:\n]", text, maxsplit=1)[0]
            if 2 <= len(lead) <= 45:
                heading = context(prefix, lead)
        book.units.append(Unit(kind, heading, text, ("正文", topic), source(book, ids), issue=issue))


def prepare(d):
    book = Book(d)
    if book.did == 2272:
        flow(book)
        book.verify()
        return book
    stream = list(events(d))
    last_scope = ""
    for k, (kind, b) in enumerate(stream):
        if kind != "paragraph":
            continue
        if b["role"] == "方案标题":
            # “完成培养方案规定的……”并非另一个专业。恢复该句和被错误替换的专业名。
            if not re.search(r"培养方案([（(—-].*)?$", b["text"]):
                book.scope_alias[b["scope"]] = last_scope
                stream[k] = kind, dict(b, role="方案正文")
            else:
                last_scope = b["scope"]
        if (k+1 < len(stream) and stream[k+1][0] == "table" and b["role"] == "正文"
                and len(b["text"]) < 36 and CAPTION.search(b["text"])):
            book.captions[stream[k+1][1]["id"]] = b["text"]
            book.structural[b["id"]] = "紧邻表格的题名进入上下文"
    note_titles = {(note["page"], note["line"]): tables.group_title(book, g)
                   for g in d["tables"] for note in g["notes"] if "line" in note}
    blocks, prefix, section, sub = [], "", "", ""
    topic = 0

    def flush():
        nonlocal topic
        if blocks:
            prose(book, blocks, prefix, topic)
            blocks.clear()
            topic += 1

    for kind, b in stream:
        if kind == "table":
            flush()
            if b["id"] not in book.seen:
                tables.emit(book, b)
            sub = ""
            continue
        role, s = b["role"], b["text"]
        if book.did == 2337 and b["id"] in (43, 44, 45):
            flush()
            if b["id"] == 43:
                report_scores(book)
            continue
        if b["id"] in book.structural:
            flush()
            continue
        if book.did == 2509 and s == "缴费操作手册":
            flush()
            section, sub = s, ""
            book.structural[b["id"]] = "操作手册标题进入上下文"
            continue
        if role == "表题" and s.startswith("附件"):
            flush()
            section, sub = "附件", ""
        if book.did in (2609, 2610) and role == "表题" and s.startswith("附件"):
            flush()
            section, sub = s, ""
            book.structural[b["id"]] = "附件标题进入上下文"
            continue
        reason = structural(book, b)
        if reason:
            book.structural[b["id"]] = reason
            if role in ("章节", "小标题", "方案标题"):
                flush()
                if role == "方案标题":
                    section, sub = "", ""
                elif role == "章节":
                    section, sub = s, ""
                else:
                    sub = s
            continue
        if role == "章节":
            flush()
            section = sub = ""
        level = numbering(s)
        if level and numbering(sub) == level:
            flush()
            sub = ""
        if (level and len(s) < 25 and not re.search(r"[。；！？]", s)
                and not section.startswith(("三、成果类别", "附件"))):
            flush()
            sub = s
        title = book.prefix(b["scope"], section, sub)
        if role == "注释":
            title = note_titles.get(tuple(b["refs"][0]), title)
        if title != prefix:
            flush()
            prefix = title
        blocks.append(b)
    flush()
    book.verify()
    return book
