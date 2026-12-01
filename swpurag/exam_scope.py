"""Separate timing, published exam rules and private examination assignments."""

import re

from .admission_paragraphs import _PROCESS_PARAGRAPHS, admission_process_purposes
from .retrieval import mentions_exam_site
from .store import _search_text
from .exam_timing import SUBJECTS, requested_subjects


_SENTENCE = re.compile(r"[。；;？！?!]")
_TICKET = re.compile(r"准考证")
_DOWNLOAD = re.compile(r"下载|打印|开放|开通|发放|放出来|能(?:不能|否)?下(?:吗|[，,、]|$)|白纸|正反|背面|a4")
_PRINTED_TICKET = re.compile(
    r"(?:下载(?:并)?\s*)?(?:已(?:经)?\s*)?打印(?:(?:好|过|出来)?\s*的|版)(?=\s*《?准考证)|"
    r"(?<=准考证)打印[版件]"
)
_ENTRANCE_REQUEST = re.compile(r"(?:进|进入)考场|入场|进场|(?:带|出示|凭).{0,12}(?:证件|身份证|学生证|准考证)")
_CLOCK = r"(?:(?:凌晨|早上|上午|中午|下午|晚上)\s*)?(?:[0-9]{1,2}(?::[0-9]{2}|\s*[点时](?:\s*(?:半|[0-9]{1,2}\s*分))?)|[一二三四五六七八九十]{1,3}\s*[点时](?:半)?)"
_DAY = r"(?:(?:20[0-9]{2})\s*年\s*)?[0-9]{1,2}\s*月\s*[0-9]{1,2}\s*[日号]"
_OPENING_TIME = re.compile(rf"(?:{_DAY}(?:\s*{_CLOCK})?|{_CLOCK})")
_EXACT_OPENING = re.compile(
    r"具体|确切|准时|哪(?:一)?天|几号|几点|何日|(?:什么时候|何时)(?:开放|放出|开通)|"
    r"(?:开放|放出|开通).{0,8}(?:什么时候|何时)"
)
_SCORE_QUERY = re.compile(
    r"查分|出分|成绩查询|(?:查询|查看|查|公布|发布|出)(?:初试)?成绩|查(?:初试)?分数|"
    r"初试成绩.{0,32}(?:公布|发布|出来|什么时候|何时|哪天|几号|几点|哪里|在哪|能查|怎么查)"
)
_SCORE_TIMING = re.compile(r"何时|什么时候|什么时间|哪(?:一)?天|几(?:月|号|点)|日期|时刻|开放时间|出分时间")
_PERSONAL_SEATING = re.compile(
    r"(?:个人|本人|我的|我).{0,48}(?:分(?:配)?到|分在).{0,12}(?:考场|考室)|"
    r"(?:哪(?:一|个|间|号)?|哪个|哪间)(?:考场|考室)|(?:座号|座位号)|坐(?:在)?第?几(?:号|座|排)|"
    r"(?:我|本人).{0,24}(?:分(?:配)?到|分在).{0,12}(?:楼|教室)"
)
_EXAM_CONTEXT = re.compile(r"初试|报考点|准考证|硕士|考研|研考|(?<![0-9])5110(?![0-9])")
_OTHER_SCORE_TASK = re.compile(r"分数线|复查|复核")
_OTHER_SCORE_STAGE = re.compile(r"复试|总成绩")
_CHARTER_CONTEXT = re.compile(r"西南石油大学|西油|我校|本校|(?<![0-9])10615(?![0-9])")
_SITE_SEATING_GUIDE = re.compile(r"登[录陆][“\"]研招网[”\"]查询考试信息[,，]下载并打印准考证")
_SITE_TICKET_GUIDE = re.compile(r"打印准考证时间[:：].*考前(?:10|十)天左右.*研招网.*下载并打印准考证")
_SITE_GUIDE_EXCERPT = re.compile(r"登[录陆][“\"]研招网[”\"]查询考试信息[^。]*准考证。?")
_STEP_PARAGRAPHS = {
    **_PROCESS_PARAGRAPHS,
    "ticket_download": re.compile(r"准考证打印时间:.*考前.*左右.*研招网.*自行下载打印.*a4幅面白纸"),
    "initial_scores": re.compile(r"考生初试成绩相关信息见我校研究生院网站通知"),
    "personal_seating": re.compile(r"考生须到报考点指定的考场考试"),
}
_SITE_PARAGRAPHS = {"personal_seating": _SITE_SEATING_GUIDE, "ticket_download": _SITE_TICKET_GUIDE}


