"""Identify the evidence domains explicitly addressed by a question."""

from datetime import datetime, timedelta, timezone
import re

from .date_text import expand_day_lists
from .exam_timing import requested_subjects
from .public_services import service_topic
from .contacts import is_contact_question


_LIBRARY = re.compile(
    r"图书馆|总馆|分馆|一期(?:馆|图书馆)|二期(?:馆|图书馆)|借还|续借|借书|还书|借阅|"
    r"阅览(?:室|区)|闭馆|开馆|馆藏|明辨楼|纸[本质]标准规范|查收查引|(?:一期|二期).{0,8}(?:开放|关门|几点开)"
)
_PROGRAM = re.compile(r"(?<![a-zA-Z0-9])\d{4}[a-zA-Z0-9]{2}(?![a-zA-Z0-9])")
_ADMISSIONS = re.compile(
    r"招生|研究生考试|硕士|考研|研考|初试|复试|研招|统考|报考|报名|报考点|推免|招生章程|"
    r"全日制|拟招|学费|同等学力|" + _PROGRAM.pattern
)
_ADMISSION_ACTION = re.compile(r"报名|报考|招生|初试|复试分数|研招|统考|拟招|学费|考哪|考什么|考点|推免")
_ADMISSION_ARRANGEMENT = re.compile(
    r"(?:初试|复试)[^。？！?]{0,64}(?:日期|时间|哪[一两几]?天|哪一年|哪年|几月|几号|何时|什么时候|哪栋楼|地点)"
)
_EXAM_SUBJECT = re.compile(r"(?:第[一二三四1234][门科]|专业课|科目).{0,8}(?:考啥|考什么|考哪|是啥|是什么)")
_CALENDAR = re.compile(r"放[^。？！；，,?]{0,8}假|放(?:哪[几一]?|几)天|调休|补课|补班|教学日历|轮休|报到注册|正式行课|(?:还是|还在).{0,20}假期")
_TEACHING = re.compile(r"上课|上班|有(?:没有)?课|没课|课表|课程|补哪天|补星期|补周几|还在假期|休假")
_HOLIDAY_QUESTION = re.compile(
    r"(?:国庆|中秋|元旦|春节|清明|劳动节|五一|端午|寒假|暑假).{0,12}"
    r"(?:怎么[休放]|如何[休放]|休几天|休哪几天|哪天开始休|从哪天放到哪天|休到几号|什么时候休)"
)
_DATE_TEXT = r"(?:(?:(?:19|20)\d{2}\s*年)?\s*\d{1,2}\s*月\s*\d{1,2}\s*[日号]?|(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2})"
_ABSOLUTE_DAY = re.compile(_DATE_TEXT)
_DATE_PREFIX = re.compile(r"\s*" + _DATE_TEXT + r"\s*")
_RELATIVE_DAY = {"前天": -2, "昨天": -1, "昨晚": -1, "今天": 0, "今晚": 0, "今日": 0,
                 "明天": 1, "明晚": 1, "后天": 2}
_SHARED_DAY = re.compile(_DATE_TEXT + "|" + "|".join(_RELATIVE_DAY))
_EXPLICIT_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?:\s*年|(?=[-/.]\d{1,2}[-/.]\d{1,2}))")
_YEAR_REFERENCE = re.compile(_EXPLICIT_YEAR.pattern + r"|前年|去年|今年|明年|后年")
_SAME_DAY = re.compile(r"同一天|同一日|同日|那天|当日|当天")
_SAME_DAYS = re.compile(r"这两[天日]|那两[天日]|这两个(?:日期|日子)|上述(?:两天|两个日期)")
_RANGE_END = re.compile(r"\s*(?:至|到|[-–—~～])\s*\d")
_DEPENDENT_HOLIDAY = re.compile(r"(?:放假|假期)(?:的)?(?:时候|时|期间)\s*$")
_OWN_SCHEDULE = re.compile(r"平时|平常|常规|平日|通常|周[一二三四五六日天]|星期[一二三四五六日天]|周末")
_ASK_DATE_RANGE = re.compile(r"从哪天|哪[一两几]天|哪两个|哪天|几天|几号|从何|什么时候|起止|哪周")
_BREAK = re.compile(r"([。？！?!；;，,])|(?:另外|还有(?!多少|几|什么|哪些)|以及|同时)(?=.{2,})|"
                    r"(?:和|那(?![天日]|两[天日]))(?=(?:成都|南充)?.{0,6}图书馆|学校.{0,8}(?:放假|调休|上课))")
