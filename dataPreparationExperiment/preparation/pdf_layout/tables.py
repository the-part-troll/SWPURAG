"""表题和表头先在页内识别，再以列位置、序号、范围判断是否跨页。"""

import re


def compact(text):
    return re.sub(r"\s+", "", text)


def clean(text):
    # 排版断行中的汉字、课程号和小数可以连读。外文保留单词间隔。
    text = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", text)
    text = re.sub(r"(?<=[0-9.])\n(?=\d)", "", text)
    return re.sub(r"\s+", " ", text).strip()


def at(t, row):
    return sorted((c for c in t["cells"] if c[0] == row), key=lambda c: c[1])


def width(t):
    return len(t["xs"])-1


def height(t):
    return len(t["ys"])-1


def joined(row):
    return "|".join(compact(c[4]) for c in row if c[4])


HEAD = re.compile(
    r"序号|课程(?:名称|代码|号|模块|类别|名)|学时|学分|开课学期|观测点|支撑课程|毕业要求|支撑关系|"
    r"学院、专业|专业名称|专业代码|学科代码|分值|工作内容|工作阶段|检测次序|考试科目|拟招生|"
    r"事项|学习方式|备注|能力要求|素质要求|考核方式|学期|完成时间|研究方向|成绩要求|获奖比赛|"
    r"理论/实践|学分分配|课程性质|地点|拟接收|加试科目|检测时间|比赛名次|招生类型|参考书目|"
    r"调剂|第一志愿|期刊等级|期刊名称|类别|学位类别|性别|姓名|等级|预计时间|日期|学院"
)


def header(t):
    """占整行的内嵌表题与字段分开，显式纵向合并决定多层表头深度。"""
    first = at(t, 0)
    skip = int(len(first) == 1 and first[0][3] == width(t) and height(t) > 2)
    row = at(t, skip)
    s = joined(row)
    head = len(set(HEAD.findall(s))) >= 2 or bool(re.match(
        r"^(序号|支撑关系|课程名称|学期|观测点课程|课程类别|专业代码|学科代码|毕业要求|毕业生能力要求|"
        r"专业[|]|报考专业[|]|笔试专业课[|]|工作阶段[|]|类别[|]内容)", s))
    # 课程编号、分值、勾选行不能因为正文出现“课程”等字眼就变成字段。
    if re.search(r"(?<!\d)\d{10}(?!\d)|[√✓]|^\d+[|]|^\d+\.\d+", s) or len(s) > 340:
        head = False
    if not head:
        return 0, [], ""
    end = min(max([c[2] for c in row]+[skip+1]), skip+3, max(1,height(t)-1))
    if end <= skip:
        return 0, [], ""
    labels = [[] for _ in range(width(t))]
    for r, c, _, right, text in t["cells"]:
        if skip <= r < end and text:
            for j in range(c, right):
                if compact(text) not in labels[j]:
                    labels[j].append(compact(text))
    return end, [" / ".join(label) or f"列{k+1}" for k, label in enumerate(labels)], (
        clean(first[0][4]) if skip else "")


def kind(labels):
    fields = "|".join(labels)
    for pattern, name in [
        ("学院、专业、研究方向", "招生目录"), ("学期.*(1-1|一).*总计", "学期学分"),
        ("学分修读要求|学分分配.*比例", "课程结构"), ("课程号|课程代码", "课程设置"),
        ("支撑关系|观测点课程|毕业要求课程|知识要求", "支撑矩阵"),
        ("毕业要求.*观测点", "毕业要求"), ("工作内容|工作阶段|事项", "办事安排"),
        ("分项级别|分值", "成果认定"),
    ]:
        if re.search(pattern, fields):
            return name
    return "其他表格" if labels else "表头待核"


