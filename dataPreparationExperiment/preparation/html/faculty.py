"""只识别原页上明示的栏目、字段和条目。不根据论文关键词推断研究方向或任职状态。"""

import re

from .parser import extract
from ..chunking import Segment, TARGET, tokens, build_parents
from ..source import read_raw, require

# 使用短标题的完整匹配，避免把“主持科研项目……”等叙述句误当栏目。
TITLES = {
    "basic": r"基本信息|基本情况|教师基本信息|导师信息|个人基本信息|个人信息|个人情况|basicinformation|essentialinformation|contactinformation",
    "bio": r"个人简[介历]|个人介绍|简介|自我介绍|个人概况|个人简介及研究方向|教师简介|个人履历|简历|profile|aboutme|curriculumvitae|biography",
    "education": r"教育背景|教育经历(?:（本科起）)?|学习经历|学习背景|education(?:albackground)?",
    "career": r"工作经历|工作简历|工作经验|任职经历|(?:work|professional|research)experience|employment",
    "experience": r"个人经历|教育(?:背景|经历)?(?:和|及|与|、)?工作经历|学习(?:和|及|与|、)工作经历|学习工作简历|教育与工作背景",
    "research": r"(?:主要)?(?:研究(?:方向|领域|兴趣|内容|方向及领域)|科研方向|学术方向)|研究领域及团队|研究方向及团队|research(?:interests?|fields?|areas?|directions?)",
    "team": r"研究团队|科研团队|团队介绍|团队成员|所属团队|researchteam",
    "teaching": r"(?:主要)?(?:教学及教学研究|教学工作|教学情况|教学研究|讲授课程|主讲课程|授课情况|开设课程|教学课程|承担课程|教授课程|任教课程)|本科教学|教学|teaching(?:courses)?|courses",
    "admission": r"招生与人才培养|招生信息|招生方向|研究生招生|人才培养|(?:硕博[士]?|研究生)招生学科专业|指导学生|招生专业|招生计划|招收研究生|研究生培养",
    "output": r"(?:主要|代表性|学术|科研|研究|课题|代表性科研)?成果(?:及荣誉奖励)?|代表性论文、著作和技术规程|代表性论文、专著、专利|代表性科研业绩",
    "project": r"(?:部分|主要|代表性|承担|主持|参与|主持的|参与的|主要承担的|横纵向|纵向|横向){0,2}(?:主研|研究|科研|科技|基金|教改|横向|纵向|教学研究|在研|科学研究)?项目(?:/课题)?|企业课题|科研课题|科研情况|科研经历|科研工作|科研条件与合作|(?:research)?projects?",
    "paper": r"(?:主要|代表性|发表|主要发表的|代表|部分)?(?:学术|期刊|会议|科研|核心|代表性|教改)?论文(?:成果|[（(]\*?为?通讯作者[）)])?|主要学术期刊|论文著作|论文专著|论文发表|学术会议|(?:selected)?publications?|researchpapers?",
    "book": r"(?:代表性|主要)?(?:专著、教材|专著/教材|专著|著作|教材|著作及教材|学术专著|出版著作)|books?",
    "patent": r"(?:代表性|主要|授权|国家|申请的?|已授权)?(?:发明专利|授权专利|专利|专利申请|专利、软著|专利及软著|发明专利和软著|软件著作权|知识产权)|patents?",
    "award": r"荣誉及获奖|获奖与荣誉|(?:主要|科研与教学|教学|科研|成果|指导学生|个人|科技|学术)?(?:荣誉奖励|荣誉称号|获奖|获奖情况|获奖成果|奖励|奖励情况|教学成果奖|荣誉)|awards?",
    "service": r"学术及社会任职|学术组织任职|学术兼职|学术任职|社会兼职|社会工作任职|社会任职|学术服务|学术交流",
    "other": r"其[他它](?:信息|情况)?|备注(?:其他)?|补充说明|更多信息",
    "subsection": r"(?:部分|近年|已授权|出版|代表性|指导学生|主持|纵向|横向|省部级|个人|国家级|科研|重要|主要|授权|教学|参编){1,3}(?:专著|著作|成果|奖励|课题|获奖|教材|荣誉获奖|专利|标准|获得荣誉)|专利发明|科研获奖与荣誉|技术规程|教材、专著|专著及教材|荣誉获奖",
}
HEAD = [(k, re.compile(v, re.I)) for k, v in TITLES.items()]
FIELDS = re.compile(
    r"姓名|教师姓名|性别|出生年月|籍贯|政治面貌|职称(?:/职务|与职务)?|职务|行政职务|学历(?:/?学位)?|学位|导师资格|"
    r"博导/硕导|硕导/博导|导师类型|学科专业|所属(?:部门|室所|教研室)|教研室|个人主页|联系方式|联系地址|"
    r"电(?:话|子信箱|子邮[件箱])|邮[箱件]|办公(?:室|电话|地址|地点)|邮件地址|联系电话|电子邮件/联系电话|e-?mail",
    re.I,
)
ENUM = re.compile(
    r"^(?:第?[一二三四五六七八九十0-9]{1,3}[、.．。)）]|[(（【\[]\s*[一二三四五六七八九十0-9]{1,3}\s*[\]】)）][.．、]?|[◆●◇◎▶★■▲•▪])\s*"
)
ITEM = re.compile(
    r"^(?:[●■★◆◇◎▶▲•▪◉✓①-⑳]|[lØ]\s+|[\[（(【]\s*\d{1,3}\s*[\]）)】]|"
    r"\d{1,3}\s*[、．](?!\d)|\d{1,3}\s*\.(?!\d)|[一二三四五六七八九十]+、)"
)
LIST = {"paper", "book", "patent", "project", "award", "output", "service", "subsection"}
SKIP = re.compile(
    r"^(?:[【\[]?关闭(?:窗口)?[】\]]?|[上下]一[篇条][:：].*|返回(?:顶部|列表|上页)|"
    r"English|中文版|打印本页|点击(?:次数|量)[:：].*|[-—_/·…]+|…+略|(?:[（(]\d+[)）]\s*)?(?:暂无(?:内容)?|无))$",
    re.I,
)
BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffd\uffff]|\(cid:\d+\)")
BROKEN_YEAR = re.compile(r"^(?:时间：)?(?:19|20)\d{3}(?=[./年])")
MARK = re.compile(r"^[\ue000-\uf8ff](?=\s)")
ONLY_NUMBER = re.compile(r"^(?:[（(\[]?\d{1,3}[\]）).、．]?|[①-⑳])$")
IN_LIST = re.compile(r"(?<=[。；;.!?])\s*(?=\[\d{1,3}\]\s*[^\d])")
CONTINUATION = re.compile(r"(?:19|20)\d{2}(?:[./-]\d{1,2})?\.?|[SE]CI|EI|主研[。.，]|参研[。.]|等")
# 短的编号小标题可带“近五年”“SCI”等修饰语。只在成果列表中识别，不触发常规正文。
SUBTITLES = {
    "论文": "paper",
    "文章": "paper",
    "专著": "book",
    "著作": "book",
    "论著": "book",
    "专利": "patent",
    "专利成果": "patent",
    "软件著作权": "patent",
    "获奖": "award",
    "奖励": "award",
    "荣誉": "award",
    "成果奖": "award",
    "科技奖": "award",
    "课题": "project",
    "项目": "project",
    "成果": "output",
    "标准": "subsection",
    "会议": "subsection",
}