_IMPLICIT_QUESTION_BREAK = re.compile(
    r"(?<=[吗嘛])(?=\s*(?:学校|全校|校级|西南石油大学|"
    r"(?:(?:成都|南充)(?:校区)?)?(?:一期|二期)?(?:图书馆|总馆|分馆)))"
)
_CLAUSE = re.compile(r"([。？！?!；;])")
_DATE_CHOICE = re.compile(r"(?:哪(?:一|几)?[天日]|哪些)(?:更)?(?:合适|方便|可以|能|去|满足)|(?:选|挑)(?:哪(?:一)?|一个)[天日个]?")
_SCHOOL_FREE = r"(?:不用|不必|无需)上课|(?:学校|全校|校级)(?:那天|当天)?放假"
_LIBRARY_OPEN = r"开门|开馆|开放"
_JOINT_VISIT = re.compile(
    rf"(?:{_SCHOOL_FREE})[^。！？!?；;]{{0,24}}(?:又|也|且|同时)[^。！？!?；;]{{0,12}}(?:{_LIBRARY_OPEN})|"
    rf"(?:{_LIBRARY_OPEN})[^。！？!?；;]{{0,24}}(?:又|也|且|同时)[^。！？!?；;]{{0,12}}(?:{_SCHOOL_FREE})"
)


def _explicit_topic(fragment, has_library, catalog_question, calendar_context, admission_request):
    if is_contact_question(fragment):
        return "contacts"
    if _LIBRARY.search(fragment):
        return "library"
    service = service_topic(fragment)
    if service:
        return service
    if has_library and re.search(r'前一晚|考前一天|前一天', fragment) and re.search(r'留到|待到|来得及|能去|开放', fragment):
        return 'library'
    if requested_subjects(fragment):
        return 'admissions'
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


def _absolute_days(question):
    dates = list(_ABSOLUTE_DAY.finditer(question))
    # 范围起止不是两个独立备选日期。
    if any(_RANGE_END.match(question, day.end()) for day in dates):
        return []
    return [day.group().strip() for day in dates]


def _shared_year(question, dates):
    years = set(_EXPLICIT_YEAR.findall(question))
    return next(iter(years)) + "年 " if len(years) == 1 and not _YEAR_REFERENCE.search(dates) else ""


def _joint_visit_questions(question):
    if not (_LIBRARY.search(question) and _JOINT_VISIT.search(question) and _DATE_CHOICE.search(question)):
        return None
    dates = _absolute_days(question)
    if len(dates) < 2:
        return None
    # 择日条件涉及校级上课和馆舍开放。校级子问只查安排，无需推断个人课表。
    date_text = "、".join(dates)
    school = _shared_year(question, date_text) + date_text + "学校分别放假还是正常上课？"
    return {"school_calendar": school, "library": question}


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
        # 本子问自带日期或独立时段时，保留它的范围。
        if (_SHARED_DAY.search(text) or _OWN_SCHEDULE.search(text)
                or (recipient == "school_calendar" and _ASK_DATE_RANGE.search(text))):
            continue
        origin_text = questions[origin]
        if _SAME_DAYS.search(text):
            # 同一组日期只在明确指代两个独立日期时继承。
            days = _absolute_days(origin_text)
            if len(days) == 2:
                if _YEAR_REFERENCE.search(text):
                    days = [_match_month_day(day) for day in days]
                date_text = "、".join(days) + " " + text
                questions[recipient] = _shared_year(origin_text, date_text) + date_text
            continue
        anchor = _single_shared_day(origin_text)
        if not anchor:
            continue
        if not _YEAR_REFERENCE.search(text):
            questions[recipient] = anchor + " " + text
        elif _SAME_DAY.search(text):
            # 「去年同一天」只继承月日，年份仍由本子问的表达决定。
            questions[recipient] = _SAME_DAY.sub(_match_month_day(anchor), text, count=1)
    # 馆舍子问有自己的月日时，只补问句共享的明确年份，不替换月日。
    library = questions["library"]
    if _ABSOLUTE_DAY.search(library):
        questions["library"] = _shared_year(school, library) + library
    return questions


