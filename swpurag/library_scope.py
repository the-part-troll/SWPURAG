"""Select applicable library evidence before ranking original excerpts."""

from datetime import date, datetime, timedelta, timezone
import re

from .date_text import expand_day_lists

from .capture import read_archive
from .html import Element, TreeParser, decode_html, elements, plain_text
from .retrieval import rank_candidates
from .store import _search_text
from .topics import interleave_hits


_SHANGHAI = timezone(timedelta(hours=8))
_CHENGDU = "成都校区"
_MAIN = "成都总馆"
_BRANCH = "成都分馆"
_BUILDINGS = {
    _MAIN: r"总馆|一期(?:图书馆|馆)?|主馆",
    _BRANCH: r"分馆|二期(?:图书馆|馆)?|明辨楼\s*f\s*区",
}
_HOURS = re.compile(r"开馆|关馆|闭馆|关门|开放|开门|开到|自习|能进|进得去|入馆|营业|阅览|开不开|还开吗|恢复了(?:吗|没)|"
                    r"等候|等人|接人|在[^。？！?]{0,16}等(?=[，,。？！?]|$)|"
                    r"(?:读|学|留|待)到\s*(?=\d|[一二三四五六七八九十两]+点|几点|多晚|这个点)")
_CLOCK_QUESTION = re.compile(r"几点|多早|最晚|什么时间|何时|时间|时段|营业多久|(?:上午|下午|晚上)\s*\d")
_CLOCK_VALUE = re.compile(r"(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d(?!\d)")
_SPOKEN_CLOCK = re.compile(r'(上午|下午|晚上|晚间|夜里)?\s*([零一二三四五六七八九十两\d]{1,3})点(?:([零一二三四五六七八九十\d]{1,3})分?)?')
_UNCERTAIN_READER = re.compile(r'(?:不确定|不知道|不清楚|分不清)[^。？！?]{0,6}(?:我|自己|本人)[^。？！?]{0,24}(?:还是|或)')
_RULE_COMPARISON = re.compile(r'比较|对比|两类.{0,8}规则')
_UNDECIDED_BUILDING = re.compile(r'(?:还?没(?:有)?(?:决定|选定)|不确定)[^。？！?]{0,12}(?:总馆|分馆|一期|二期)')
_MACHINE = re.compile(r"(?:(?:自动|自助)(?:借还|还书|借书)(?:机|仪)?|(?:借还|还书|借书)(?:机|仪))"
                      r"\s*(?:借还|还书|借书|办理归还|归还)?")
_MACHINE_PERIOD = re.compile(r"延时开放(?:的)?(?:时段|时间|期间|之后|后)|开馆期间|闭馆之前|闭馆前")
_LOANS = re.compile(r"借阅|借书|借的书|还书|续借|续期|续(?:上)?一下|续过|再续|各续|能续|可续|借期|归还|借还|借几本|借多少本|外借|超期")
_ELECTRONIC_RESOURCE = re.compile(r"电子资源|数据库|知网|cnki|万方|web of science")
_NETWORK_ACCESS = re.compile(r"校外|在家|家里|认证|vpn|carsi|登录|登陆|想登|账号|账户")
_PERSONAL_RESOURCE = re.compile(r"账号|账户|知网|cnki|万方|web of science|(?:指定|具体|这个|该)数据库")
_LOGIN_QUESTION = re.compile(r"能否|是否|可不可以|可以.{0,12}吗|能.{0,12}吗|能不能|能确认")
_AUTH_METHODS = re.compile(r"(?:哪[些几种]|几种|怎么|如何|怎样|什么).{0,12}(?:认证|办法|方式|途径)|"
                           r"(?:认证|身份验证).{0,12}(?:怎么|几种|哪些)")
_NETWORK_ONLY = re.compile(r"校外(?:访问|网络?|用|登录)|在校外")
_DOCUMENT_DELIVERY = re.compile(r"文献传递|(?:找不到|找不着|拿不到|没有|缺少|缺)[^。？！?]{0,12}全文")
_RESEARCH_APPOINTMENT = re.compile(r"查收查引|信息检索.{0,8}(?:预约|电话)")
_NOT_OVERDUE = re.compile(r"(?:还|尚)?(?:没(?:有)?|未)超期")
_VISIT_RETURN = re.compile(r"(?:去|到)(?:成都)?(?:一期|二期|总馆|分馆|图书馆)+(?:图书馆)?还书")
_COPY_CHECKOUT_AMBIGUOUS = re.compile(r"记不清|不确定|不知道|忘了|还是")
_COLLECTION_OBJECT = re.compile(r"馆藏|索书号|书库|阅览[区室]|类.{0,6}书|(?<![a-z0-9])[a-z]{1,2}(?![a-z0-9])")
_COLLECTION_LOCATION = re.compile(r"(?:哪(?:一|几)?|第?几)(?:层|楼)|楼层|哪(?:个|间)(?:阅览区|书库)|"
                                  r"(?:哪里|哪儿|去哪|到哪|在哪)(?:里|儿)?(?:能|可以)?找")
