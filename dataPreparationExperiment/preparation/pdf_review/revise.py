"""本批 PDF 的审核决定。依赖固定的原件和 4.1 结果摘要，不适用其他批次。"""

from collections import Counter
from io import BytesIO

import pdfplumber

from ..pdf_layout.extract import extract_page
from ..pdf_layout.structure import NOISE, analyze, paragraphs, validate
from ..pdf_layout.tables import compact
from ..source import read_raw, require
from .annex import add_annexes


INTRO = {
    2333: "一、燃气安全与完整性管理",
    2334: "一 寒区岩土工程致灾机理及防治",
    2335: "一、岩土地质灾害防灾减灾及防护",
    2336: "一、燃气负荷智能预测技术",
}
GLYPHS = {2321, 2322, 2325, 2326}
SLANTED = {1956: (11,), 1957: (9, 10), 1959: (11, 13)}
FIGURE = "附图一：建筑环境与能源应用工程专业课程体系架构图"


def select_lines(p, keep):
    """修改行号前先记录在 4.1 中的位置，随后统一重建段落、表注和阅读顺序。"""
    for line in p["lines"]:
        line.setdefault("source_lines", [line["line"]])
    p["lines"] = [l for l in p["lines"] if keep(l)]


def team(i, pages):
    first = pages[0]
    cut, = [l["line"] for l in first["lines"] if l["text"] == INTRO[i]]
    select_lines(first, lambda l: l["line"] < cut)
    first["images"] = []
    # 原物理页码不重排。仅留下空页壳，未保留的图注、伪表和章节不进入后续输入。
    for p in pages[1:]:
        p.update(lines=[], tables=[], images=[], assisted=[], ignored=[])
    if i == 2334:
        # 4 栏卡片的职务分布在三行。按纸面列次归位，核验没有增删任何非空白字。
        people = [
            "万旭升 副教授 硕导 院长助理 四川省土木建筑青年科技奖",
            "邱恩喜 副教授 硕导 四川省科技厅评审专家",
            "路建国 博士 讲师 硕导 四川省特聘专家、四川省土木建筑青年科技奖",
            "晏忠瑞 博士 讲师 硕导 四川省峨眉计划“青年人才”",
        ]
        lines = first["lines"][6:9]
        require(Counter(compact("".join(l["text"] for l in lines))) ==
                Counter(compact("".join(people))), "2334 成员栏与原文不一致")
        lines[0].update(text=" ｜ ".join(people), source_lines=[7, 8, 9],
                        box=[min(l["box"][0] for l in lines), lines[0]["box"][1],
                             max(l["box"][2] for l in lines), lines[-1]["box"][3]])
        del first["lines"][7:9]
    members = {2333: {8: (4, 4, 2), 9: (3, 2, 2)}, 2334: {10: (4, 4, 3)},
               2335: {8: (3, 3, 3, 3, 3)}, 2336: {8: (2, 2, 2, 2), 9: (3, 3, 3, 2, 3)}}
    for l in first["lines"]:
        if sizes := members[i].get(l["line"]):
            words = l["text"].split()
            require(sum(sizes) == len(words), f"团队成员列变化 {i}")
            people = []
            for n in sizes:
                people.append(" ".join(words[:n]))
                words = words[n:]
            l["text"] = " ｜ ".join(people)


def numbered(pages):
    """191 的圈号字号与基线不同，4.1 把它排在条文中间或末尾。按原页归还到行首。"""
    for pn, moves in [(3, [(9, 7, "①"), (13, 12, "②"), (15, 13, "③"), (20, 18, "④"), (24, 22, "①")]),
                      (4, [(6, 4, "②")])]:
        p = pages[pn-1]
        for src, dest, marker in moves:
            a, b = p["lines"][src-1], p["lines"][dest-1]
            require(a["text"].startswith(marker), "191 条目标号变化")
            a["text"] = a["text"][1:]
            b.update(text=marker+b["text"], source_lines=[src, dest])
            b["box"][0] = min(b["box"][0], a["box"][0])
        select_lines(p, lambda l: bool(l["text"]))


