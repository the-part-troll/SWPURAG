"""Filter school calendar paragraphs by the dates and arrangements they cover."""

from datetime import date, datetime, timedelta, timezone
import re

from .date_text import expand_day_lists

from .retrieval import rank_candidates
from .store import _search_text


_HOLIDAYS = {
    "中秋": "中秋节", "国庆": "国庆节", "元旦": "元旦", "春节": "春节", "清明": "清明节",
    "五一": "劳动节", "劳动节": "劳动节", "端午": "端午节", "寒假": "寒假", "暑假": "暑假", "暑期": "暑假",
}
_HOLIDAY = re.compile("|".join(_HOLIDAYS))
_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})\s*年")
_YEAR_LIST = re.compile(r"(?<!\d)(?:(?:19|20)\d{2}\s*年?\s*(?:和|及|与|、|,|/|还有)\s*)+(?:19|20)\d{2}\s*年")
_FULL_DATE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?:\s*年\s*|[-/.])(\d{1,2})(?:\s*月\s*|[-/.])(\d{1,2})\s*[日号]?(?!\d)")
_MONTH_DAY = re.compile(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?(?!\d)")
_RELATIVE = {"前天": -2, "昨天": -1, "今天": 0, "今日": 0, "明天": 1, "后天": 2}
_CLASS = re.compile(r"调休|上课|上班|有(?:没有)?课|没课|补课|补班|课表|课程")
_HOLIDAY_DATES = re.compile(r"放.{0,8}假|怎么放|放(?:哪[几一]?|几)天|假期|暑假|暑期|轮休|休假|休几天|休哪几天|哪天开始休|休到几号|从哪天放到哪天")
_UNKNOWN_YEAR = re.compile(r'(?:忘记|忘了|不记得|不清楚|不知道|不确定)[^。？！?]{0,24}(?:哪一年|哪年|哪个学年|年份)')
_TERM_START = re.compile(r'报到|注册|行课|开学')
_MAKEUP_DATES = re.compile(r"补课|补班|调休.{0,12}(?:哪些|哪天|几号|哪几天|哪两个|周末|上课|上班)")
_SCHEDULE = re.compile(r"课表|课程|补.{0,8}(?:的课|星期几|周几)|(?:具体|哪[一门些])[^？?。]{0,8}上什么课")
_NOTICE = re.compile(r"通知|公告|通告")
_PERSONAL_CLASS = re.compile(
    r"(?:我|本人|我们班|上午|下午|晚上|第[一二三四五六七八九十\d]+节)[^，。！？!?]{0,10}"
    r"(?:有(?:没有)?课|没课|上(?:什么|哪门|哪节)?课)"
)
_COLLEGE = re.compile(r"学院|院系|专业|班级|年级|校区")


def _query_dates(text, today):
    text = expand_day_lists(text)
    full = [date(*map(int, match.groups())) for match in _FULL_DATE.finditer(text)]
    years = {day.year for day in full} | {int(year) for year in _YEAR.findall(text)}
    # 多个年份共用一个“年”时，每个年份都属于询问范围。
    years.update(int(year) for group in _YEAR_LIST.findall(text) for year in re.findall(r"(?:19|20)\d{2}", group))
    default_year = next(iter(years)) if len(years) == 1 else today.year
    other = _FULL_DATE.sub(" ", text)
    partial = [date(default_year, *map(int, match.groups())) for match in _MONTH_DAY.finditer(other)]
    relative = [today + timedelta(days=offset) for name, offset in _RELATIVE.items() if name in text]
    dates = sorted({day.isoformat() for day in full + partial + relative})
    source = "explicit" if full or (partial and years) else "assumed_year" if partial else "relative" if relative else None
    return dates, years | {int(day[:4]) for day in dates} or {today.year}, source


def search_calendar(store, question, limit, *, ranker=None, trace=None, today=None):
    query = _search_text(question)
    today = today or datetime.now(timezone(timedelta(hours=8))).date()
    holidays = list(dict.fromkeys(_HOLIDAYS[name] for name in _HOLIDAY.findall(query)))
    scope = {"topic": "school_calendar", "holidays": holidays, "unsupported": []}
    if _UNKNOWN_YEAR.search(query) and not _YEAR.search(query):
        scope['clarification'] = '请提供截图或通知对应的年份，或能识别该通知的标题、链接等信息。'
        return [], scope
    audiences = [name for name, pattern in (('学生', r'学生|本科生|研究生'), ('教职工', r'教职工|轮休'))
                 if re.search(pattern, query)]
    if audiences:
        scope['audiences'] = audiences
    try:
        dates, years, source = _query_dates(query, today)
    except ValueError:
        scope["clarification"] = "请提供有效的公历日期。"
        return [], scope
    if len(years) > 1 and (dates or len(holidays) != 1):
        scope["clarification"] = "请逐年查询，或说明各个假期分别对应哪一年。"
        return [], scope
    scope.update(year=next(iter(years)) if len(years) == 1 else None,
                 date=dates[0] if len(dates) == 1 else None, date_source=source)
    if not dates and re.search(r'那天|当天|同一天|当日|同日', query):
        # 上游只传递唯一日期。仍留有指代时，不从假期名称推断是哪一天。
        scope['clarification'] = '请明确校级安排子问中的“那天”指哪一个公历日期。'
        return [], scope
    if len(dates) > 1:
        scope["dates"] = dates
    if len(years) > 1:
        # 只有一个节日且未另指定日历日期时，可逐年独立核对该节日。
        scope["years"] = sorted(years)
    gaps = scope["unsupported"]
    schedule_question = bool(_SCHEDULE.search(query))
    notice_lookup = schedule_question and len(dates) == len(holidays) == 1 and bool(_NOTICE.search(query))
    if _PERSONAL_CLASS.search(query):
        scope["personal_timetable"] = True
        gaps.append("只查到校级安排，缺少个人课表，无法确认你所问时段是否有课。请查看教务系统中的本人课表。")
    schedule_gap = "现有校级通知未说明补哪天的课或具体课表，请查阅教务通知或所在学院的安排。"
    if schedule_question and not notice_lookup:
        gaps.append(schedule_gap)
    if _COLLEGE.search(query):
        gaps.append("现有资料无法确认所问学院、校区或班级是否另有安排，请查阅对应单位通知。")

    class_question = bool(_CLASS.search(query))
    holiday_question = bool(_HOLIDAY_DATES.search(query))
    makeup_only = class_question and not holiday_question and bool(_MAKEUP_DATES.search(query))
    candidates = []
    named_notice_context = []
    date_in_notice = False
    covered_days = set()
    covered_holidays = set()
    for row in store.current_chunks(topic="school_calendar"):
        period = row["locator"]["calendar_scope"]
        name = period["holiday"]
        if audiences and period.get('audience') and period['audience'] not in audiences:
            continue
        if period["year"] not in years or not dates and holidays and name not in holidays:
            continue
        makeup = period["makeup_dates"]
        if dates:
            days = [day for day in dates if day in makeup
                    or (not makeup_only and period["effective_from"] <= day <= period["effective_to"])]
            if notice_lookup:
                named_notice_context.append(row)
                date_in_notice = date_in_notice or bool(days)
            # 问某日是不是指定假期时，也可以用已知起止判断该日是否在范围外。
            if len(dates) == 1 and holidays and name in holidays and holiday_question and not makeup_only:
                days = dates
            if not days:
                continue
            covered_days.update(days)
        elif ((makeup_only or class_question and not holiday_question) and not makeup and not _TERM_START.search(query)
              or not holidays and not _MAKEUP_DATES.search(query)):
            continue
        covered_holidays.add((period["year"], name))
        candidates.append(row)

    if named_notice_context and not date_in_notice:
        # 用户明确在核对哪份通知时，保留它作为范围依据，但该日期仍没有课表证据。
        candidates = named_notice_context
        notice_year = next(iter(years))
        covered_holidays.add((notice_year, holidays[0]))
        day = dates[0]
        scope["notice_schedule_gap"] = day
        gaps.append(f"已归档的{notice_year}年{holidays[0]}校级通知未规定{day}是否需要补课或补哪天的课，"
                    "也无法据此确定你的个人课表。请查看教务系统中的本人课表或所在学院的安排。")
    elif notice_lookup:
        gaps.append(schedule_gap)

    missing_holidays = {(year, name) for year in years for name in holidays} - covered_holidays
    if missing_holidays:
        names = "、".join(f"{year} 年{name}" for year, name in sorted(missing_holidays))
        gaps.append(f"现有归档缺少{names}适用的校级通知，无法确认相应的放假或上课安排。")
    elif "notice_schedule_gap" not in scope and (not candidates or set(dates) - covered_days):
        gaps.append("现有校级通知未覆盖所问的假期、年份或日期，无法确认相应的放假或上课安排。")
    ranked = rank_candidates(store, question, limit, rows=candidates, ranker=ranker, trace=trace,
                             topic="school_calendar", stage="calendar_dates", fallback=True)
    return ranked, scope