_COLLECTION_ACCESS = re.compile(r"外借|借出|借走|借回(?:家)?|带走|带回家")
_COLLECTION_SECTION = re.compile(r"^\d+楼")
_COLLECTION_CATEGORY = re.compile(r"^([a-z]{1,2}-?)(?:\s+|\()(.+?)\)?$")
_COLLECTION_CODE = re.compile(r"(?<![a-z0-9-])[a-z]{1,2}-?(?![a-z0-9-])")
_NUMERIC_CLASS = re.compile(r"科图法|纯数字|全是数字|全数字|数字(?:分类|索书)")
_PUBLICATION_YEAR = re.compile(r"(?<!\d)(\d{4})年(?:出版|出(?:的|版)|印)")
_PAPER_STANDARDS = re.compile(r"纸[本质]标准规范")
_SPECIFIC_HOLDING = re.compile(r"在架|在馆|入藏|有没有|是否收藏|哪一版|那一版|这[一]?版|\d{4}年.{0,4}(?:印|版)")
_INLINE_COLUMN = re.compile(r"(?:^|;)\s*display\s*:\s*inline-block\s*(?:;|$)", re.IGNORECASE)
_REALTIME = re.compile(r"(?:剩|还有|空余|空闲|空着|实时|余量|有没有).{0,10}(?:座位|座席|空位|空座)|(?:座位|座席|空位|空座).{0,10}(?:剩|空余|余量|空着)|余座")
_REGULAR_WORDS = r"平时|平常|常规|通常|平日|普通|正常(?:情况下|开放|时间)|一般"
_REGULAR = re.compile(_REGULAR_WORDS)
_EXTENDED_HOURS = re.compile(
    r"延时|延长|延后(?:闭馆|关门)|多开(?:一会|一阵|多久|多少)|"
    rf"比(?:{_REGULAR_WORDS})(?:关得|开得|待得|更)?晚"
)
_PERIOD_END = re.compile(r'持续|到哪天|到几号|截止|何时结束|哪天结束|适用期|有效期|最后一天')
_UNRESOLVED_PERIOD = re.compile(r"暑假|暑期|寒假|节假日|法定假日|节日期间|放假(?:时|期间)|这几天|最近几天|下(?:一)?周|本周")
_FULL_DATE = re.compile(r"(?<!\d)(\d{4})(?:\s*年\s*|[-/.])(\d{1,2})(?:\s*月\s*|[-/.])(\d{1,2})(?:\s*[日号])?(?!\d)")
_MONTH_DAY = re.compile(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?")
_RELATIVE = {"前天": -2, "昨天": -1, "昨晚": -1, "今天": 0, "今晚": 0, "今日": 0,
             "现在": 0, "此刻": 0, "明天": 1, "明晚": 1, "后天": 2}
_RELATIVE_DATE = re.compile("|".join(_RELATIVE))
_YEAR = re.compile(r"(?<!\d)(\d{4})\s*年(?!度)")
_RELATIVE_YEAR = {"前年": -2, "去年": -1, "今年": 0, "明年": 1, "后年": 2}
_RELATIVE_YEAR_WORD = re.compile("|".join(_RELATIVE_YEAR))
_HOLIDAY_RETURN = re.compile(r"寒假|暑假|暑期|假期|顺延|延期|超期|还书日")
_RETURN_CONTEXT = re.compile(r"归还|还书|超期|到期|应还|该还")
_RETURN_SUBQUESTION_BREAK = re.compile(
    r"(?<=[。！？；!?;])|[，,]\s*(?=另外|还有|还想问|再问)"
)
_RETURN_CASE = re.compile(r"(?:这|那)本|我的书|今年|去年|明年|(?:这|那|本)次|(?:本|下)周")
_RETURN_CHECK = re.compile(r"算(?:不算)?超期|(?:会不会|会|是否|有没有)超期")
_DEADLINE_QUESTION = re.compile(r"最迟|最晚|哪(?:天|日)|何时|什么时候|几点")
_DATE_CLAUSE = re.compile(r"[，,。；;？?!！]")
_DUE_BEFORE = re.compile(
    r"(?:原定|原本|本来|(?:原)?到期日(?:期)?|原还书日(?:期)?|归还期限|应还(?:日期?)?|该还)"
    r"\s*(?:应于|要在|该在|要|该|是|为|在|于|:)?\s*$"
)
_DUE_AFTER = re.compile(r"^\s*(?:就|才|该|应|要|需要|必须)?\s*(?:到期|应还|该还)")
_PLAN_BEFORE = re.compile(
    r"(?:打算|计划|准备|预计|预定|实际|想)(?:归还日(?:期)?|还书日(?:期)?)?\s*(?:是|为|在|于|:)?\s*$"
)
_PLAN_AFTER = re.compile(
    r"^\s*(?:那天|当天|以后|下午|上午|晚上)?\s*(?:再|才|就|去|来|能|可以)*(?:成都[总分]馆|(?:成都)?[一二]期(?:图书馆)?)?"
    r"\s*(?:归还|还(?:书|给|这本|那本|$|(?=[，。？；,.?;\s]|算|会|行|就|可以)))"
)
_UNRETURNED_AFTER = re.compile(
    r"^\s*(?:当天|当日|这天)?\s*(?:仍(?:然)?|一直|还|尚)?\s*(?:未(?:曾)?|没(?:有)?)\s*"
    r"(?:归还|还书|还(?:这本|那本|它|$))"
)
_RETURN_LIMIT = re.compile(
    r"在\s*(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]\s*\(含(?:当)?日\)\s*(?:之?前)?\s*(?:归还|还书)"
)
_WAIVER_START = re.compile(
    r"还书日期在\s*(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]"
    r"(?:起|至)\s*[^。]*?\(均含(?:当)?日\)[^。]*?视为不超期"
)
_CARRYOVER_LIMIT = re.compile(
    r"在\s*(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]"
    r"\s*\(含(?:当)?日\)\s*(?:之?前)已经到期的未归还图书[^。]*?超期天数[^。]*?连续计算[^。]*?不会给予扣除"
)
_READER = {
    "graduate": r"研究生|硕士生|博士生",
    "undergraduate": r"本科(?:生)?",
    "external": r"校外|社会读者",
}


def _query_date(question, today):
    question = expand_day_lists(question)
    full = list(_FULL_DATE.finditer(question))
    # 先移除完整日期，避免同一个日期又被识别为省略年份的月日。
    remaining = _FULL_DATE.sub(" ", question)
    partial = list(_MONTH_DAY.finditer(remaining))
    relative = {_RELATIVE[word] for word in _RELATIVE if word in question}
    # “比平常晚”问的是延时，不能把用于比较的常规时段当作答案。
    regular = bool(_REGULAR.search(question) and not _EXTENDED_HOURS.search(question))
    if len(full) + len(partial) + len(relative) > 1:
        return None, None, "请指定要查询的一个具体日期。"
    try:
        if full:
            return date(*map(int, full[0].groups())).isoformat(), "explicit", None
        years = {int(year) for year in _YEAR.findall(remaining)}
        relative_years = {today.year + _RELATIVE_YEAR[word] for word in _RELATIVE_YEAR_WORD.findall(remaining)}
        if len(years | relative_years) > 1:
            return None, None, "请指定要查询的一个年份和日期。"
        if partial:
            day = date(next(iter(years | relative_years), today.year), *map(int, partial[0].groups()))
            source = "explicit" if years else "relative" if relative_years else "assumed_year"
            return day.isoformat(), source, None
        if years or relative_years:
            if relative:
                day = today + timedelta(days=next(iter(relative)))
                return day.replace(year=next(iter(years | relative_years))).isoformat(), "relative", None
            return None, None, "请补充要查询的图书馆开放日期（月、日）。"
    except ValueError:
        return None, None, "请提供有效的日期。"
    if relative:
        return (today + timedelta(days=next(iter(relative)))).isoformat(), "relative", None
    if _UNRESOLVED_PERIOD.search(question):
        return None, None, "请问具体是哪一天？寒暑假和节假日的开放安排可能不同。"
    return None, "regular" if regular else None, None


def _comparison_dates(question, today):
    question = expand_day_lists(question)
    full = list(_FULL_DATE.finditer(question))
    remaining = _FULL_DATE.sub(lambda match: " " * len(match[0]), question)
    partial = list(_MONTH_DAY.finditer(remaining))
    ordered = sorted(full + partial, key=lambda match: match.start())
    if len(ordered) < 2 or _RELATIVE_DATE.search(question):
        return []
    if any(re.fullmatch(r"\s*(?:至|到|[-–—~～])\s*", question[a.end():b.start()])
           for a, b in zip(ordered, ordered[1:])):
        return []  # 区间的端点不能代替区间内逐日查询。
    years = ({int(match[1]) for match in full} | {int(year) for year in _YEAR.findall(remaining)}
             | {today.year + _RELATIVE_YEAR[word] for word in _RELATIVE_YEAR_WORD.findall(remaining)})
    if partial and len(years) > 1:
        return []
    shared_year = next(iter(years), today.year)
    try:
        dates = [date(*map(int, match.groups())).isoformat() if len(match.groups()) == 3
                 else date(shared_year, *map(int, match.groups())).isoformat() for match in ordered]
    except ValueError:
        return []
    return list(dict.fromkeys(dates)) if len(set(dates)) > 1 else []


def _arrival_clock(question):
    clocks = set(_CLOCK_VALUE.findall(question))
    if len(clocks) == 1:
        return clocks.pop()
    matches = list(_SPOKEN_CLOCK.finditer(question))
    if clocks or len(matches) != 1:
        return None
    match = matches[0]
    digits = dict(zip('零一二三四五六七八九两', (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 2)))

    def number(text):
        if text.isdigit():
            return int(text)
        if '十' in text:
            tens, units = text.split('十', 1)
            return digits.get(tens, 1) * 10 + digits.get(units, 0)
        return digits.get(text, -1)

    hour, minute = number(match[2]), number(match[3] or '零')
    if match[1] in ('下午', '晚上', '晚间', '夜里') and 1 <= hour < 12:
        hour += 12
    elif match[1] in ('晚上', '晚间', '夜里') and hour == 12:
        hour = 0
    return f'{hour:02}:{minute:02}' if 0 <= hour < 24 and 0 <= minute < 60 else None


def regular_hours_question(question):
    """Keep the services and clock question when only regular hours are supported."""
    question = _FULL_DATE.sub("", _search_text(question))
    question = _RELATIVE_YEAR_WORD.sub("", _YEAR.sub("", question))
    return _RELATIVE_DATE.sub("", _MONTH_DAY.sub("", question)).strip()


def _return_date_role(before, after):
    # 「原定某日归还」的原定修饰日期，即使日期后也是还书动作。
    if _DUE_BEFORE.search(before) or _DUE_AFTER.search(after):
        return "due_date"
    if _UNRETURNED_AFTER.search(after):
        return "unreturned_on"
    if _PLAN_BEFORE.search(before) or _PLAN_AFTER.search(after):
        return "return_date"
    return None


def _loan_dates(question, today):
    mentions = [(match, "explicit") for match in _FULL_DATE.finditer(question)]
    for pattern, source in ((_MONTH_DAY, "assumed_year"), (_RELATIVE_DATE, "relative")):
        mentions.extend((match, source) for match in pattern.finditer(question)
                        if not any(start.start() <= match.start() < start.end() for start, _ in mentions))
    mentions.sort(key=lambda item: item[0].start())
    years = {int(year) for year in _YEAR.findall(question)}
    years.update(int(match[1]) for match, source in mentions if source == "explicit")
    dates = {}
    for i, (match, source) in enumerate(mentions):
        previous = mentions[i - 1][0].end() if i else 0
        following = mentions[i + 1][0].start() if i + 1 < len(mentions) else len(question)
        before = _DATE_CLAUSE.split(question[previous:match.start()])[-1]
        after = _DATE_CLAUSE.split(question[match.end():following], maxsplit=1)[0]
        role = _return_date_role(before, after)
        if not role:
            # 未被用作还书时间的“现在”等可能只是叙述时间。
            if source == "relative" and len(mentions) > 1:
                continue
            return {}, "请分别说明这本书的原到期日和计划归还日。"
        try:
            if source == "relative":
                day = today + timedelta(days=_RELATIVE[match[0]])
            elif source == "explicit":
                day = date(*map(int, match.groups()))
            else:
                if len(years) > 1:
                    return {}, "请补充原到期日和计划归还日各自的年份。"
                day = date(next(iter(years), today.year), *map(int, match.groups()))
                if years:
                    source = "context_year"
        except ValueError:
            return {}, "请提供有效的还书日期。"
        normalized = day.isoformat()
        if role in dates and dates[role] != normalized:
            label = {"due_date": "原到期日", "return_date": "计划归还日",
                     "unreturned_on": "仍未归还的日期"}[role]
            return {}, "请确认这本书的一个具体{}。".format(label)
        dates[role] = normalized
        dates[role + "_source"] = source
    if not dates.get("due_date") and (dates or years or _RETURN_CASE.search(question)):
        return dates, "请说明这本书原到期的具体日期。"
    if dates and not dates.get("return_date") and _RETURN_CHECK.search(question) and not _DEADLINE_QUESTION.search(question):
        return dates, "请说明这本书计划在哪一天归还。"
    if (dates.get("due_date", "")[5:7] == "12" and dates.get("return_date", "")[5:7] == "01"
            and {dates.get("due_date_source"), dates.get("return_date_source")}
            & {"assumed_year", "context_year"}):
        return {}, "还书可能跨年，请补充原到期日和计划归还日各自的年份。"
    return dates, None


def _notice_date(match, scope, field):
    if not match:
        return None
    year = match[1] or (scope.get(field) or "")[:4]
    try:
        return date(int(year), int(match[2]), int(match[3])).isoformat()
    except ValueError:
        return None


def _return_policy(row, row_scope, dates):
    # 用同一段原文分别识别免超期起点和超期连续计算截止，不合并两个适用条件。
    due = dates["due_date"]
    waiver = carryover = None
    for sentence in re.split(r"(?<=。)", row["text"]):
        normalized = _search_text(sentence)
        waived_from = _notice_date(_WAIVER_START.search(normalized), row_scope, "effective_from")
        carryover_through = _notice_date(_CARRYOVER_LIMIT.search(normalized), row_scope, "effective_from")
        if waived_from == due:
            waiver = sentence.strip()
        if carryover_through:
            carryover = (carryover_through, sentence.strip())
    if not carryover:
        return None
    through, quote = carryover
    if waiver and due == through and _active(row_scope, due):
        return {"kind": "overlap", "chunk_id": row["chunk_id"], "quotes": [waiver, quote]}
    observed = dates.get("unreturned_on")
    if observed and due < through <= observed and _active(row_scope, observed):
        return {"kind": "carryover", "chunk_id": row["chunk_id"], "quotes": [quote]}
    return None


def _scope(row):
    # 文档标记的是总体范围，时刻表行可能另有更窄的馆舍或适用日期。
    fields = ("campus", "building", "notice_kind", "effective_from", "effective_to", "service")
    return dict({key: row.get(key) for key in fields}, **row["locator"].get("library_scope", {}))


def _covers(scope, building):
    value = scope.get("building") or ""
    return building in re.split(r"[、，,]", value)


def _active(scope, day):
    start, end = scope.get("effective_from"), scope.get("effective_to")
    return bool(day and start and end and start <= day <= end)


def _hours_period(scope, day):
    # 一个原文段落可列出多段不同日期和安排，检索时只激活当日那段。
    periods = scope.get("hours_periods", [scope])
    return next((period for period in periods if _active(period, day)), None)


def _hours_rows(rows, building, day):
    eligible = [(row, sc) for row, sc in rows if _covers(sc, building)]
    regular = [row for row, sc in eligible if sc["service"] == "hours" and sc["notice_kind"] == "regular"]
    temporary = []
    for row, sc in eligible:
        if sc["service"] == "hours" and sc["notice_kind"] == "temporary":
            period = _hours_period(sc, day)
            if period is not None:
                temporary.append((row, period.get("hours_aspect")))
    if temporary:
        closed = [row for row, aspect in temporary if aspect == "closed"]
        if closed:
            # 明确闭馆覆盖常规开放、恢复条款和通常的晚间延时。
            return closed, [], "temporary", "closed"
        changed = [(row, aspect) for row, aspect in temporary if aspect != "regular_resume"]
        active = changed or temporary
        aspects = {aspect for _, aspect in active}
        return [row for row, _ in active], regular, "temporary", next(iter(aspects)) if len(aspects) == 1 else None

    # 完整开放表列出了该日期、但开放地点未列所问馆舍时，以该行作否定依据。
    # 必须同时核对同版本表头、文档覆盖馆舍及行日期，不能把“没检索到”当作闭馆。
    table_versions = {row['version_id'] for row, _ in rows
                      if row['text'].splitlines() == ['日期', '开放地点', '开放时间']}
    omitted = [row for row, sc in rows if row['version_id'] in table_versions
               and sc['service'] == 'hours' and sc['notice_kind'] == 'temporary'
               and _active(sc, day) and _covers(row, building) and not _covers(sc, building)
               and '> tr' in row['locator'].get('selector', '')]
    if omitted:
        return omitted, [], 'temporary', 'not_scheduled'

    # 总体公告覆盖某馆、当日表格却未列该馆时，保留缺口，避免套用常规时间。
    schedule_documents = {row["document_id"] for row, sc in rows
                          if sc["service"] == "hours" and sc["notice_kind"] == "temporary"}
    covered_by_notice = any(row["document_id"] in schedule_documents and _covers(row, building)
                            and _active(row, day) for row, _ in rows)
    return ([], [], "temporary", None) if covered_by_notice else (regular, [], "regular", None)


def _archived_collection_columns(data_dir, row):
    """Recover classification cells without changing the stored paragraph or citation."""
    raw = read_archive(data_dir, row, "html")
    tree = TreeParser()
    tree.feed(decode_html(raw, None))
    tree.close()
    columns = {}
    for node in elements(tree.root):
        if node.tag != "p":
            continue
        cells = [plain_text(child) for child in node.children
                 if isinstance(child, Element) and child.tag == "span"
                 and _INLINE_COLUMN.search(child.attrs.get("style") or "")]
        if cells:
            columns[node.line, node.column] = cells
    return columns


def _collection_groups(data_dir, rows, building, question, codes):
    """Pair each applicable classification with the floor in its document version."""
    sections = {}
    archives = {}
    categories = []
    numeric_rules = []
    for row, scope in sorted(rows, key=lambda item: item[0]["ordinal"]):
        if row["page_type"] != "开放时间与文献分布" or scope["building"] != building:
            continue
        lines = row["text"].splitlines()
        section = row["version_id"]
        if lines and _COLLECTION_SECTION.match(lines[0]):
            sections[section] = row
        floor = sections.get(section)
        if floor is None:
            continue
        # 数字分类旧书按原文的出版年界限匹配，不从相邻字母分类或室号推断。
        cutoff = re.search(r"(\d{4})年以前出版.*科图法.*纯数字", row["text"])
        if cutoff:
            for book in re.split(r"[。！？!?；;]|另(?:外)?一本", question):
                if not _NUMERIC_CLASS.search(book):
                    continue
                years = [int(y) for y in _PUBLICATION_YEAR.findall(book)]
                applies = len(set(years)) == 1 and years[0] < int(cutoff[1])
                numeric_rules.append([dict(row, collection_floor=True,
                                           collection_conditions=dict(before_year=int(cutoff[1]),
                                                                      publication_years=years,
                                                                      applicable=applies))])
        digest = row["raw_sha256"]
        if digest not in archives:
            archives[digest] = _archived_collection_columns(data_dir, row)
        locator = row["locator"]
        cells = archives[digest].get((locator["line"], locator["column"]), lines)
        for cell in cells:
            category = _COLLECTION_CATEGORY.fullmatch(_search_text(cell))
            if category is not None and cell in row["text"]:
                code, name = category.groups()
                categories.append((code, name, cell, floor, row))

    explicit = {code for code, *_ in categories} & codes
    groups = {}
    for code, name, quote, floor, row in categories:
        if explicit:
            if code not in explicit:
                continue
        elif not any(len(term) > 1 and term in question
                     and not any(other_code != code and term in other_name
                                 for other_code, other_name, *_ in categories)
                     for term in (name, *name.split("、"))):
            # 「科学」等共用词无法确认类号，完整且有区分度的类名才可取证。
            continue
        matches = groups.setdefault(floor["chunk_id"], {floor["chunk_id"]: dict(floor, collection_floor=True)})
        hit = matches.setdefault(row["chunk_id"], dict(row, collection_floor=False))
        hit.setdefault("collection_items", []).append(quote)
    return numeric_rules + [list(group.values()) for group in groups.values()]


def _loan_aspects(question):
    question = _NOT_OVERDUE.sub('', question)
    aspects = []
    if _RETURN_CONTEXT.search(question) and _HOLIDAY_RETURN.search(question):
        aspects.append("holiday_return")
    if re.search(r"复印", question):
        aspects.append("copy_return")
    if re.search(r"操作|如何|怎么|怎样|哪里|哪儿|去哪|在哪|到哪|平台|线上|办理|流程|入口", question):
        aspects.append("renewal_method")
    rule = re.search(r"几次|多久|多长|多少|借期|本数|上限|借阅权限|续[^，。；？！,.;?!]{0,10}几[回遍]", question)
    # 同时问次数和操作时两类都取证，次数条款在筛选时按读者身份选择。
    if not aspects or rule:
        aspects.append("renewal_rule")
    return aspects


def _electronic_access_rows(rows):
    return [row for row, _ in rows if "图书馆利用指南" in row["page_type"]
            and all(marker in row["text"] for marker in ("校外访问电子资源", "统一身份认证", "校园VPN", "CARSI"))]


def split_library_return_question(question):
    """Separate explicit companion questions after a holiday return rule was matched."""
    returned, other = [], []
    for clause in _RETURN_SUBQUESTION_BREAK.split(question):
        normalized = _search_text(clause)
        return_clause = _RETURN_CONTEXT.search(normalized)
        independent = _LOANS.search(normalized) or _HOURS.search(normalized) or _REALTIME.search(normalized)
        if independent and not return_clause:
            other.append(clause.strip())
        else:
            returned.append(clause.strip())
    if returned and other:
        return "".join(returned), "".join(other)
    return question, ""


def _hours_subquestions(question):
    clauses = [c.strip() for c in re.split(r'[。？！?；;]', question) if c.strip()]
    periods = [c for c in clauses if _EXTENDED_HOURS.search(c) and _PERIOD_END.search(c)]
    dated = [c for c in clauses if c not in periods and (_FULL_DATE.search(c) or _MONTH_DAY.search(c))
             and _HOURS.search(c)]
    if not periods or not dated or len(periods) + len(dated) != len(clauses):
        return None
    years = set(_YEAR.findall(question))
    shared_year = next(iter(years)) if len(years) == 1 else None
    buildings = [name for name, pattern in _BUILDINGS.items() if re.search(pattern, question)]
    result = []
    for clause in clauses:
        if shared_year and not _YEAR.search(clause):
            clause = shared_year + '年 ' + clause
        if len(buildings) == 1 and not any(re.search(pattern, clause) for pattern in _BUILDINGS.values()):
            clause = buildings[0] + ' ' + clause
        result.append(clause)
    return result


def search_library(store, question, limit=5, today=None, *, ranker=None, trace=None, holiday_periods=(), reference_year=None):
    """Return evidence and the resolved campus, building, date, and services."""
    if limit < 1:
        raise ValueError("Search limit must be positive")
    question = _search_text(question).strip()
    subquestions = _hours_subquestions(question)
    if subquestions:
        groups, plan = [], []
        for text in subquestions:
            selected, scope = search_library(store, text, limit, today, ranker=ranker, trace=trace,
                                             holiday_periods=holiday_periods, reference_year=reference_year)
            groups.append(selected)
            plan.append(dict(question=text, scope=scope, chunk_ids=[r['chunk_id'] for r in selected]))
        return interleave_hits(groups, limit), {'topic': 'library', 'library_parts': plan}
    today = today or datetime.now(_SHANGHAI).date()
    if isinstance(today, str):
        today = date.fromisoformat(today)
    # 出版/印刷年属于所查版本，不应成为「今天」的查询年份。
    day, date_source, date_error = _query_date(_PUBLICATION_YEAR.sub('', question), today)
    period_query = bool(_EXTENDED_HOURS.search(question) and _PERIOD_END.search(question))
    buildings = [name for name, pattern in _BUILDINGS.items() if re.search(pattern, question)]
    machine = bool(_MACHINE.search(question))
    paper_standards = bool(_PAPER_STANDARDS.search(question))
    specific_holding = paper_standards and bool(_SPECIFIC_HOLDING.search(question))
    collection = bool(_COLLECTION_OBJECT.search(question) and
                      (_COLLECTION_LOCATION.search(question) or _COLLECTION_ACCESS.search(question)))
    # 同一批馆藏的外借条件由区域原文说明，只有独立的借还或续借事项进入通用借阅。
    loan_text = _COLLECTION_LOCATION.sub("", _COLLECTION_ACCESS.sub("", question)) if collection else question
    # 自助借还设备的可用时间与读者借期、续借次数分别取证。
    loan_text = _MACHINE.sub("", loan_text)
    if _HOURS.search(question):
        # 到馆还书是目的时，只查询开放安排；独立的续借或延期问题仍留在句中。
        loan_text = _VISIT_RETURN.sub('', loan_text)
    loan_text = _NOT_OVERDUE.sub('', loan_text)
    holiday_return = bool(_RETURN_CONTEXT.search(loan_text) and _HOLIDAY_RETURN.search(loan_text))
    copy_checkout = "外借复印" in loan_text or "拿出去复印" in loan_text
    copy_ambiguous = copy_checkout and "普通借阅" in loan_text and _COPY_CHECKOUT_AMBIGUOUS.search(loan_text)
    loan_question = holiday_return or copy_checkout or bool(_LOANS.search(loan_text))
    electronic_access = bool(_ELECTRONIC_RESOURCE.search(question) and _NETWORK_ACCESS.search(question))
    personal_access = electronic_access and _PERSONAL_RESOURCE.search(question) and _LOGIN_QUESTION.search(question)
    authentication_methods = electronic_access and (not personal_access or bool(_AUTH_METHODS.search(question)))
    document_delivery = bool(_DOCUMENT_DELIVERY.search(question))
    research_appointment = bool(_RESEARCH_APPOINTMENT.search(question))
    realtime = bool(_REALTIME.search(question))
    # 还书问句中的「几点」本身不表示询问开放时间。
    hours_text = re.sub(r"阅览[区室]", "", question) if collection else question
    if machine:
        # 带有设备的分句保留设备前的独立开放问题，设备后的时间与动作由设备查询处理。
        hours_text = "，".join(_MACHINE_PERIOD.sub("", _MACHINE.split(clause, maxsplit=1)[0])
                              for clause in _DATE_CLAUSE.split(hours_text))
    reading_hours = bool(period_query or _HOURS.search(hours_text) or (not holiday_return and "几点" in hours_text)) and not realtime
    hours = machine or reading_hours
    services = (["hours"] if reading_hours else []) + (["devices"] if machine else [])
    services += (["collections"] if collection else []) + (["loans"] if loan_question else [])
    if paper_standards:
        services.append("paper_standards")
    if electronic_access:
        services.append("electronic_access")
    if document_delivery:
        services.append('document_delivery')
    if research_appointment:
        services.append('research_appointment')
    # 校外联网不说明持证身份。只有兼问普通借阅时才另查读者身份表述。
    reader_text = _NETWORK_ONLY.sub("", question) if electronic_access and loan_question else question
    reader = [] if electronic_access and not loan_question else [
        name for name, pattern in _READER.items() if re.search(pattern, reader_text)]
    uncertain_reader = (len(reader) > 1 and bool(_UNCERTAIN_READER.search(reader_text))
                        and not _RULE_COMPARISON.search(reader_text))
    if uncertain_reader:
        reader = []
    scope = {
        "topic": "library", "campus": _CHENGDU if "成都" in question or buildings else None,
        "building": "、".join(buildings) or None, "date": day, "date_source": date_source,
        "services": services, "reader_group": reader[0] if len(reader) == 1 else None,
        "notice_kind": None, "clarification": None, "unsupported": [],
    }
    if len(reader) > 1:
        scope['reader_groups'] = reader
    if uncertain_reader:
        scope['reader_clarification'] = '请确认您本人适用的读者类别，是本科生还是研究生？'
        scope['reader_identity_uncertain'] = True
    if (loan_question and len(reader) == 1 and re.search(r'我们|两人|俩|各', question)
            and re.search(r'室友|同学|朋友|另一个人|另一人', question)):
        # 已知读者的规则继续取证，另一位身份缺失只影响其个人结论。
        scope['reader_clarification'] = '请补充另一位读者的类别，例如本科生、研究生或校外读者。'
    gaps = scope["unsupported"]
    if re.search(r"南充|南校区", question):
        scope.update(campus="南充校区", building="南充分馆" if "馆" in question else None)
        if collection:
            gaps.append("现有归档没有南充校区的馆藏分布和区域外借规定，无法确认这些图书的位置或能否外借。")
        else:
            gaps.append("当前资料未收录南充校区的适用图书馆证据。")
        return [], scope
    if realtime:
        branch = "、".join(buildings) or "所问馆舍"
        gaps.append(f"现有公开存档无法确认{branch}所问楼层此刻的剩余座位，请以馆方提供的实时信息为准。")
    if personal_access:
        gaps.append("现有资料无法确认您的个人账号权限，也无法确认该账号能否登录所问的数据库。")
    if not services:
        if not gaps:
            gaps.append("现有资料未覆盖所问的图书馆服务。")
        return [], scope

    rows = [(row, _scope(row)) for row in store.current_chunks(topic="library")]
    rows = [(row, sc) for row, sc in rows if sc["campus"] == _CHENGDU]
    location_missing = ((hours or collection) and
                        (not buildings or bool(_UNDECIDED_BUILDING.search(question))))
    comparison = (_comparison_dates(question, today) if date_error and hours
                  and set(services) <= {'hours', 'research_appointment'} else [])
    needs_date = hours and not period_query and not (day or comparison) and date_source != 'regular' and any(
        sc['service'] == 'hours' and sc['notice_kind'] == 'temporary'
        and (not buildings or any(_covers(sc, name) for name in buildings)) for _, sc in rows)
    questions = []
    if location_missing:
        if scope["campus"]:
            questions.append("请问要查询成都一期总馆，还是二期分馆？")
        else:
            questions.append("请问要查询哪个校区、哪个馆舍？成都校区有一期总馆和二期分馆。")
    if hours and date_error and not comparison and not period_query:
        questions.append(date_error)
    elif needs_date:
        questions.append("请问想查询哪一天，还是只想了解常规开放时间？")
    if questions:
        # 一次列出全部缺失条件，并回显用户给出的钟点，不要求重复提供。
        clock = _arrival_clock(question)
        if clock:
            scope['arrival_time'] = clock
        scope['clarification'] = (f'已记录到馆时间为{clock}。' if clock else '') + ' '.join(questions)
        return [], scope
    if comparison:
        scope.update(dates=comparison, hours_by_date={})

    groups = []
    if research_appointment:
        years = set(re.findall(r'(?<!\d)((?:19|20)\d{2})(?:年|(?=暑假|暑期|寒假))', question))
        year = next(iter(years), str(today.year)) if len(years) <= 1 else None
        appointments = [row for row, sc in rows if year and (sc.get('effective_from') or '').startswith(year)
                        and (not day or _active(sc, day))
                        and all(term in row['text'] for term in ('查收查引', '电话', '预约'))]
        if appointments:
            groups.append(rank_candidates(store, question, 1, rows=appointments, ranker=ranker,
                                          trace=trace, topic='library', stage='research_appointment', fallback=True))
        else:
            gaps.append('现有归档缺少所问年份、时段适用的查收查引预约方式与电话。')
    if paper_standards:
        # 一般收藏地点无需先选馆舍；具体版次和在架状态另查OPAC，不能由分布概述保证。
        overview = [row for row, _ in rows if '图书馆利用指南' in row['page_type']
                    and all(word in row['text'] for word in ('标准规范', '纸本收藏', '成都分馆'))]
        groups.append(rank_candidates(store, question, 1, rows=overview, ranker=ranker,
                                      trace=trace, topic='library', stage='paper_standards', fallback=True))
        if not overview:
            gaps.append('现有归档缺少纸本标准规范收藏地点的依据。')
        if specific_holding:
            catalogue = [row for row, _ in rows if '图书馆利用指南' in row['page_type']
                         and all(word in row['text'] for word in ('馆藏书目查询', 'OPAC', '在馆情况'))]
            groups.append(rank_candidates(store, question, 1, rows=catalogue, ranker=ranker,
                                          trace=trace, topic='library', stage='catalogue_query', fallback=True))
            gaps.append('现有归档无法确认指定版次是否入藏或今天是否在架，请通过馆藏书目查询（OPAC）核实具体记录。')
    if period_query:
        years = set(_YEAR.findall(question))
        if len(years) > 1:
            scope['clarification'] = '请分别说明要查询哪一年的延时公告。'
            return [], scope
        year = int(next(iter(years))) if years else reference_year or today.year
        scope['extension_period'] = {'year': year, 'year_source': 'explicit' if years else
                                     'school_calendar' if reference_year else 'assumed_year'}
        if day:
            scope['extension_period']['anchor_date'] = day
        scope['notice_kind'] = 'temporary'
        for building in buildings:
            annual = [(row, sc) for row, sc in rows if sc['service'] == 'hours'
                          and sc['notice_kind'] == 'temporary' and sc.get('hours_aspect') == 'evening_only'
                          and _covers(sc, building) and (sc.get('effective_from') or '').startswith(str(year))]
            applicable = [row for row, sc in annual if not day or _active(sc, day)]
            if day and not applicable and annual:
                # 原公告仅作为“不覆盖该次”的区间依据，不能回答该次的末日。
                applicable = [row for row, _ in annual]
                scope['extension_period']['context_only'] = True
                scope['extension_period']['context_periods'] = [
                    dict(chunk_id=row['chunk_id'], start=sc['effective_from'], end=sc['effective_to'])
                    for row, sc in annual]
                gaps.append(f'现有原件无法确认{building}在{day}那次延时安排；所引公告的适用区间不包含该日期。')
            if applicable:
                groups.append(rank_candidates(store, question, 1, rows=applicable, ranker=ranker,
                                              trace=trace, topic='library', stage='extension_period', fallback=True))
            else:
                gaps.append(f'现有归档缺少{year}年{building}延时开放适用期的公告。')
    if authentication_methods:
        applicable = _electronic_access_rows(rows)
        if applicable:
            groups.append(rank_candidates(store, question, 1, rows=applicable, ranker=ranker,
                                          trace=trace, topic="library", stage="electronic_access", fallback=True))
        else:
            gaps.append("现有资料缺少成都校区图书馆校外访问电子资源的认证说明。")
    if document_delivery:
        applicable = [row for row, _ in rows if '图书馆利用指南' in row['page_type']
                      and all(word in row['text'] for word in ('文献传递', '全文', '提交', '下载'))]
        if applicable:
            groups.append(rank_candidates(store, question, 1, rows=applicable, ranker=ranker,
                                          trace=trace, topic='library', stage='document_delivery', fallback=True))
        else:
            gaps.append('现有资料缺少文献传递的公开办理流程。')
    hour_targets = [(target, building) for target in comparison or [day] for building in buildings] if hours and not period_query else ()
    comparison_context = []
    notice_kinds = set()
    for target, building in hour_targets:
        primary, regular, kind, aspect = _hours_rows(rows, building, target)
        notice_kinds.add(kind)
        entry = None
        if comparison:
            default_aspect = "regular_fallback" if kind == "regular" else "published_notice"
            entry = {"aspect": (aspect or default_aspect) if primary else "unconfirmed",
                     "primary_chunk_ids": [], "context_chunk_ids": []}
            scope["hours_by_date"].setdefault(target, {})[building] = entry
        else:
            scope["notice_kind"] = kind
            if aspect in ("closed", "regular_resume", "not_scheduled"):
                scope.setdefault("hours_schedule", {})[building] = aspect
        if kind == "regular" and target and primary:
            if not comparison:
                scope.setdefault("hours_schedule", {})[building] = "regular_fallback"
            if _EXTENDED_HOURS.search(question):
                scope["no_applicable_extension"] = True
        if primary and reading_hours:
            ranked = rank_candidates(store, question, 1, rows=primary, ranker=ranker,
                                     trace=trace, topic="library", stage="hours", fallback=True)
            groups.append(ranked)
            if entry is not None:
                entry["primary_chunk_ids"] = [row["chunk_id"] for row in ranked]
        if not primary and reading_hours:
            when = target if comparison else "所问日期"
            gaps.append(f"现有资料没有{building}在{when}适用的开放时间。")
        if (reading_hours and kind == "regular" and target and primary
                and (comparison or any(start <= target <= end for start, end in holiday_periods))):
            if not comparison:
                scope["date_notice_required"] = True
            note = "常规开放时间仅供参考。" if comparison else ""
            gaps.append(f"现有归档没有{building}在{target}适用的开放公告，无法确认当天是否开放或具体开闭馆时间。{note}")
        context = []
        # 晚间延时只调整截止时间。兼问几点开馆时，才补充常规开馆资料。
        if aspect == "evening_only" and re.search(r"开馆|开门|几点(?:开|能进)", hours_text):
            context = rank_candidates(store, question, 1, rows=regular, ranker=ranker,
                                      trace=trace, topic="library", stage="regular_opening", fallback=True)
        if reading_hours and aspect == "regular_resume" and _CLOCK_QUESTION.search(hours_text):
            # 恢复公告证明当天正常开放，具体钟点由同馆的常规表证明。
            if regular:
                context = rank_candidates(store, question, 1, rows=regular, ranker=ranker,
                                          trace=trace, topic="library", stage="resumed_hours", fallback=True)
            else:
                gaps.append("现有资料没有{}恢复常规开放后的具体时段。".format(building))
        if context:
            if entry is not None:
                entry["context_chunk_ids"] = [row["chunk_id"] for row in context]
                comparison_context.append(context)
            else:
                groups.append(context)
        if machine:
            # 常规表的设备安排只覆盖有明确设备描述的常规开放，不外推到临时延时。
            device_rows = [row for row in primary if _MACHINE.search(row["text"])] if kind == "regular" else []
            if device_rows:
                groups.append(rank_candidates(store, question, 1, rows=device_rows, ranker=ranker,
                                              trace=trace, topic="library", stage="devices", fallback=True))
            else:
                times = set(_CLOCK_VALUE.findall(question))
                when = next(iter(times)) if len(times) == 1 else "所问时段"
                if target:
                    when = f"{target} {when}"
                device = "自助还书机" if "还书机" in question else "自助借还设备"
                prefix = "延时公告只说明馆舍开放时间。" if aspect == "evening_only" else ""
                gaps.append(f"{prefix}现有资料无法确认{building}在{when}的{device}是否可用。")
    # 优先为每个日期保留公告，再补时间表；同一段覆盖两日时只占一个名额。
    groups.extend(comparison_context)
    if comparison and len(notice_kinds) == 1:
        scope["notice_kind"] = next(iter(notice_kinds))

    if collection:
        codes = set(_COLLECTION_CODE.findall(question))
        for building in buildings:
            try:
                matched = _collection_groups(store.data_dir, rows, building, question, codes)
            except (OSError, ValueError, RecursionError):
                gaps.append(f"无法核对{building}的馆藏分布原件。")
                continue
            if not matched:
                if codes:
                    gaps.append(f"现有资料没有{building}所问分类的馆藏位置和区域外借规定。")
                else:
                    scope["clarification"] = f"请补充{building}所问图书的具体类别或索书号，当前描述无法确定馆藏分类。"
            for area in matched:
                if any(not row.get('collection_conditions', {}).get('applicable', True) for row in area):
                    gaps.append('数字分类馆藏条款同时限定出版年份和分类方式，题设不足以符合该条款，无法据此确定该书位置或能否外借。')
                groups.append(rank_candidates(store, question, len(area), rows=area, ranker=ranker,
                                              trace=trace, topic="library", stage="collection_area", fallback=True))

    if loan_question:
        if copy_ambiguous:
            scope["copy_checkout_ambiguous"] = True
            scope["clarification"] = "请先确认办理的是普通借阅还是外借复印。"
        # 明确属于复印或正在澄清办理方式时，普通续借规则不能用于这份资料。
        aspects = (["copy_return"] if copy_checkout and (copy_ambiguous or "普通借阅" not in loan_text)
                   else _loan_aspects(loan_text))
        for aspect in aspects:
            applicable = [(row, sc) for row, sc in rows if sc.get("loan_aspect") == aspect
                          and sc["service"] == "loans"
                          and (not buildings or any(_covers(sc, name) for name in buildings))]
            if aspect == "renewal_rule" and not reader:
                if uncertain_reader:
                    continue
                scope["clarification"] = "请问读者属于哪一类，例如本科生、研究生或校外读者？"
                continue
            if aspect == 'renewal_rule':
                # 两位读者各取自己的规则，避免一个身份的名额占满共享预算。
                for group in reader:
                    policy = [row for row, sc in applicable if sc['notice_kind'] == 'policy'
                              and sc.get('reader_group') in (None, group)]
                    groups.append(rank_candidates(store, question, 1, rows=policy, ranker=ranker,
                                                  trace=trace, topic='library',
                                                  stage='loan:renewal_rule:' + group, fallback=True))
                continue
            service_day = day
            return_policies = {}
            if aspect == "holiday_return":
                loan_dates, clarification = _loan_dates(question, today)
                scope["loan_dates"] = loan_dates
                service_day = loan_dates.get("due_date")
                if not hours:
                    scope.update(date=service_day, date_source=loan_dates.get("due_date_source"))
                if service_day:
                    for row, sc in applicable:
                        if sc["notice_kind"] == "temporary":
                            return_policy = _return_policy(row, sc, loan_dates)
                            if return_policy:
                                return_policies[row["chunk_id"]] = return_policy
                # 明确的原到期日已落在公告重叠边界时，补归还日也无法消除原文歧义。
                overlap = any(policy["kind"] == "overlap" for policy in return_policies.values())
                if clarification and not overlap:
                    scope["clarification"] = clarification
                    continue
            temporary = [row for row, sc in applicable if sc["notice_kind"] == "temporary"
                         and (_active(sc, service_day) or row["chunk_id"] in return_policies)]
            policy = [row for row, sc in applicable if sc["notice_kind"] == "policy"
                      and sc.get("reader_group") in (None, scope["reader_group"])]
            # 生效的临时安排仅覆盖当前借阅事项，其他事项仍各自查找规则。
            selected = temporary or policy
            if aspect == "holiday_return" and service_day and not temporary:
                gaps.append("现有归档无适用于该原到期日的延期通知，无法按该通知判断是否超期。")
                continue
            if selected:
                ranked = rank_candidates(store, question, 1, rows=selected, ranker=ranker,
                                         trace=trace, topic="library", stage="loan:" + aspect, fallback=True)
                groups.append(ranked)
                if aspect == "holiday_return" and temporary and ranked:
                    selected_row = ranked[0]
                    return_policy = return_policies.get(selected_row["chunk_id"])
                    # 公告中的归还截止，与借阅规则本身是否适用分别判断。
                    deadline = _notice_date(_RETURN_LIMIT.search(_search_text(selected_row["text"])),
                                            _scope(selected_row), "effective_to")
                    planned = loan_dates.get("return_date")
                    loan_dates.update(extension_until=deadline,
                                      within_extension=planned <= deadline if planned and deadline and not return_policy else None)
                    if return_policy:
                        scope["return_policy"] = return_policy
            else:
                gaps.append("现有资料没有适用于所问读者、馆舍或日期的借阅证据。")
        scope["campus"] = scope["campus"] or _CHENGDU

    hits = {}
    for group in groups:
        for row in group:
            hits.setdefault((row["version_id"], row["chunk_id"]), row)
    return list(hits.values())[:limit], scope