def align(ref, t):
    """匹配逻辑列边界。某续页可能整列合并，允许跳过边界，不允许把右侧数据左移。"""
    xs, ys = ref["xs"], t["xs"]
    def normalized(a):
        return [(x-a[0])/(a[-1]-a[0]) for x in a]
    if len(xs) == len(ys) and all(abs(a-b) < .018 for a,b in zip(normalized(xs), normalized(ys))):
        return list(range(len(xs)))
    indices = [min(range(len(xs)), key=lambda j: abs(xs[j]-x)) for x in ys]
    if (indices == sorted(set(indices)) and len(xs)-len(ys) <= 2
            and all(abs(xs[j]-x) < 3 for j,x in zip(indices, ys))):
        return indices
    return []


def materialize(t, columns):
    """逻辑行中展开有依据的纵向合并。横向共享值只保留在起始列，原始跨度仍在 cells。"""
    rows = []
    for r in range(t["header_rows"], height(t)):
        rows.append(dict(page=t["page"], table=t["index"], row=r+1, values=[""]*len(columns), origins={}))
    for idx, (r,c,end,right,s) in enumerate(t["cells"]):
        if r < t["header_rows"]:
            continue
        col = t["edges"][c]
        for y in range(r,end):
            row = rows[y-t["header_rows"]]
            row["values"][col] = clean(s)
            row["origins"][str(col)] = idx
    return rows


def index_of(cols, label):
    return next((i for i, c in enumerate(cols) if c == label or c.endswith(" / "+label)), None)


def serial(row, col):
    value = row["values"][col] if col is not None else ""
    return int(value) if re.fullmatch(r"\d{1,4}", value) else None


def candidate(group, old, t):
    """只在相邻物理页的末表和首表之间尝试。没有同一张表的证据时不能借用表头。"""
    cols = group["columns"]
    if not group["known"] or not t["edges"]:
        return ""
    if old["scope"] != t["scope"] or old["below"] or t["above"]:
        return ""
    if t["caption"] and "续" not in t["caption"]:
        return ""
    if re.match(r"^(?:总计|合计)", joined(at(old,height(old)-1))):
        return ""
    if t["own_columns"]:
        norm = lambda names: [re.sub(r"[（(]续表[)）]|续表|\s+", "", n) for n in names]
        if norm(t["own_columns"]) == norm(cols):
            return "重复表头，列位置一致"
        return ""
    rr = materialize(t, cols)
    if not rr:
        return ""
    if not group["rows"]:
        return "上一页仅有表头，列位置一致" if height(old) == 1 else ""
    n = index_of(cols, "序号")
    last = serial(group["rows"][-1], n)
    first = next((serial(r,n) for r in rr if serial(r,n) is not None), None)
    if last is not None and first == last+1:
        return "序号连续，沿用前页表头"
    if last is not None and first is not None and first != last:
        return ""
    a = joined(at(t, 0))
    if group["kind"] == "课程结构" and any("%" in joined(at(t,k)) for k in range(min(4,height(t)))):
        return "学分与比例列延续"
    if group["kind"] == "课程设置" and "课程代码" in cols:
        code = cols.index("课程代码")
        if re.fullmatch(r"[0-9A-Za-z]{7,14}", rr[0]["values"][code]):
            return "课程代码及学时列延续"
    if ("专业" in cols[0] or "学科代码" in cols[0]) and re.match(r"^\d{6}[\u4e00-\u9fff]", a):
        return "专业代码和列位置延续"
    if group["kind"] == "支撑矩阵" and re.search("[√✓]|[|][HML]([|]|$)", a):
        return "同列勾选矩阵延续"
    if (group["kind"] == "成果认定" and
            any(re.search("分[/／]|级[：:]|分[|]|分$",joined(at(t,k))) for k in range(min(3,height(t))))):
        return "计分栏位置和等级延续"
    if cols[0] == "期刊等级" and re.search(r"[A-E]级",a):
        return "期刊等级及刊名列延续"
    if "课程名称" in cols and "学时" in cols and "学分" in cols:
        if all(re.fullmatch(r"\d+(\.\d+)?",rr[0]["values"][cols.index(x)]) for x in ["学时","学分"]):
            return "课程名称、学时与学分列延续"
    return ""


