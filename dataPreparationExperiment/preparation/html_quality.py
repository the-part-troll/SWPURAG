"""第三阶段质量检查。这里的案例只用于建库后验证，不参与正文生成或检索排序。"""

from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
import re
import sqlite3
from urllib.parse import quote

from .source import DB, require, dump
from .quality import distribution
from .report import write_csv
from .chunking import SOFT, PARENT
from .html import supplements


def baseline(docs, contacts):
    counts = defaultdict(Counter)
    old_channels = 0
    versions = {d["version_id"]: d for d in docs if d["phase"] == "html"}
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as conn:
        for vid, text, locator in conn.execute(
            "SELECT version_id,text,locator FROM chunks WHERE version_id IN ("
            + ",".join("?" for _ in versions) + ") ORDER BY id", tuple(versions)
        ):
            doc = versions[vid]
            counts[doc["id"]].update(total=1, short=int(len(text) < 20))
            counts[doc["id"]]["longest"] = max(counts[doc["id"]]["longest"], len(text))
            if doc["topic"] == "contacts":
                for channel in json.loads(locator)["contact_scope"]["channels"]:
                    # 原来同一个段落可能包含两个岗位，各号码只核对是否还在同一文档。
                    require(channel["raw"] in contacts[doc["id"]], f"通讯录渠道缺失，文档 {doc['id']}")
                    old_channels += 1
    for d in versions.values():
        require(counts[d["id"]]["total"] == d["baseline_chunks"], "旧块范围有变化")
    return dict(
        total=sum(c["total"] for c in counts.values()), short=sum(c["short"] for c in counts.values()),
        longest=max(c["longest"] for c in counts.values()), channels=old_channels,
    )


def examples(db):
    # 断言要求证据在同一份检索输入内，不能靠把不同子块拼起来通过。
    targets = [
        (11, "721、722", "本科学生、短训班学员", "可续借1次", "续借期30天"),
        (11, "724、725", "研究生、在职教职工", "可续借2次", "续借期30天"),
        (22, "850、854", "第五条", "不授予学士学位", "退学、取消学籍或被开除学籍的"),
        (9, "", "成都总馆", "借还书处", "8:00--22:00"),
        (9, "", "成都分馆", "各阅览区、咨询处", "8:00--22:00"),
        (13, "", "7月20日-8月26日", "开放地点：总馆", "开放时间：9:00-21:00"),
        (12, "730、731", "2026年10月19日至12月18日", "22:30"),
        (17, "817、818", "2025年10月20日至12月20日", "22:30"),
        (18, "", "国庆节", "9月20日", "10月10日", "正常上班上课"),
        (15, "", "报名时间是如何安排的", "2026年10月9日至12日", "2026年10月15日至24日"),
        (36, "", "分类：奖学金", "王涛英才奖学金", "元/人•年", "10000"),
        (994, "", "课程代码：S2222101", "新时代中国特色社会主义理论与实践", "学分：2", "开课学期/秋：√", "开课学期/春：√"),
        (239, "", "对应关系：现代汉语", "毕业生能力要求/1.1：√", "毕业生能力要求/3.4：√"),
        (707, "", "081700 化学工程与技术（全日制）", "初试总分：264"),
        (1965, "58311、58312", "enhanced oil and gas"),
        (1804, "50898", "补测时间", "2025年11月5日"),
        (222, "", "五、主干学科", "工商管理"),
        (41, "", "助管、助教申请流程", "用人单位选聘", "用人单位培训", "学生上岗"),
        (41, "", "助研申请流程", "导师选聘", "导师培训", "学生上岗"),
        (42, "", "自主招聘路径", "辅导员审批", "用人单位正式录用学生", "学生上岗"),
        (42, "", "统筹招聘路径", "数字学工提名学生", "报到", "学生上岗"),
        (48, "", "评选项目：研究生国家奖学金", "博士研究生30000元", "硕士研究生20000元"),
        (48, "", "评选项目：研究生国家助学金", "停止、恢复或终止资金发放", "停发6个月助学金"),
        (48, "", "评选项目：中国石油奖学金", "评定程序", "评审材料时间规范"),
        (1395, "", "硕士点", "应用经济学", "代码：020200", "学术学位"),
        (1395, "", "博士点", "石油工程管理", "代码：0820Z1", "备注：暂停"),
        (1395, "", "硕士点", "工商管理（MBA）", "125100", "专业学位"),
        (1804, "", "预约时间", "2025年10月31日至11月4日", "乐健APP"),
        (198, "", "专业学位硕士授权点：地质工程（专业领域）", "培养方向：油气勘探地质工程"),
        (2155, "", "工作内容：答辩资格审查", "学位论文答辩申请书"),
    ]
    cases = []
    for did, old, *markers in targets:
        row = db.execute(
            "SELECT chunk_id,parent_id,search_text FROM retrieval_chunks WHERE doc_id=? AND "
            + " AND ".join("instr(search_text,?)>0" for _ in markers) + " ORDER BY chunk_id LIMIT 1",
            (did, *markers),
        ).fetchone()
        require(row is not None, f"文档 {did} 证据缺失或分离 {markers}")
        cases.append((did, old, row["parent_id"], row["chunk_id"], " · ".join(markers), row["search_text"]))
    require(cases[0][2] != cases[1][2] and cases[3][2] != cases[4][2], "不同读者或馆舍共用了父块")
    require("可续借2次" not in cases[0][-1] and "可续借1次" not in cases[1][-1], "读者权限混入其他类别")
    require("学术型硕士学科门类" not in cases[-2][-1], "专业学位行沿用了前一组列名")
    mba = db.execute("SELECT search_text FROM retrieval_chunks WHERE chunk_id=75018").fetchone()
    require(mba and "MBA中心招生办公室" in mba[0] and "83032769、83032755、83032759" in mba[0],
            "MBA 中心招生办公室号码未合并")
    require(not db.execute("SELECT 1 FROM retrieval_chunks WHERE doc_id=48 AND instr(search_text,'详见附件1。')").fetchone(),
            "独立的附件提示仍参与检索")
    require(not db.execute("SELECT 1 FROM parents WHERE doc_id=194").fetchone(), "发布页控件误入索引")
    require(db.execute("SELECT count(*) FROM retrieval_chunks WHERE doc_id IN (18,20,21)").fetchone()[0] == 7,
            "校历范围异常")
    return cases


