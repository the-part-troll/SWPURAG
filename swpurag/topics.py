"""Identify the evidence domains explicitly addressed by a question."""

from datetime import datetime, timedelta, timezone
import re


_LIBRARY = re.compile(
    r"图书馆|总馆|分馆|一期(?:馆|图书馆)|二期(?:馆|图书馆)|借还|续借|借书|还书|借阅|"
    r"阅览(?:室|区)|闭馆|开馆|馆藏|明辨楼|(?:一期|二期).{0,8}(?:开放|关门|几点开)"
)
_PROGRAM = re.compile(r"(?<![a-zA-Z0-9])\d{4}[a-zA-Z0-9]{2}(?![a-zA-Z0-9])")
_ADMISSIONS = re.compile(
    r"招生|研究生考试|硕士|考研|初试|复试|研招|统考|报考|报名|报考点|推免|招生章程|"
    r"全日制|拟招|学费|同等学力|" + _PROGRAM.pattern
)
_ADMISSION_ACTION = re.compile(r"报名|报考|招生|初试|复试分数|研招|统考|拟招|学费|考哪|考什么|考点|推免")
_ADMISSION_ARRANGEMENT = re.compile(
    r"(?:初试|复试)[^。？！?]{0,64}(?:日期|时间|哪[一两几]?天|哪一年|哪年|几月|几号|何时|什么时候|哪栋楼|地点)"
)
_EXAM_SUBJECT = re.compile(r"(?:第[一二三四1234][门科]|专业课|科目).{0,8}(?:考啥|考什么|考哪|是啥|是什么)")
_CALENDAR = re.compile(r"放[^。？！；，,?]{0,8}假|放(?:哪[几一]?|几)天|调休|补课|补班|教学日历|(?:还是|还在).{0,20}假期")
_TEACHING = re.compile(r"上课|上班|有(?:没有)?课|没课|课表|课程|补哪天|补星期|补周几|还在假期|休假")
_HOLIDAY_QUESTION = re.compile(
    r"(?:国庆|中秋|元旦|春节|清明|劳动节|五一|端午|寒假|暑假).{0,12}"
    r"(?:怎么[休放]|如何[休放]|休几天|休哪几天|哪天开始休|从哪天放到哪天|休到几号|什么时候休)"
)
_DATE_TEXT = r"(?:(?:(?:19|20)\d{2}\s*年)?\s*\d{1,2}\s*月\s*\d{1,2}\s*[日号]?|(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2})"
_DATE_PREFIX = re.compile(r"\s*" + _DATE_TEXT + r"\s*")
_RELATIVE_DAY = {"前天": -2, "昨天": -1, "昨晚": -1, "今天": 0, "今晚": 0, "今日": 0,
                 "明天": 1, "明晚": 1, "后天": 2}
_SHARED_DAY = re.compile(_DATE_TEXT + "|" + "|".join(_RELATIVE_DAY))
_YEAR_REFERENCE = re.compile(r"(?<!\d)\d{4}\s*年|前年|去年|今年|明年|后年")
_SAME_DAY = re.compile(r"同一天|同一日|同日|那天|当日|当天")
_RANGE_END = re.compile(r"\s*(?:至|到|[-–—~～])\s*\d")
_DEPENDENT_HOLIDAY = re.compile(r"(?:放假|假期)(?:的)?(?:时候|时|期间)\s*$")
_OWN_SCHEDULE = re.compile(r"平时|平常|常规|平日|通常|周[一二三四五六日天]|星期[一二三四五六日天]|周末")
_ASK_DATE_RANGE = re.compile(r"从哪天|哪[一两几]天|哪两个|哪天|几天|几号|从何|什么时候|起止|哪周")
_BREAK = re.compile(r"([。？！?!；;，,])|(?:另外|还有|以及|同时)(?=.{2,})|"
                    r"(?:和|那)(?=(?:成都|南充)?.{0,6}图书馆|学校.{0,8}(?:放假|调休|上课))")
_IMPLICIT_QUESTION_BREAK = re.compile(
    r"(?<=[吗嘛])(?=\s*(?:学校|全校|校级|西南石油大学|"
    r"(?:(?:成都|南充)(?:校区)?)?(?:一期|二期)?(?:图书馆|总馆|分馆)))"
)
_CLAUSE = re.compile(r"([。？！?!；;])")