def compact(t):
    return re.sub(r"\s+", "", t).strip("：:【】〔〕[]◆●◇◎▶★■▲•▪")


def heading(text):
    if len(text) > 52:
        return None
    label = compact(ENUM.sub("", text))
    label = re.sub(r"[：:]?[(（](?:代表性的文章|\*?为?通讯作者|近\d+年)[）)]$", "", label)
    # 只在完整栏目名上忽略条目数，显示时仍用原文。
    label = re.sub(r"[：:]?\d+[项篇部]$", "", label)
    if label.endswith(("学院教师个人信息", "学院教师个人基本信息")):
        return "basic"
    return next((k for k, p in HEAD if p.fullmatch(label)), None)


def subheading(text, kind):
    label = compact(ENUM.sub("", text))
    if label in ("主研参研项目", "主持项目", "参研项目") or (
        kind == "project" and label in ("主持", "参与", "参研")
    ):
        return "project"
    if kind not in LIST or not re.fullmatch(r"[\u4e00-\u9fffA-Za-z/与]{2,13}", label):
        return None
    if (
        ENUM.match(text)
        or label in ("标准", "科技奖")
        or re.match(r"^(?:近|发表|【|代表性|部分|授权|专利成果|主要|科研|荣誉/)", label)
    ):
        return next((v for k, v in SUBTITLES.items() if label.endswith(k)), None)


def field(text):
    return FIELDS.fullmatch(compact(re.split("[:：]", text, maxsplit=1)[0]))


def style(text):
    """对行内短字段取其显式类型，正文保留字段名及原值。"""
    if ITEM.match(text):
        return None
    match = re.match(r"^([^:：]{2,22})[:：]\s*(\S.*)", text)
    if match:
        return heading(match[1])