def close_remark(p):
    """859 第 57 页只缺右侧一段边线。网格与文字中心确认缺口唯一，避免备注重复成段。"""
    t, = p["tables"]
    l, = [l for l in p["lines"] if l["text"] == "无损检测大赛"]
    x0, y0, x1, y1 = l["box"]
    require(t["gaps"] == 1 and t["xs"][13] <= (x0+x1)/2 < t["xs"][14]
            and t["ys"][18] <= (y0+y1)/2 < t["ys"][19]
            and [18, 4, 19, 5, "无损检测"] in t["cells"], "859 备注锚点不符")
    t["cells"].append([18, 13, 19, 14, l["text"]])
    t.update(gaps=0, restored_cell=dict(index=len(t["cells"])-1, source_line=l["line"]))
    p["in_cells"] += len(l["text"])
    select_lines(p, lambda other: other is not l)


def reparse(i, pages, raw):
    """这五页水平线的两端相差不足 0.01 点，方向误判还会把横排字拆成竖排。"""
    with pdfplumber.open(BytesIO(raw)) as pdf:
        for pn in SLANTED[i]:
            page = pdf.pages[pn-1]
            for edge in page.lines:
                if edge["height"] < .01:
                    edge["bottom"] = edge["top"]
                if edge["width"] < .01:
                    edge["x1"] = edge["x0"]
            for c in page.chars:
                require(abs(c["matrix"][1]) < .01 and abs(c["matrix"][2]) < .01,
                        f"发现未经审核的倾斜字符 {i}/{pn}")
                c["upright"] = True
            p = extract_page(page)
            require(len(p["tables"]) == len(p["lines"]) == 1, f"课程设置表未恢复 {i}/{pn}")
            p["reparsed"] = True
            pages[pn-1] = p


def join_sentence(record, pn, expected):
    """仅在已对照原页的两处断句使用。重排段落 ID 后，回写每条物理行及跨页记录。"""
    blocks, pages = record["paragraphs"], record["pages"]
    edge, = [e for e in record["text_links"] if e["end"] == pn]
    left = blocks[edge["block"]-1]
    if not edge["linked"]:
        right = blocks[edge["block"]]
        require(left["refs"][-1][0] == pn-1 and right["refs"][0][0] == pn, "跨页段落不相邻")
        left["refs"].extend(right["refs"])
        left["text"] += right["text"]
        blocks.pop(edge["block"])
        for k, b in enumerate(blocks, 1):
            b["id"] = k
            for page, n in b["refs"]:
                pages[page-1]["lines"][n-1]["block"] = k
        for e in record["text_links"]:
            e["block"] = pages[e["start"]-1]["lines"][e["start_line"]-1]["block"]
    require(expected in compact(left["text"]), f"跨页文字未恢复 {expected}")
    edge.update(linked=True, decision="按原页接续同一句")


def shared(g, row, col, source, value, reason):
    """仅修订逻辑视图。保留原始空格/断词及提供该字段的物理格，供后续回查。"""
    old = row["values"][col]
    if old == value:
        return
    refs = [[r["page"], r["table"], r["origins"][str(col)]] for r in source]
    row.setdefault("reviewed_fields", {})[str(col)] = dict(
        column=g["columns"][col], original=old, sources=refs, reason=reason)
    row["values"][col] = value


def extend_categories(record):
    # 仅限已核定的首格。取物理格结束位置作为上限，禁止对任意空格向下填充。
    # (文档, 续页, 逻辑列) -> 上页末格的预期值。2473 还有同版多份培养方案作旁证。
    allowed = {
        (190, 7, 1): "1、C 语言程序设计 2、数据库原理",
        (2314, 15, 0): "专业模块", (2314, 15, 1): "专业基础课",
        (2314, 22, 0): "其他", (2319, 11, 0): "通识模块", (2319, 11, 1): "综合拓展类",
        (2319, 14, 0): "专业选修模块", (2319, 14, 1): "建环实践模块",
        (2324, 12, 0): "专业模块", (2327, 12, 0): "专业模块",
        (2469, 8, 0): "专业选修课", (2473, 9, 0): "选修课", (2473, 9, 1): "公共选修课",
    }
    for (i, pn, col), label in allowed.items():
        if record["document"]["id"] != i:
            continue
        t = record["pages"][pn-1]["tables"][0]
        g = record["tables"][t["logical_id"]-1]
        last = [r for r in g["rows"] if r["page"] == pn-1][-1]
        first = next(r for r in g["rows"] if r["page"] == pn)
        idx = first["origins"][str(col)]
        cell = t["cells"][idx]
        require(last["values"][col] == label and cell[0] == 0 and not cell[-1], f"共享格改变 {i}/{pn}")
        reason = "上下页同列共享格"
        if i == 2473:
            require(first["values"][2:4] == ["Z3333103", "知识产权"], "公共选修课证据变化")
            reason = "上一页末行类别及同版同号同名课程旁证，仅补类别"
        for r in g["rows"]:
            if r["page"] == pn and r["origins"].get(str(col)) == idx:
                shared(g, r, col, [last, first], label, reason)