def measure(db, docs, stats, boundary, info):
    subset = {d["id"]: d for d in docs if d["phase"] == "html"}
    contacts = defaultdict(str)
    old_hash, full_hash = hashlib.sha256(), hashlib.sha256()
    ready, before = Counter(), 0
    texts, inputs = set(), set()
    for row in db.execute("SELECT * FROM retrieval_chunks ORDER BY chunk_id"):
        payload = (dump(tuple(row)) + "\n").encode("utf-8")
        full_hash.update(payload)
        if row["chunk_id"] <= boundary:
            before += 1
            old_hash.update(payload)
        else:
            require(row["doc_id"] in subset, "新增索引超出本阶段范围")
            inputs.add(row["search_text"])
            ready["short_input"] += int(len(row["search_text"]) < 20)
            require(not re.search(r"【关闭】|(?:上一条|下一条)[：:]|当前位置[：:]|已下载次|（签字）：", row["search_text"]),
                    f"控件或空签字栏进入检索 {row['chunk_id']}")
    require(old_hash.hexdigest() == info["metrics"]["retrieval_sha256"], "教师检索输入或顺序发生变化")
    for row in db.execute(
        """SELECT c.id,c.text,c.status,p.doc_id,p.kind FROM chunks c JOIN parents p ON p.id=c.parent_id
           WHERE c.id>? ORDER BY c.id""", (boundary,)
    ):
        t = row["text"]
        if row["kind"] == "contact":
            contacts[row["doc_id"]] += t + "\n"
        if row["status"] == "ready":
            texts.add(t)
            ready.update(total=1, short=int(len(t) < 20), contact_short=int(len(t) < 20 and row["kind"] == "contact"))
            ready["longest"] = max(len(t), ready["longest"])
            require(re.search(r"[a-zA-Z\u3400-\u9fff]", t), f"纯数字或孤立符号 {row['id']}")
    ready.update(distinct_text=len(texts), distinct_search=len(inputs))
    prior = baseline(docs, contacts)
    sums = Counter()
    for c in stats["per_doc"].values():
        sums.update(c)
    require(sums["ready"] == ready["total"] == len(stats["sizes"]["child"]), "阶段子块统计不一致")
    require(sums["review"] == len(stats["review"]), "隔离条数不符")
    stats["award_names"] = {
        r["id"]: r["prefix"].split("评选项目：")[-1]
        for r in db.execute(
            """SELECT c.id,p.prefix FROM chunks c JOIN parents p ON p.id=c.parent_id
               WHERE p.doc_id=48 AND json_extract(c.locator,'$.source')='awards'"""
        )
    }
    require(len(stats["award_names"]) == 18 and len(set(stats["award_names"].values())) == 6,
            "通知附件项目或字段组数有误")
    require(not db.execute("""SELECT 1 FROM retrieval_chunks r JOIN chunks c ON c.id=r.chunk_id
                              WHERE c.status<>'ready'""").fetchone(), "待复核内容进入检索")
    stats["previews"] = {
        r["id"]: "号码已隐去，请查看原表" if r["kind"] == "contact" else r["text"]
        for r in db.execute("""SELECT c.id,p.kind,c.text FROM chunks c JOIN parents p ON p.id=c.parent_id
                                WHERE c.id>? AND c.status='review'""", (boundary,))
    }
    stats["duplicates"] = db.execute(
        """SELECT doc_id,group_concat(chunk_id,'、') FROM
           (SELECT * FROM retrieval_chunks WHERE chunk_id>? ORDER BY chunk_id)
           GROUP BY search_text HAVING count(*)>1 ORDER BY doc_id""", (boundary,)
    ).fetchall()
    overview = dict(
        resolved=stats["resolved"],
        pages=len(subset), outcomes=dict(Counter(d["html_result"] for d in subset.values())),
        with_images=sum(n > 0 for n, _, _ in stats["page_info"].values()),
        old=prior, ready=dict(ready), aggregate=dict(sums), tables=len(stats["tables"]),
        table_modes=dict(Counter(t[2] for t in stats["tables"])),
        review_reasons=dict(Counter(row[-1] for row in stats["review"])),
        structural=dict(Counter(r[-1] for r in stats["structure"])),
        child_tokens=distribution(stats["sizes"]["child"], SOFT),
        parent_tokens=distribution(stats["sizes"]["parent"], PARENT),
        beyond_480_chars=sum(r[-2] > 480 for r in stats["long"]),
    )
    return dict(
        html=overview, faculty_ready=before, ready=before + sums["ready"],
        total_parents=db.execute("SELECT count(*) FROM parents").fetchone()[0],
        total_chunks=db.execute("SELECT count(*) FROM chunks").fetchone()[0],
        reviewed_chunks=info["metrics"]["reviewed_chunks"],
        faculty_retrieval_sha256=old_hash.hexdigest(), retrieval_sha256=full_hash.hexdigest(),
    ), examples(db)


