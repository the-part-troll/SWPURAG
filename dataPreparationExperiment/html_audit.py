"""只读检查当前 HTML。按文档版本和 ordinal 看相邻关系，保留原有分块与文本。"""

import csv
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path


# 基线中频繁出现的七种独立栏目词。只用于抽查，并非完整的标题词典。
HEADINGS = ("个人简介", "代表性成果", "研究领域", "主要研究项目", "研究团队", "个人经历", "教育背景及工作经历")
TOPICS = {
    "faculty": "教师主页", "college_info": "学院资料", "contacts": "通讯录",
    "academic": "教务", "student_aid": "学生资助", "library": "图书馆",
    "school_calendar": "校历", None: "未填主题",
}
ARTICLE = re.compile(r"^第[一二三四五六七八九十百千]+条")
ITEM = re.compile(r"^（[一二三四五六七八九十百千]+）")
NAV = re.compile(r"^(?:【关闭】$|上一条[：:]|下一条[：:])")
RULES = {
    "栏目独立": "教师页正文逐字等于七个栏目词之一。关联列给出紧随其后的块，未判断从属关系。",
    "长块": "正文超过 1,200 字符。该阈值来自部分学院 HTML 的历史分段设置。",
    "条文分项": "第×条后连续出现的（一）等中文编号条目，遇到其他文本即停止。关联列为条文首块。",
    "边界连字": "同一来源段相邻两片，前片恰为 1,200 字符，边界两侧同为汉字、英文字母或数字。关联列为前片。",
    "缺少科室名": "通讯录中 contact_scope 已记录联系渠道，但 office 为空。不可据此推定所属科室。",
    "页面控件": "去除首尾空白后等于【关闭】，或以‘上一条’‘下一条’及冒号开头。",
}