def exam_question(question):
    """Identify explicit steps without mixing score release, entry or private records."""
    query = _search_text(question)
    sections = _SENTENCE.split(query)
    # 「带打印的准考证」问的是携带证件。仅在真正询问下载或打印时才加入这一事项。
    ticket_parts = [part for part in sections if _TICKET.search(part)
                    and _DOWNLOAD.search(_PRINTED_TICKET.sub("", part))]
    printed_entry = any(_PRINTED_TICKET.search(part) and _ENTRANCE_REQUEST.search(part) for part in sections)
    score_parts = [part for part in sections if _SCORE_QUERY.search(part) and not _OTHER_SCORE_TASK.search(part)
                   and ("初试成绩" in part or not _OTHER_SCORE_STAGE.search(part))]
    personal_seating = bool(_EXAM_CONTEXT.search(query) and _PERSONAL_SEATING.search(query))
    subjects = requested_subjects(query)
    if not (ticket_parts or score_parts or personal_seating or printed_entry or subjects):
        return None

    purposes = ['first_exam_date', 'subject_schedule'] if subjects else []
    if ticket_parts:
        purposes.append("ticket_download")
    if score_parts:
        purposes.append("initial_scores")
    if personal_seating:
        purposes.append("personal_seating")
    # 复合问句仍为另问到的初试日期、入场证件或复试指引保留其原文。
    for purpose in admission_process_purposes(query):
        if purpose == "entrance_documents" and (personal_seating or ticket_parts):
            if not (printed_entry or re.search(r"身份证|学生证|带.{0,6}证件|出示.{0,6}证件|入场证件", query)):
                continue
        purposes.append(purpose)

    # 用原问句的日期表述说明所缺的是开放时刻，避免从初试日期倒推。
    download_time = next((match[0] for part in _SENTENCE.split(question) if _search_text(part) in ticket_parts
                          and (match := _OPENING_TIME.search(part))), None)
    precise_download = bool(download_time or any(_EXACT_OPENING.search(part) for part in ticket_parts))
    score_timing = any(_SCORE_TIMING.search(part) or _OPENING_TIME.search(part) for part in score_parts)
    seat_source = "exam_site" if mentions_exam_site(query) else "admission_unit" if _CHARTER_CONTEXT.search(query) else ""
    return {"purposes": tuple(dict.fromkeys(purposes)), "precise_download": precise_download, "download_time": download_time,
            "score_timing": score_timing, "seat_source": seat_source, 'schedule_subjects': subjects}


def exam_candidates(rows, purposes, *, seat_source=None, ticket_source=None, schedule_subjects=()):
    """Match each requested step to its applicable charter or test-center guide."""
    relevant = [(row, re.sub(r"\s+", "", _search_text(row["text"]))) for row in rows
                if (row.get("role") == "admission_unit" and "招生章程" in row["title"])
                or (row.get("role") == "exam_site" and "5110" in row["title"])]
    for purpose in purposes:
        matches = []
        for row, text in relevant:
            role = row["role"]
            if purpose == 'subject_schedule':
                if role == 'admission_unit' and any(SUBJECTS[name].search(text) for name in schedule_subjects):
                    matches.append(row)
                continue
            if purpose == "personal_seating" and seat_source is not None and role != seat_source:
                continue
            if purpose == "ticket_download" and ticket_source is not None and role != ticket_source:
                continue
            if role == "exam_site":
                guide = _SITE_PARAGRAPHS.get(purpose)
                if guide is not None and guide.search(text):
                    matches.append(row)
            elif _STEP_PARAGRAPHS[purpose].search(text):
                matches.append(row)
        yield purpose, matches


def exam_step_sentences(row, purpose):
    if purpose == "personal_seating" and row["role"] == "exam_site":
        # 查个人考场只摘考点的查询指引，同段约十天的打印说明属于另一环节。
        match = _SITE_GUIDE_EXCERPT.search(row["text"])
        return [match[0]] if match else []
    return re.findall(r"[^。]+(?:。|$)", row["text"])