TOPICS = {
    "college_info": "学院资料", "contacts": "通讯录", "academic": "教务",
    "student_aid": "学生资助", "library": "图书馆", "school_calendar": "校历",
    None: "学校概况、公告和研招",
}


def export(out, docs, stats, metrics, cases):
    by_id = {d["id"]: d for d in docs}
    totals = defaultdict(Counter)
    rows, only = [], []
    with (out / "sources.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for d in docs:
            f.write(dump(d) + "\n")
    for did, c in stats["per_doc"].items():
        d = by_id[did]
        images, pdf, video = stats["page_info"][did]
        outcome = d["html_result"]
        linked = "、".join(map(str, d["pdf_ids"]))
        bucket = totals[TOPICS[d["topic"]]]
        bucket.update(c)
        bucket.update(docs=1, old=d["baseline_chunks"], empty=int(not c["parents"]))
        rows.append((
            did, TOPICS[d["topic"]], d["doc_type"], d["unit"], d["title"], outcome,
            d["baseline_chunks"], c["lines"], c["headings"], c["omitted"], c["grid"],
            c["parents"], c["ready"], c["review"], images, int(pdf), int(video), linked,
            d["published_at"] or d["displayed_date"], d["raw_path"],
        ))
        if not c["parents"]:
            only.append((did, d["title"], outcome, linked, d["url"], d["raw_path"]))
    write_csv(out / "statistics.csv",
              "文档ID 主题 类型 发布单位 标题 处理结果 旧块数 规范化行数 栏目行 其他未索引行 表格数据行 "
              "父块数 可检索子块数 待复核子块数 图片数 内嵌PDF 视频 关联PDF文档ID 发布日期 原件路径", rows)
    write_csv(out / "source_only.csv", "文档ID 标题 处理结果 关联PDF文档ID 网址 原件路径", only)
    write_csv(out / "review.csv", "文档ID 父块ID 子块ID 起始行 结束行 复核原因", stats["review"])
    write_csv(out / "reviewed.csv", "文档ID 原待审子块ID 现父块ID 现子块ID 处理依据 来源文件 材料位置", stats["review_log"])
    write_csv(out / "structure.csv", "文档ID 规范化行号 未单独索引原因", sorted(stats["structure"]))
    write_csv(out / "long_inputs.csv", "文档ID 父块ID 子块ID 含前缀字符数 Qwen词元数", stats["long"])
    write_csv(out / "tables.csv", "文档ID 表序号 解析方式 物理行数 结构化数据行数 行列异常数", stats["tables"])
    write_csv(out / "table_rows.csv", "文档ID 表序号 表内行号 规范化行号 子块ID", stats["rows"])
    write_csv(out / "examples.csv", "文档ID 旧块ID 新父块ID 新子块ID 同一检索输入中的核对词",
              [row[:5] for row in cases])
    report(out, by_id, stats, metrics, cases, totals, only)


def report(out, docs, stats, metrics, cases, totals, only):
    m = metrics["html"]
    old, new, t = m["old"], m["ready"], m["aggregate"]
    n = m["outcomes"]
    pt, ct = m["parent_tokens"], m["child_tokens"]
    modes = m["table_modes"]

    def anchor(i):
        return f"[{i}](../../../data/{docs[i]['raw_path']})"

    def material(i, key, title):
        file = docs[i]["supplements"][key]["file"]
        return f"[{title}](../../supplements/html/{quote(file)})"

    lines = [f"""# 第三阶段 · HTML 清洗与父子分块质量报告

本轮核验并处理 **{m['pages']} 份非教师 HTML**。其中 **{n['已分块']} 份**含可分块正文，新增 **{t['ready']:,} 个可检索子块**、**{t['review']} 个待复核子块**，共 {t['parents']:,} 个父块。其余 **{len(only)} 份**保留原件和附件关系，没有生成正文块。

加入已审核的教师主页后，[实验数据库](corpus.sqlite3) 包含 {metrics['total_parents']:,} 个父块和 {metrics['total_chunks']:,} 个子块。**{metrics['ready']:,} 个子块**可通过检索视图读取。原教师库 {metrics['faculty_ready']:,} 条检索记录的 ID、父块、所属文档和检索文本摘要与上轮一致。120 份 PDF 仍待处理。

[仍待审核](review.csv) · [已处理记录与新旧编号](reviewed.csv) · [仅保留来源的页面](source_only.csv) · [逐页统计](statistics.csv) · [表格清单](tables.csv) · [表格行定位](table_rows.csv) · [样例索引](examples.csv) · [结构处理](structure.csv) · [长输入](long_inputs.csv) · [运行记录](manifest.json)

## 1. 建议先核对的内容

原有 {len(m['resolved'])+t['review']} 个待复核子块中，已处理 {len(m['resolved'])} 个。下表是余下的 {t['review']} 个。每条都保留在独立父块内，不参与初检或上下文扩展。文档编号链接指向本地原件。

| 复核原因 | 数量 | 子块 ID | 原件 |
| --- | ---: | --- | --- |"""]
    for reason, count in m["review_reasons"].items():
        group = [row for row in stats["review"] if row[-1] == reason]
        links = "、".join(anchor(i) for i in dict.fromkeys(row[0] for row in group))
        ids = "、".join(str(row[2]) for row in group)
        lines.append(f"| {reason} | {count} | {ids} | {links} |")
    lines += [
        "",
        "### 逐条对照",
        "",
        "为方便核对编号，下面按子块 ID 展示待审正文。联系方式仅在本地实验库及原件中可查。",
        "",
        "| 子块 ID | 原件 | 规范化行 | 正文或说明 |",
        "| ---: | --- | ---: | --- |",
    ]
    for did, _, cid, first, last, _ in stats["review"]:
        location = str(first) if first == last else f"{first}～{last}"
        preview = stats["previews"][cid].replace("|", "｜").replace("\n", " ")
        lines.append(f"| {cid} | {anchor(did)} | {location} | {preview} |")
    lines += [
        "",
        f"- **培养方案。** {anchor(239)} 的“中国现当代文学作品选读”一行有一个勾跨过多个指标列。"
        f"{anchor(996)} 和 {anchor(1003)} 的个别课程行只写了类别。请核对是否能从原件判断具体含义。",
        f"- **图文。** {anchor(10)} 的“馆舍位置”后面是图片，尚无可以核对的文字说明。",
        "",
        "### 已核对的日期、流程和表格",
        "",
        f"- 子块 73505 依据人工核定，将{anchor(1804)} 的预约日期从 2024 年修正为 2025 年 10 月 31 日至 11 月 4 日。"
        "原始网页保留原年份，回查时同时显示两者。",
        f"- 子块 70684、70685 读取{material(41,'assistants','研究生三助流程')}。助管与助教由用人单位选聘、培训，助研由导师选聘、培训。",
        f"- 原子块 70688 读取{material(42,'jobs','本科生勤工助学文字流程')}。自主招聘与统筹招聘分别对应 {'、'.join(map(str, m['resolved'][70688]))}，共享一个父块。Mermaid 版本只作对照。",
        f"- 原子块 70723 关联{anchor(48)} 的{material(48,'awards','通知附件1')}。每个项目独立成组，名额及标准、申请条件、评定程序及材料时间分别成块。"
        "申请条件中对其他项目的引用按表格原文保留，使用时还应结合通知的参评范围。",
        f"- 原子块 73229 读取{material(1395,'degrees','学位点构成表')}，每行一个子块。博士点和硕士点中代码 0820Z1 的石油工程管理均保留“暂停”。"
        f"原件 {anchor(1395)} 的概述子块 73228 还列有“项目管理”，转写表未单列该项。两处各按原文保留，不能据此推断项目管理是否停招。",
        "",
        "| 奖助学金项目 | 名额和标准 | 条件 | 程序和时间 |",
        "| --- | ---: | ---: | ---: |",
    ]
    projects = m["resolved"][70723]
    for offset in range(0, len(projects), 3):
        a, b, c = projects[offset:offset+3]
        lines.append(f"| {stats['award_names'][a]} | {a} | {b} | {c} |")
    lines += [
        "",
        "### 通讯录续行",
        "",
        f"已将 11 个原本单独成块的号码并入 10 条具名记录。旧库登记的 {old['channels']} 次电话或邮箱记录均能在对应文档找到原写法。"
        "MBA 中心招生办公室的两个续号经用户确认。其他九条依据同一表格中相邻行的点线长度、列宽和右对齐方式判断，尚未由各办公室确认。"
        "仅对下表已核过的原件生效。原编号可用 --inspect 跳转到合并结果。",
        "",
        "| 原件 | 岗位或科室 | 续行旧编号 | 合并后编号 | 依据 |",
        "| --- | --- | --- | ---: | --- |",
    ]
    offices = {e["id"]: e["office"] for e in supplements.catalog()["edits"] if e["action"] == "phone"}
    for did, previous, _, current, basis, _, _ in stats["review_log"]:
        if current in offices:
            lines.append(f"| {anchor(did)} | {offices[current]} | {previous} | {current} | {basis} |")
    lines += [
        "",
        "## 2. 各主题覆盖情况",
        "",
        "| 主题 | 页面 | 仅来源 | 旧块 | 新父块 | 可检索 | 待复核 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, c in sorted(totals.items(), key=lambda x: -x[1]["docs"]):
        lines.append(f"| {name} | {c['docs']} | {c['empty']} | {c['old']:,} | {c['parents']:,} | {c['ready']:,} | {c['review']} |")
    lines += [
        f"| **合计** | **{m['pages']}** | **{len(only)}** | **{old['total']:,}** | **{t['parents']:,}** | **{t['ready']:,}** | **{t['review']}** |",
        "",
        "### 哪些页面没有生成子块",
        "",
        "| 归档页面 | 数量 | 处理方式 |",
        "| --- | ---: | --- |",
        f"| 内嵌 PDF，按发布页网址匹配到现有附件 | {n.get('内嵌PDF已关联', 0)} | 在清单中保留 PDF 文档 ID，留待附件阶段 |",
        f"| 内嵌 PDF，当前清单未匹配到发布页 | {n.get('内嵌PDF未关联', 0)} | 下表列出原件，需核实归档范围 |",
        f"| 只有视频 | {n.get('仅视频', 0)} | 只登记出处，未转写音视频 |",
        f"| 只有附件提示 | {n.get('仅附件说明', 0)} | 未将“见附件”作为规则正文 |",
        "",
        f"例如 {anchor(194)} 的旧块 3453、3454 是下一专业的链接和关闭按钮。清洗后只保留发布页及 PDF 426 的关联。"
        f"原来讨论过的 27065、27075 属于 PDF 859，其发布页为 {anchor(206)}。本次没有解析这两条 PDF 记录。",
        "",
        "未匹配到发布页的 PDF 仅说明按当前清单无法关联，不能断言附件缺失。下列页面优先留待附件阶段核查。",
        "",
        "| HTML 原件 | 标题 |",
        "| --- | --- |",
    ]
    for i, title, reason, *_ in only:
        if reason == "内嵌PDF未关联":
            lines.append(f"| {anchor(i)} | {title.replace('|', '｜')} |")

    lines += [
        "",
        "## 3. 同一子块能否解释清楚适用范围",
        "",
        f"以下 {len(cases)} 组原件对照均已通过。每行的核对词必须出现在同一条 search_text 中。"
        "网页标题、单位、可确认的日期与栏目在共享前缀里，证据正文保存在子块里。旧 ID 与新 ID 分属不同快照。",
        "",
        "| 原件 | 旧块 | 新父块 | 新子块 | 同一检索输入中的核对词 |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for i, previous, parent, cid, markers, text in cases:
        lines.append(f"| {anchor(i)} | {previous or '—'} | {parent} | {cid} | {markers} |")
    lines += [
        "",
        "本科学生与研究生采用不同父块。校外持证人员、外借复印规定也各自独立。"
        "同名的两份延长开放通知分别保留了原件、发布日期和适用时间。学位条文的分项随上位结论保留。"
        "旧块 58311、58312 中跨切点的 enhanced 已在完整英文句段中找到。",
        "",
        f"原件 {anchor(198)} 在同一张表的空行之后将“学术型硕士学科门类”换成“专业学位硕士授权点”。"
        f"程序按第二组表头解释地质工程专业领域。原件 {anchor(2155)} 的答辩材料清单超过单块预算，"
        "各片段共享工作内容和时间，避免后半段材料脱离事项。",
        "",
        "以下为两个实际检索输入，展示正文与前缀的组合方式。",
    ]
    for pos in (2, 11):
        lines += ["", f"**子块 {cases[pos][3]}**", "", "~~~text", cases[pos][-1], "~~~"]
    lines += [
        "",
        "## 4. 长度、重复和分块结构",
        "",
        "旧列覆盖同一批网页的全部旧块。新列包含人工补充材料，只统计允许检索的子块。两列均用未拼前缀的正文计字符数。"
        "本轮移除控件、跳过纯发布页、合并条款并恢复表格行，块数下降不能直接解释为丢失事实或召回率提高。",
        "",
        "| 指标 | 旧 HTML | 本轮可检索正文 |",
        "| --- | ---: | ---: |",
        f"| 块数 | {old['total']:,} | {new['total']:,} |",
        f"| 不足 20 字符 | {old['short']:,}（{old['short']/old['total']:.2%}） | {new['short']:,}（{new['short']/new['total']:.2%}） |",
        f"| 最长字符数 | {old['longest']:,} | {new['longest']:,} |",
        "",
        f"短正文中 {new['contact_short']} 条是通讯录记录。比如“8学分。”需要结合所属专业和专业实践栏目理解。"
        f"加前缀后有 {new['short_input']} 个检索输入短于 20 字符。"
        f"逐字不同的正文有 {new['distinct_text']:,} 种，拼前缀后有 {new['distinct_search']:,} 种。"
        "保留不同出处，不跨文档去重。",
        "",
        "按完整检索输入逐字对比，以下各组在同一原表的不同行重复出现。为便于比对出处，保留各自行号。"
        + " ".join(f"原件 {anchor(i)} 的子块 {ids}。" for i, ids in stats["duplicates"]),
        "",
        "| 含共享前缀 | 中位 Token | P95 | 最大值 | 超过软上限 |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| 可检索子块 | {ct['p50']} | {ct['p95']} | {ct['maximum']} | {ct['over']}（上限 {SOFT}） |",
        f"| 父块，含待复核 | {pt['p50']} | {pt['p95']} | {pt['maximum']} | {pt['over']}（上限 {PARENT}） |",
        "",
        f"用本地 Qwen3-Embedding-0.6B 分词器计数，禁用截断与补齐。{m['beyond_480_chars']} 条超过旧客户端的 480 字符预切线，"
        "详见 [long_inputs.csv](long_inputs.csv)。不同分词器产生的长度可能不同。",
        "",
        f"本轮提取 {t['lines']:,} 行规范化内容，识别 {t['headings']:,} 行栏目，另有 {t['omitted']:,} 行未独立索引。"
        f"其中 {m['structural'].get('采集清单指定排除', 0)} 行按原清单排除，{m['structural'].get('翻页或窗口控件', 0)} 行是翻页或窗口控件。"
        "正文按规范化行号、长段偏移逐段回放。任何未经分类的漏行、重复或错序都会令运行停止。",
        "",
        f"解析到 {m['tables']} 张表，含 {modes.get('单级表头', 0)} 张单级表头、{modes.get('两级表头', 0)} 张两级表头和 "
        f"{modes.get('通讯录', 0)} 张通讯录表等。共生成 {t['grid']:,} 行结构化数据。"
        "一般表格仅继承 HTML 明确声明的跨行单元格。通讯录按本次复核表合并指定续行。版式表继续读内部段落，无表头表保留原值顺序。"
        "表内行号与规范化行号分别见 [table_rows.csv](table_rows.csv)。",
        "",
        "## 5. 如何复查与理解局限",
        "",
        "在项目根目录执行下列命令可查看子块、所属父块、原件和定位。三条命令依次查看普通案例、待核项及本次修订。",
        "",
        "~~~powershell",
        f"python dataPreparationExperiment/run_html.py --dataset {out.name} --inspect {cases[0][3]} {cases[2][3]} {cases[11][3]}",
        f"python dataPreparationExperiment/run_html.py --dataset {out.name} --inspect " + " ".join(str(row[2]) for row in stats['review']),
        f"python dataPreparationExperiment/run_html.py --dataset {out.name} --inspect 75020 73505 70684 70685 70688 70723 73229",
        "~~~",
        "",
        f"{m['with_images']} 个页面的正文区域包含图片，可能是流程图、照片、表格或图标。没有进行 OCR。"
        "经人工转写的图片内容以补充材料为准。原件校验和分块回放能检查机械性遗漏，无法保证每个栏目层级、表头含义及原文事实均正确。"
        "抽样案例用于检查结构，未调用向量模型、重排器或 LLM，未做检索评测。原有 31 题的旧 ID 不能直接应用到本轮。",
        "",
        "[处理逻辑、目录和文件说明](../../HTML_PREPARATION.md) · [原件与选择器](sources.jsonl)",
        "",
    ]
    (out / "quality_report.md").write_text("\n".join(lines), encoding="utf-8")