def stitch(group, old, t, rows):
    """表延续、单元格延续、整行延续分别判断。任何补值都记录证据及来源行。"""
    prior = group["rows"][-1]
    first = rows[0]
    cols = group["columns"]
    n = index_of(cols, "序号")
    notes = []
    def patch(j, value, where, reason):
        left, right = prior["origins"].get(str(j)), first["origins"].get(str(j))
        for row in where:
            key = left if row["page"] == old["page"] else right
            if key is not None and row["origins"].get(str(j)) == key:
                row["values"][j] = value
        notes.append(dict(column=cols[j], value=value, reason=reason,
                          sources=[[old["page"],old["index"],left], [t["page"],t["index"],right]]))

    a, b = prior["values"], first["values"]
    # 识别跨页拆开的计分单位。只对“分/”+“篇”、“分”+“/项”等可验证的组合接行。
    # 有新等级、新分值或非连续序号时保留独立行，原始两个位置仍供核查。
    if group["kind"] == "成果认定" and "分值" in cols:
        j = cols.index("分值")
        together = compact(a[j]+b[j])
        if (re.fullmatch(r"\d+(?:\.\d+)?分[/／][篇项部件次个]", together) and b[j]
                and not re.search(r"\d",b[j]) and not b[0] and not re.match("[A-Z]级", b[j-1])):
            for k,value in enumerate(b):
                if not value:
                    continue
                val = together if j == k else clean(a[k]+value)
                patch(k, val, [prior,first], "计分单位及同一行跨页，待核")
            prior["continued_at"] = [first["page"],first["table"],first["row"]]
            rows.pop(0)
            return notes
    # 例如课程名、课程内容在上页被截断。续页首行必须仅有对应字段，下一行另有新记录。
    populated = [j for j,x in enumerate(b) if x]
    if len(populated) == 1 and len(rows) > 1:
        j = populated[0]
        name_split = (cols[j] == "课程名" and n is not None and serial(prior,n) is not None
                      and serial(rows[1],n) == serial(prior,n)+1)
        detail_split = cols[j] == "内容" and a[j].endswith(("、","，",","))
        score_split = (group["kind"] == "成果认定" and "级别" in cols[j]
                       and re.match(r"^[\u4e00-\u9fff]",b[j]) and not a[j].endswith("。"))
        k = first["origins"][str(j)]
        if (name_split or detail_split or score_split) and a[j] and t["cells"][k][2]-t["cells"][k][0] == 1:
            patch(j, a[j]+b[j], [prior,first], "同列断行，续页无新编号")
            prior["continued_at"] = [first["page"],first["table"],first["row"]]
            rows.pop(0)
            return notes
    for j, name in enumerate(cols):
        x, y = compact(a[j]), compact(b[j])
        if not x or not y:
            continue
        if ("类别" in name and not re.search("类|模块|课$", x) and len(x+y) <= 12
                and re.fullmatch(r"[\u4e00-\u9fff]+类", y) and n is not None
                and serial(first,n) and serial(prior,n) == serial(first,n)-1):
            patch(j, x+y, group["rows"]+rows, "相邻序号，跨页类别断词")
        if (name == "毕业要求" and re.match(r"^\d+[.、]", x) and not re.search(r"[。！？]$", x)
                and re.match(r"^[\u4e00-\u9fff]", y) and len(cols) > 1
                and re.match(r"^\d+\.", a[1]) and a[1].split(".")[0] == b[1].split(".")[0]):
            patch(j, clean(a[j]+b[j]), group["rows"]+rows, "同组观测点，毕业要求跨页")
    # 有序号列时，仅确认前页编号与本页首个明确编号连续的共享区域。
    if group["kind"] == "办事安排" and n is not None and serial(prior,n) is not None:
        first_num = next((j for j,r in enumerate(rows) if serial(r,n) is not None), None)
        if first_num and serial(rows[first_num],n) == serial(prior,n)+1:
            for j, value in enumerate(a):
                k = first["origins"].get(str(j))
                if (value and not b[j] and k is not None and first_num > 1
                        and t["cells"][k][2] == first_num + t["header_rows"]):
                    patch(j, value, rows[:first_num], "空白跨行格终止于下一序号前，待核")
            # 只有同列文字被截断时，才合并首行尾句；新编号或分项绝不拼到上一行。
            tail = len(cols)-1
            if (a[tail] and re.search(r"[\u4e00-\u9fff]$", a[tail]) and
                    re.match(r"^[\u4e00-\u9fff]", b[tail]) and
                    len([c for c in at(t,0) if c[-1]]) == 1):
                patch(tail, a[tail]+b[tail], [prior,first], "末列断句，同一条材料跨页")
                prior["continued_at"] = [first["page"],first["table"],first["row"]]
                rows.pop(0)
    if n is not None and any("类别断词" in e["reason"] for e in notes):
        for j in range(n):
            k = first["origins"].get(str(j))
            if a[j] and not b[j] and k is not None and t["cells"][k][2] > t["header_rows"]+1:
                patch(j, a[j], rows, "跨页类别及模块共用边界，待核")
    return notes