def scoring(g):
    # 2337 的类别格和分值格有时同时跨页。按原序号限定类别，避免把“业大赛类”当成新类别。
    rows = g["rows"]
    split = next(r for r in rows if r["page"] == 9 and r.get("continued_at"))
    other = next(r for r in rows if r["page"] == 10)
    require("创新创业大赛类" in split["values"][1] and other["values"][1] == "业大赛类",
            "成果分类断词有变")
    formula = ("Q_m = (n − m + 1) / (∑_{t=1}^{n} t)。"
               "式中，n 为参与科研活动的总人数，m 为参与人的排名，Q_m 为人员权重。")
    entry = None
    for r in rows:
        seq, label = r["values"][:2]
        if seq and (entry is None or entry["values"][0] != seq):
            entry = r
        require(entry is not None, "缺少成果序号")
        if not seq:
            require(r["page"] in (6, 7, 9, 10, 12, 13, 14), "出现未经核对的空序号")
            shared(g, r, 0, [entry], entry["values"][0], "同一成果类别跨页")
            if not label:
                shared(g, r, 1, [entry], entry["values"][1], "同一成果类别跨页")
        if r["values"][0] == "5":
            shared(g, r, 1, [entry, other], split["values"][1], "成果分类在 9、10 页断词")
        remark = r["values"][4]
        if "E.Egghe" in remark and "公式如下" in remark:
            src = other if r is split else r
            shared(g, r, 4, [src], remark.split("公式如下")[0]+formula, "按第 10、14 页备注中的公式图转写")


def merged_course_name(record):
    """通栏文字按物理结构存在首列，逻辑视图不能把它用作课程号。"""
    for g in record["tables"]:
        if g["kind"] != "课程设置" or "课程名" not in g["columns"]:
            continue
        name = g["columns"].index("课程名")
        code = name-1
        if not g["columns"][code].startswith("课程号"):
            continue
        for r in g["rows"]:
            if r["values"][code] != "跨学科选修课程" or r["values"][name]:
                continue
            t = record["pages"][r["page"]-1]["tables"][r["table"]-1]
            idx = r["origins"][str(code)]
            cell = t["cells"][idx]
            require(t["edges"][cell[3]] == name+1, "课程号和名称未合并")
            shared(g, r, code, [r], "", "跨列文字移到课程名")
            r["values"][name] = "跨学科选修课程"
            r["reviewed_fields"][str(name)] = dict(
                column="课程名", original="", sources=[[r["page"], r["table"], idx]], reason="跨列课程名")


def check_grid(t):
    height, width = len(t["ys"])-1, len(t["xs"])-1
    require(len(t["edges"]) == width+1 and sorted(set(t["edges"])) == t["edges"], "列映射异常")
    slots = set()
    for top, left, bottom, right, value in t["cells"]:
        require(0 <= top < bottom <= height and 0 <= left < right <= width, "单元格越界")
        require(not NOISE.search(value), "单元格有异常字形")
        for y in range(top, bottom):
            for x in range(left, right):
                require((y, x) not in slots, "表格重叠")
                slots.add((y, x))
    require(len(slots) == height*width and not t["gaps"] and not t["overlaps"], "表格存在缺口")