def _explicit_topic(fragment, has_library, catalog_question, calendar_context, admission_request):
    if _LIBRARY.search(fragment):
        return "library"
    if has_library and _DEPENDENT_HOLIDAY.search(fragment):
        return None
    if _CALENDAR.search(fragment) or _HOLIDAY_QUESTION.search(fragment):
        return "school_calendar"
    if _ADMISSIONS.search(fragment) and (_ADMISSION_ACTION.search(fragment) or not has_library or admission_request):
        return "admissions"
    if catalog_question and (_PROGRAM.search(fragment) or _EXAM_SUBJECT.search(fragment)):
        return "admissions"
    if calendar_context and _TEACHING.search(fragment):
        return "school_calendar"
    return None


def _single_shared_day(question):
    dates = list(_SHARED_DAY.finditer(question))
    if len(dates) == 1 and not _RANGE_END.match(question, dates[0].end()):
        return dates[0].group().strip()
    return None


def _match_month_day(day):
    if day in _RELATIVE_DAY:
        today = datetime.now(timezone(timedelta(hours=8))).date()
        anchor = today + timedelta(days=_RELATIVE_DAY[day])
        return f"{anchor.month}月{anchor.day}日"
    month, day_of_month = re.findall(r"\d+", day)[-2:]
    return f"{month}月{day_of_month}日"


def _share_calendar_day(questions):
    school, library = questions.get("school_calendar"), questions.get("library")
    if not school or not library:
        return questions
    for origin, recipient in (("school_calendar", "library"), ("library", "school_calendar")):
        text = questions[recipient]
        anchor = _single_shared_day(questions[origin])
        # 本子问自带日期或独立时段时，保留它的范围。
        if (not anchor or _SHARED_DAY.search(text) or _OWN_SCHEDULE.search(text)
                or (recipient == "school_calendar" and _ASK_DATE_RANGE.search(text))):
            continue
        if not _YEAR_REFERENCE.search(text):
            questions[recipient] = anchor + " " + text
        elif _SAME_DAY.search(text):
            # 「去年同一天」只继承月日，年份仍由本子问的表达决定。
            questions[recipient] = _SAME_DAY.sub(_match_month_day(anchor), text, count=1)
    return questions


def topic_questions(question):
    """Separate explicit cross-topic clauses and retain nearby context."""
    groups = {}
    pending = []
    last = None
    has_library = bool(_LIBRARY.search(question))
    for clause in _CLAUSE.split(question):
        # 代码和学习方式也可描述图书馆读者，须有明确的科目问法才单独路由。
        catalog_question = bool(_PROGRAM.search(clause) and "全日制" in clause and _EXAM_SUBJECT.search(clause))
        calendar_context = bool(re.search(r"学校|全校|校级|中秋|国庆|调休", clause) or _SHARED_DAY.search(clause))
        # 请求和招生事项可以被逗号分开，图书馆问法中的时间词不激活招生背景。
        admission_request = any(not _LIBRARY.search(match[0]) for match in _ADMISSION_ARRANGEMENT.finditer(clause))
        fragments = [fragment for part in _BREAK.split(clause)
                     if part for fragment in _IMPLICIT_QUESTION_BREAK.split(part) if fragment]
        labels = [_explicit_topic(fragment, has_library, catalog_question, calendar_context, admission_request)
                  for fragment in fragments]
        for i, (fragment, label) in enumerate(zip(fragments, labels)):
            # 逗号隔开的日期若紧跟馆舍问句，则归到该馆舍所在主题。
            next_label = next((topic for topic in labels[i + 1:] if topic), None)
            if not label and next_label in {"library", "school_calendar"} and _DATE_PREFIX.fullmatch(fragment):
                label = next_label
            topic = label or last
            if topic is None:
                pending.append(fragment)
                continue
            groups.setdefault(topic, []).extend(pending + [fragment])
            pending.clear()
            last = topic
    if len(groups) > 1:
        questions = {topic: "".join(parts).strip("，,；;。 ") for topic, parts in groups.items()}
        return _share_calendar_day(questions)
    topic = next(iter(groups), "admissions")
    # 保留单主题的整句。招生弱词和馆舍同时出现时沿用原有馆舍优先规则。
    if _LIBRARY.search(question):
        topic = "library"
    return {topic: question}


def interleave_hits(groups, limit):
    """Give each participating theme a slot before adding lower ranks."""
    hits = {}
    # 各主题轮流取一个结果，使共享的数量上限尽可能覆盖每个主题。
    for index in range(max(map(len, groups), default=0)):
        for group in groups:
            if index < len(group):
                row = group[index]
                hits.setdefault(row["chunk_id"], row)
                if len(hits) == limit:
                    return list(hits.values())
    return list(hits.values())