def groups(doc, lines, removed):
    kind, label, head_no = "basic", "", None
    buf = []

    def output():
        if buf:
            return [(kind, label, head_no, buf.copy())]
        return []

    for b in lines:
        text = b.text
        plain = compact(text)
        next_text = lines[b.no].text if b.no < len(lines) else ""
        if FIELDS.fullmatch(plain) and (
            not next_text or SKIP.fullmatch(next_text) or heading(next_text) or field(next_text)
        ):
            yield from output()
            buf.clear()
            removed[b.no] = "空字段名"
            continue
        if (
            SKIP.fullmatch(text)
            or not plain
            or (b.no <= 3 and plain == compact(doc["title"]) and not (buf and field(buf[-1].text)))
        ):
            yield from output()
            buf.clear()
            removed[b.no] = "页面控件、重复页名或空值"
            continue
        tag = heading(text) or subheading(text, kind)
        if tag:
            yield from output()
            buf.clear()
            label = text.strip("：:【】〔〕[]◆●◇◎▶★■▲•▪ ") if re.search("[A-Za-z]", text) else plain
            kind, head_no = tag, b.no
            removed[b.no] = "栏目标题"
            continue
        # 行内“研究方向：……”等只对本行生效，避免污染下方的联系方式或履历。
        inline = style(text)
        if inline:
            yield from output()
            buf.clear()
            yield inline, "", None, [b]
            kind, label, head_no = "bio", "", None
            continue
        if not b.grid and field(text) and kind != "basic":
            yield from output()
            buf.clear()
            kind, label, head_no = "basic", "", None
        elif kind == "basic" and len(text) > 95 and not field(text) and not (buf and field(buf[-1].text)):
            yield from output()
            buf.clear()
            kind, label, head_no = "bio", "", None
        buf.append(b)
    yield from output()


def issue_for(t):
    if BAD.search(t):
        return "乱码或异常控制符"
    if BROKEN_YEAR.match(t):
        return "时间字段疑似五位年份"
    if re.fullmatch(r"[^\w\s]+", t):
        return "仅符号"
    return ""


def records(kind, lines):
    # 基本资料与叙述段落可以合并。编号成果、不同培养层次的课程、经历表记录各自独立。
    buf, size = [], 0

    def combined():
        text = "\n".join(b.text for b in buf)
        issue = ""
        if len(buf) == 1 and (
            ONLY_NUMBER.fullmatch(text)
            or CONTINUATION.fullmatch(text)
            or (len(text) <= 24 and text.endswith(("：", ":")))
            or FIELDS.fullmatch(compact(text))
        ):
            issue = "孤立编号或字段名"
        return Segment(text, buf[0].no, buf[-1].no, issue=issue)

    for b in lines:
        t = b.text
        issue = issue_for(t)
        if issue:
            if buf:
                yield combined()
                buf, size = [], 0
            yield Segment(t, b.no, b.no, issue=issue)
            continue
        numbered = ITEM.match(t) or MARK.match(t)
        distinct = (
            b.grid
            or kind in LIST
            or (kind == "teaching" and re.match(r"^(本科生?|研究生|硕士|博士)[：:]", t))
        )
        unfinished = (
            buf
            and not (b.grid or buf[-1].grid)
            and (
                ONLY_NUMBER.fullmatch(buf[-1].text)
                or buf[-1].text.endswith(("：", ":"))
                or (
                    kind in LIST
                    and not numbered
                    and (buf[-1].text.endswith(("，", ",")) or CONTINUATION.fullmatch(t))
                )
            )
        )
        if buf and not unfinished and (distinct or numbered or buf[-1].grid or size + tokens(t) > TARGET):
            yield combined()
            buf, size = [], 0
        if not buf and kind in LIST and IN_LIST.search(t):
            # 合在一个段落的 [1]…。[2]… 以完整条目为单位切开，并记录各自的原段偏移。
            stops = [0] + [m.end() for m in IN_LIST.finditer(t)] + [len(t)]
            for start, end in zip(stops, stops[1:]):
                yield Segment(t[start:end], b.no, b.no, start, end)
            continue
        buf.append(b)
        size += tokens(t) + 1
    if buf:
        yield combined()


def prepare(doc):
    lines = extract(doc, read_raw(doc))
    removed = {}
    parents = []
    for kind, label, no, blocks in groups(doc, lines, removed):
        prefix = f"{doc['unit']} ｜ 教师主页 ｜ {doc['title']}"
        if label:
            prefix += " ｜ " + label
        parents.extend(build_parents(kind, prefix, no, records(kind, blocks)))
    require(parents, f"没有正文，文档 {doc['id']}")
    return lines, removed, parents