def semesters(group):
    """为列式学期表补一份按列的视图，数值一律来自原行，不自行求和或换算。"""
    result = []
    for col, name in enumerate(group["columns"]):
        if not re.fullmatch(r"[1-5][-－][12]|[一二三四五六七八九十]|总计", name):
            continue
        fields = {}
        for row in group["rows"]:
            key = compact("".join(row["values"][:2]))
            if key and row["values"][col]:
                fields[key] = row["values"][col]
        result.append(dict(term=name, fields=fields))
    return result


def assemble(pages):
    groups, edges = [], []
    prev = None
    for p in pages:
        for t in p["tables"]:
            deep, heads, title = header(t)
            t.update(header_rows=deep, own_columns=heads, caption=t["caption"] or title)
            near = prev and t["page"] == prev["page"]+1 and t["index"] == 1
            starts = t["box"][1] <= p["height"]*.32
            duplicate = ""
            if near:
                g = groups[-1]
                t["edges"] = align(g, t)
                if starts and not t["overlaps"] and not prev["overlaps"]:
                    duplicate = candidate(g, prev, t)
            if duplicate:
                rows = materialize(t, g["columns"])
                notes = stitch(g, prev, t, rows) if g["rows"] and rows else []
                if not heads:
                    t["inherited_from"] = g["fragments"][0]
                if len(t["xs"]) != len(g["xs"]):
                    t["issues"].append("跨页列边界变化")
                if any("待核" in item["reason"] for item in notes):
                    t["issues"].append("跨页共享单元格")
                edges.append(dict(start=prev["page"], end=t["page"], table=g["id"],
                                  decision=duplicate, cells=notes, linked=True))
            else:
                if not heads:
                    t["issues"].append("缺少可靠表头")
                if near and not heads and starts and not t["caption"]:
                    edges.append(dict(start=prev["page"], end=t["page"], table=len(groups)+1,
                                      decision="表头或续表依据不足，保留独立片段", cells=[], linked=False))
                g = dict(id=len(groups)+1, title=t["caption"], scope=t["scope"], section=t["section"],
                         kind=kind(heads), known=bool(heads), xs=t["xs"],
                         columns=heads or [f"列{k+1}" for k in range(width(t))],
                         fragments=[], rows=[], notes=[])
                groups.append(g)
                t["edges"] = list(range(width(t)+1))
                rows = materialize(t, g["columns"])
            t["logical_id"] = g["id"]
            g["rows"].extend(rows)
            g["fragments"].append([t["page"],t["index"]])
            g["notes"].extend(t["notes"])
            prev = t
    for group in groups:
        if group["kind"] == "学期学分":
            group["terms"] = semesters(group)
        if group["kind"] == "招生目录":
            # 人数留在来源行，不能把专业合计分发到研究方向。
            school = major = ""
            for row in group["rows"]:
                name = compact(row["values"][0])
                if re.fullmatch(r"\d{3}\D.*学院", name):
                    school, major = name, ""
                elif re.match(r"^\d{4}[A-Z0-9]\d[\u4e00-\u9fff]", name):
                    major = name
                elif re.match(r"^\d{2}[（(]非?全日制", name):
                    row["school"], row["major"] = school, major
    return groups, edges