def _export(out, records):
    fields = {
        "rule": "筛查条件，见下表。", "chunk_id": "命中条件的原始块 ID。",
        "related_id": "同一版本内的关联块 ID。无关联或无后续块时留空。",
        "topic": "由 versions.topic 映射的资料类别。", "version_id": "文档版本 ID。",
        "ordinal": "块在该版本中的序号。", "chars": "正文字符数，含空白和换行。",
        "title": "当前文档标题。", "raw_path": "相对于项目 data 目录的原始文件路径。",
        "heading": "独立栏目词的原文，其余条件留空。",
        "flagged_heading": "独立栏目词是否已被旧版 faculty_scope.heading 标记，1 为是，0 为否。",
        "next_has_name": "下一块是否逐字出现教师姓名。1 为是，0 为否。无姓名、无下一块、下一块属于七种栏目词或与当前条件无关时留空。",
    }
    with (out / "html_review.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(records)
    lines = [
        "# html_review.csv 字段说明", "",
        "每行是一条筛查记录。不同条件可能命中同一块。清单只辅助回查，不能用来直接删除正文。", "",
        "| 字段 | 含义 |", "| --- | --- |", *[f"| `{k}` | {v} |" for k, v in fields.items()],
        "", "| 筛查条件 | 判定与关联 |", "| --- | --- |", *[f"| {k} | {v} |" for k, v in RULES.items()],
        "", "独立栏目词限定为" + "、".join(HEADINGS) + "。", "",
    ]
    (out / "html_review-help.md").write_text("\n".join(lines), encoding="utf-8")


def _examples(rows, out):
    """仅当固定案例的 ID 与原文仍匹配时，才呈现相应解释。"""
    def matches(pairs):
        return all(i in rows and text in rows[i]["text"] for i, text in pairs.items())

    def source(i):
        path = Path(__file__).resolve().parents[1] / "data" / rows[i]["raw_path"]
        if not path.is_file():
            return ""
        try:
            url = Path(os.path.relpath(path, out)).as_posix()
        except ValueError:  # 在其他盘符运行临时验证时仍可查阅原件。
            url = path.as_uri()
        return f" [本地原页]({url})"

    notes = []
    if matches({45147: "研究领域", 45148: "消费者行为、旅游管理、人工智能、低碳经济",
                72056: "消费者行为、旅游管理、人工智能、低碳经济"}) and (
            rows[45148]["title"] == rows[72056]["title"] == "赵琴琴"
            and rows[45148]["text"] == rows[72056]["text"]):
        notes.append("**教师与研究方向。** `45147` 只有“研究领域”，`45148` 是“消费者行为、旅游管理、人工智能、低碳经济”。"
                     "教师姓名“赵琴琴”见页面标题。另一个同名页面的 `72056` 与 `45148` 逐字相同。"
                     "核对时应分清一条事实与多个出处。" + source(45148))
    if matches({2244: "代表性成果", 2245: "代表性主研项目"}):
        text = rows[2245]["text"]
        sections = [(n, line.strip()) for n, line in enumerate(text.splitlines(), 1)
                    if line.strip() in {"论文成果", "专著", "科研与教学获奖", "专利", "代表性主研项目"}]
        if len(sections) >= 2:
            sequence = "、".join(f"第 {n} 行“{label}”" for n, label in sections)
            notes.append(f"**一个块中混入多个栏目。** `2244` 是“代表性成果”。`2245` 共 {len(text):,} 字符、"
                         f"{len(text.splitlines())} 行，可直接定位到{sequence}。若因一篇论文召回整块，还会带回无关的项目和专利。"
                         + source(2245))
    if matches({58311: "and reconstruction, e", 58312: "nhanced oil and gas"}) and (
            rows[58311]["text"].endswith("reconstruction, e") and rows[58312]["text"].startswith("nhanced")):
        notes.append("**同一段中间断词。** 英文培养方案 `58311` 末尾是 `reconstruction, e`，"
                     "`58312` 开头是 `nhanced oil and gas`。原网页中的单词 `enhanced` 跨越切点。"
                     "这个现象发生在入库阶段，送往向量接口时已经存在。" + source(58311))
    if matches({721: "本科学生", 722: "可续借1次", 724: "研究生、在职教职工", 725: "可续借2次"}):
        notes.append("**适用对象决定答案。** `721`“本科学生、短训班学员、留学生、进修生”对应 `722`“可续借1次”。"
                     "`724`“研究生、在职教职工”对应 `725`“可续借2次”。同一网页包含不同规则，单靠网址无法确定用户适用哪一条。"
                     + source(721))
    if matches({850: "不授予学士学位", 854: "退学、取消学籍或被开除学籍的"}):
        notes.append("**分项缺少结论。** `854` 写着“（四）退学、取消学籍或被开除学籍的”。"
                     "对应结论“不授予学士学位”保存在 `850` 的第五条开头。只看前后各一块仍然取不到这个条件的后果。"
                     + source(854))
    if matches({730: "延长图书馆开放时间", 731: "2026年10月19日至12月18日",
                817: "延长图书馆开放时间", 818: "2025年10月20日至12月20日"}):
        notes.append("**同题通知在不同年份适用。** `730` 和 `817` 的标题都是“关于延长图书馆开放时间的通知”。"
                     "`731` 的适用期为 2026 年 10 月 19 日至 12 月 18 日，`818` 则是 2025 年 10 月 20 日至 12 月 20 日。"
                     "按标题去重会混淆两期通知。2026 年" + source(731) + "，2025 年" + source(818))
    if matches({3453: "下一条：2025级油气储运工程专业人才培养方案", 3454: "【关闭】"}):
        notes.append("**网页按钮混入正文。** 在海洋油气工程培养方案发布页，`3453` 的“下一条”指向油气储运工程，"
                     "`3454` 的“【关闭】”对应关闭窗口的链接。前者甚至会带入另一专业的名称。复查时要区分发布页和实际附件。"
                     + source(3454))
    return notes


def analyze(db, out):
    """从当前版本获取 HTML，按版本内顺序统计。辅助文件只写入指定目录。"""
    docs = defaultdict(list)
    topics = defaultdict(list)
    rows = {}
    for row in db.execute("""
        SELECT c.id,c.version_id,c.ordinal,c.text,c.locator,v.title,v.topic,v.raw_path
        FROM documents d JOIN versions v ON v.id=d.current_version_id
        JOIN chunks c ON c.version_id=v.id
        WHERE json_extract(c.locator,'$.kind')='html'
        ORDER BY c.id
    """):
        docs[row["version_id"]].append(row)
        topics[row["topic"]].append(row)
        rows[row["id"]] = row

    flags = []
    labels = Counter()
    not_tagged = no_name = next_count = channels = boundaries = 0
    for group in docs.values():
        group.sort(key=lambda x: x["ordinal"])
        article = previous = prev_loc = None
        for index, row in enumerate(group):
            loc = json.loads(row["locator"])
            text, topic, cid = row["text"], row["topic"], row["id"]
            following = group[index+1] if index+1 < len(group) else None

            def flag(name, other=None, heading="", marked="", has_name=""):
                flags.append((name, cid, other["id"] if other else "", TOPICS.get(topic, topic),
                              row["version_id"], row["ordinal"], len(text), row["title"], row["raw_path"],
                              heading, marked, has_name))

            if topic == "faculty" and text in HEADINGS:
                labels[text] += 1
                scope = loc.get("faculty_scope", {})
                marked = int(bool(scope.get("heading")))
                not_tagged += 1 - marked
                name = scope.get("name")
                has_name = ""
                if following and name and following["text"] not in HEADINGS:
                    next_count += 1
                    has_name = int(name in following["text"])
                    no_name += 1 - has_name
                flag("栏目独立", following, text, marked, has_name)
            if len(text) > 1200:
                flag("长块")
            if NAV.match(text.strip()):
                flag("页面控件")
            if ARTICLE.match(text.strip()):
                article = row
            elif article and ITEM.match(text.strip()):
                flag("条文分项", article)
            else:
                article = None
            scope = loc.get("contact_scope", {})
            if topic == "contacts" and scope.get("channels"):
                channels += 1
                if not scope.get("office", "").strip():
                    flag("缺少科室名")
            if (previous and loc.get("source_paragraph") is not None
                    and loc["source_paragraph"] == prev_loc.get("source_paragraph")
                    and loc.get("segment", 0) == prev_loc.get("segment", 0) + 1):
                boundaries += 1
                edge = previous["text"][-1:] + text[:1]
                if len(previous["text"]) == 1200 and re.fullmatch(r"[a-zA-Z]{2}|\d\d|[\u4e00-\u9fff]{2}", edge):
                    flag("边界连字", previous)
            previous, prev_loc = row, loc

    _export(out, flags)
    counts = Counter(f[0] for f in flags)
    lines = [
        "## 2. HTML 页面中的信息归属与分段边界", "",
        f"共 {len(docs):,} 份当前 HTML 文档、{len(rows):,} 块。按 `versions.topic` 分组。"
        "长度按原始字符数统计，含空白。1,200 字符来自部分学院页面的历史分段设置，和模型的 Token 上限无关。", "",
        "| 主题 | 文档 | 正文块 | 少于 20 字符 | 短块占比 | 超过 1,200 字符 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, group in sorted(topics.items(), key=lambda kv: -len(kv[1])):
        short = sum(len(r["text"]) < 20 for r in group)
        long = sum(len(r["text"]) > 1200 for r in group)
        lines.append(f"| {TOPICS.get(key,key)} | {len({r['version_id'] for r in group}):,} | {len(group):,} | "
                     f"{short:,} | {short/len(group):.1%} | {long:,} |")
    labels_text = "、".join(f"“{k}”{labels[k]:,} 次" for k in HEADINGS)
    lines += [
        "", "### 2.1 哪些情况值得抽查", "",
        f"- **教师栏目。** 限定正文逐字等于七个栏目词，共 {counts['栏目独立']:,} 块。其中{labels_text}。"
        f"有 {not_tagged:,} 块未被旧字段 `faculty_scope.heading` 标为标题，仅看这个字段会漏掉部分常见栏目词。",
        f"- **姓名可见性。** 对上述栏目，限定有姓名记录、同版本有下一块且下一块不属于这七个词。"
        f"满足条件的 {next_count:,} 处中，有 {no_name:,} 处下一块未逐字出现该姓名。"
        "这只反映正文能否直接匹配姓名，不能证明相邻块一定隶属于该栏目，也未计算简称与英文名。",
        f"- **入库时切段。** 同一 `source_paragraph` 内 `segment` 连续的切点有 {boundaries:,} 处。"
        f"其中 {counts['边界连字']:,} 处前片恰满 1,200 字符，切点两侧同为英文字符、数字或汉字。空格也可能在边界被去掉，需对照原页。",
        f"- **条文和通讯录。** 在“第×条”后连续出现的“（一）”等分项共 {counts['条文分项']:,} 块。"
        f"通讯录中 {channels:,} 块保留了联系渠道，其中 {counts['缺少科室名']:,} 块的 `office` 为空。"
        "这些号码可能是上一科室的续行，不能直接认定无效，也不宜自动接到上一行。",
        f"- **网页控件。** “【关闭】”和以“上一条”“下一条”加冒号开头的片段共 {counts['页面控件']:,} 块。",
        "", "### 2.2 对照原页的典型片段", "",
        *[f"- {note}" for note in _examples(rows, out)], "",
        f"[HTML 复查清单](html_review.csv) 记录 {len(flags):,} 个条件命中，涉及 {len({f[1] for f in flags}):,} 个不同块。"
        "这些是定向筛查结果，不能相加作为错误率。清单按 ID 回查，未另行导出电话和邮箱。"
        "详见[字段和条件](html_review-help.md)。", "",
    ]
    return "\n".join(lines)