def check_record(record):
    validate(record)
    pages = record["pages"]
    for p in pages:
        for t in p["tables"]:
            check_grid(t)
        for n, l in enumerate(p["lines"], 1):
            require(n == l["line"] and not NOISE.search(l["text"]), "原行位置或字形异常")
    for b in record["paragraphs"]:
        for page, line in b["refs"]:
            require(pages[page-1]["lines"][line-1]["block"] == b["id"], "正文引用不一致")
    for g in record["tables"]:
        for r in g["rows"]:
            t = pages[r["page"]-1]["tables"][r["table"]-1]
            for j, k in r["origins"].items():
                a, c, end, _, _ = t["cells"][k]
                require(a < r["row"] <= end and t["edges"][c] == int(j), "表格原格引用异常")
            for field in r.get("reviewed_fields", {}).values():
                for page, index, cell in field["sources"]:
                    src = pages[page-1]["tables"][index-1]
                    require(src["logical_id"] == g["id"] and 0 <= cell < len(src["cells"]), "跨表取值")


def revise(record, files, edits):
    doc, pages = record["document"], record["pages"]
    i = doc["id"]
    raw = read_raw(doc)
    if i in SLANTED:
        reparse(i, pages, raw)
    elif i in INTRO:
        team(i, pages)
    elif i in GLYPHS:
        first = pages[0]
        title_noise = first["lines"][0]["text"]
        require(NOISE.search(title_noise) and not NOISE.sub("", title_noise).strip(), "异常字形行含有效文字")
        for l in first["lines"]:
            l["text"] = NOISE.sub("", l["text"]).strip()
        select_lines(first, lambda l: bool(l["text"]))
    elif i == 191:
        numbered(pages)
    elif i == 859:
        close_remark(pages[56])
    elif i in (2314, 2319):
        # 两个年级均已确认舍弃架构图及题名，保留 2319 同页选修表和表注。
        for pn in ((9, 10) if i == 2314 else (7, 14)):
            p = pages[pn-1]
            require(sum(l["text"] == FIGURE for l in p["lines"]) == 1, "图题不符")
            select_lines(p, lambda l: l["text"] != FIGURE)
        pages[9 if i == 2314 else 13]["images"] = []
    elif i == 2503:
        for p in pages:
            p["images"] = []
    if i in INTRO or i in GLYPHS or i in SLANTED or i in (191, 859, 2314, 2319, 2503):
        record = analyze(doc, pages)
    if i in INTRO:
        for p in pages[1:]:
            p["category"] = "已排除"
        for b in record["paragraphs"]:
            if "｜" in b["text"]:
                b["text"] = pages[0]["lines"][b["refs"][0][1]-1]["text"]
                require(len(b["refs"]) == 1, "成员行与正文粘连")
    elif i == 191:
        join_sentence(record, 4, "美国研究生入学考试")
    elif i == 2485:
        join_sentence(record, 2, "定稿1次（5月30日")
    elif i == 2503:
        # 端别标题没有句号，不应与下一行的“第一步”连成一句。
        for p in pages:
            for l in p["lines"]:
                if l["text"] in ("1、Web 端认证学校云", "2、移动端认证学校云",
                                 "1、Web 端选课学习", "2、移动端选课学习", "3、加入慕课堂"):
                    l["role"] = "小标题"
        record["paragraphs"], record["text_links"] = paragraphs(pages)
    elif i == 2276:
        add_annexes(record, files, edits)
    elif i == 2337:
        scoring(record["tables"][0])
    extend_categories(record)
    merged_course_name(record)
    if i == 2481:
        g = record["tables"][1]
        r, = [r for r in g["rows"] if r["values"] == ["", "研究与发展管理"]]
        require(r["page"] == 10 and r["row"] == 38, "期刊等级锚点变化")
        # 物理格仍为空，逻辑行采用用户确认的等级，字面格式与同组期刊一致。
        following = g["rows"][g["rows"].index(r)+1]
        require(following["page"] == 11 and compact(following["values"][0]) == "B级", "B 级相邻行变化")
        shared(g, r, 0, [r, following], following["values"][0], "人工确认《研究与发展管理》为B级")
    check_record(record)
    for p in pages:
        for t in p["tables"]:
            if t["issues"]:
                t["resolved"] = t["issues"]
                t["issues"] = []
        require(not p["issues"], f"新出现的页级线索 {i}/{p['page']}")
    for e in record["table_links"]:
        for field in e["cells"]:
            field["reason"] = field["reason"].replace("，待核", "，已复核")
    for e in record["text_links"]:
        if not e["linked"]:
            e["decision"] = "复核后保留段落边界"
    if i == 2314:
        pages[9].update(category="已排除")
    return record