def _share_admission_calendar_day(questions):
    school = questions.get('school_calendar', '')
    admissions = questions.get('admissions', '')
    if school and admissions and _SAME_DAY.search(school) and not _SHARED_DAY.search(school):
        # 招生年度并非查询日期。仅继承明确且唯一的月日，多个日期留给用户澄清。
        anchor = _single_shared_day(admissions)
        if anchor and not _YEAR_REFERENCE.search(school):
            questions['school_calendar'] = anchor + ' ' + school
    return questions


def _faculty_reference(fragment, names):
    """A known name in ordinary prose is not automatically a person request."""
    intent=re.search(r'老师|教师|教授|导师|讲师|研究|邮箱|电话|简介|介绍|是谁|是什么人|职称|任职|经历|毕业|教育|成果|论文|项目|课程|授课|教学|教什么|工作|办公室|哪个学院|招收|招生名额',fragment)
    for name in names:
        if name not in fragment:
            continue
        if fragment.strip(' ，,。？！?!；;')==name:
            return True
        if intent and (re.search(re.escape(name)+r'\s*(?:(?:(?:19|20)\d{2}\s*年(?:度)?|今年|明年|去年|后年)\s*)?(?:老师|教师|教授|导师|讲师|的|是|有|还|能|会|可|主要|研究|邮箱|电话|简介|职称|任职|毕业|教育|成果|授课|教学|办公|在哪|从事|做什么|现在|目前|担任|工作|教|招生|招收)',fragment)
                       or re.search(r'(?:老师|教师|教授|导师|讲师)'+re.escape(name),fragment)):
            return True
    return False


def topic_questions(question, *, faculty_names=()):
    """Separate explicit cross-topic clauses and retain nearby context."""
    question = expand_day_lists(question)
    if questions := _joint_visit_questions(question):
        return questions
    groups = {}
    pending = []
    last = None
    has_library = bool(_LIBRARY.search(question))
    for clause in _CLAUSE.split(question):
        # 代码和学习方式也可描述图书馆读者，须有明确的科目问法才单独路由。
        catalog_question = bool(_PROGRAM.search(clause) and "全日制" in clause and _EXAM_SUBJECT.search(clause))
        calendar_context = bool(re.search(r"学校|全校|校级|中秋|国庆|调休", clause) or _SHARED_DAY.search(clause))
        # 请求和招生事项可以被逗号分开，图书馆问法中的时间词不激活招生背景。
        admission_request = bool(requested_subjects(question)) or any(
            not _LIBRARY.search(match[0]) for match in _ADMISSION_ARRANGEMENT.finditer(clause))
        fragments = [fragment for part in _BREAK.split(clause)
                     if part for fragment in _IMPLICIT_QUESTION_BREAK.split(part) if fragment]
        from .college_info import is_college_question
        labels = [('faculty' if _faculty_reference(fragment,faculty_names) and re.search(r'教师|老师|教授|导师|研究方向|邮箱|电话',fragment) else
                   'contacts' if is_contact_question(fragment) else
                   'college_info' if is_college_question(fragment) else
                   'faculty' if _faculty_reference(fragment,faculty_names) else
                   _explicit_topic(fragment, has_library, catalog_question, calendar_context, admission_request))
                  for fragment in fragments]
        for i, label in enumerate(labels):
            if (label == 'faculty' and i > 0 and 'college_info' in labels[:i]
                    and any('学位点' in fragment or '学位授权' in fragment for fragment in fragments[:i])
                    and not re.search(r'教师|老师|教授|导师', fragments[i])
                    and not any(name in fragments[i] for name in faculty_names)):
                labels[i] = 'college_info'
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
        return _share_admission_calendar_day(_share_calendar_day(questions))
    topic = next(iter(groups), "admissions")
    # 保留单主题的整句。招生弱词和馆舍同时出现时沿用原有馆舍优先规则。
    if _LIBRARY.search(question) and topic != "contacts":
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
