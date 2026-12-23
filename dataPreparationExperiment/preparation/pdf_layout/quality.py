"""结构检查与审核台账。以下指定的文档 ID 只用于验证，不能作为解析规则。"""

from collections import Counter, defaultdict
import csv
import re

from ..source import HERE, require
from .tables import compact


def group_at(records, did, page, index=1):
    record = records[did]
    t = record["pages"][page-1]["tables"][index-1]
    return record["tables"][t["logical_id"]-1]


def semester(records, page):
    g = group_at(records,859,page,2)
    return next(t["fields"] for t in g["terms"] if t["term"]=="4-1")


def regression(records):
    """使用独立的上一轮诊断记录，不把复核词或旧块写回正文。"""
    cases = []
    def check(ok, did, page, label):
        require(ok, f"原件对照失败 {did} 第{page}页 {label}")
        cases.append((did,page,label))

    pages = records[859]["pages"]
    check(not pages[5]["tables"] and "材料分析方法" in "".join(l["text"] for l in pages[5]["lines"]),
          859,6,"课程介绍回归正文")
    for page,k in [(15,19),(16,16)]:
        t = group_at(records,859,page)
        check(len(pages[page-1]["tables"])==1 and t["columns"]==["毕业要求","观测点","支撑课程"]
              and sum(r["page"]==page for r in t["rows"])==k,859,page,f"一张三列表，{k} 条观测点")
    g = group_at(records,859,42)
    check(g["columns"][3:7] == ["学分修读要求 / 学分","学分修读要求 / 比例",
                                  "理论/实践 / 理论","理论/实践 / 实践"]
          and any(r["values"][1]=="专业模块" and r["values"][3:7]==["20.5","12.09%","17","3.5"]
                  for r in g["rows"]),859,42,"旧块 27065 的两级表头与四个值一一对应")
    for page,name,total,elective in [(42,"创新班","19.3","14.5"),(54,"卓越班","18.3","13.5")]:
        g, values = group_at(records,859,page,2), semester(records,page)
        check(name in g["scope"] and name in g["title"] and "附表二" in g["title"] and
              values=={"总学分":total,"必修学分":"4.8","必修门数":"2","选修（建议）学分":elective},
              859,page,f"{name} 4-1 总学分 {total}，建议选修 {elective}")
    g = group_at(records,859,43)
    check(g is group_at(records,859,44) and g is not group_at(records,859,45) and
          any("不能用其他课程代替" in note["text"] for note in g["notes"]),859,44,"复用表头、保留表注、阻断下一表")
    g = group_at(records,2314,13,2)
    rows = [r["values"] for r in g["rows"]]
    check(g is group_at(records,2314,14) and g is group_at(records,2314,15)
          and [r[2] for r in rows[:40]] == list(map(str, range(1,41))) and
          [r[1] for r in rows[13:15]] == ["国防教育类"]*2 and
          rows[14][4]=="军事技能" and rows[15][3]=="3025001010" and rows[16][3]=="3019004035"
          and compact(rows[16][4])=="Python程序设计" and rows[16][5:9]==["3.5","56","36","20"]
          and rows[16][-1]=="1-2" and all("2224001020" not in row for row in rows[15:])
          and rows[10][3:5]==["2224001020","大学生心理健康教育"] and rows[14][3]=="2224001020",
          2314,14,"跨页类别连续，军事技能、人工智能基础与 Python 各自独立")
    check(any("署名单位为西南石油大学，硕士研究生为第二作者" in b["text"] and
              {x[0] for x in b["refs"]}=={3,4} for b in records[2472]["paragraphs"]),
          2472,3,"成果认定条款恢复跨页校名")
    check(any("建筑环境与能源系统测试技术☆" in r["values"] and r.get("continued_at",[0])[0]==14
              for r in group_at(records,2324,13)["rows"]),2324,14,"跨页课程名恢复为同一行")
    check(any("录用证明、论文首页" in r["values"][-1] and "continued_at" in r
              for r in group_at(records,2271,2)["rows"]),2271,3,"提交材料的跨页断句")
    check(group_at(records,2250,8) is group_at(records,2250,9)
          and group_at(records,2250,9)["columns"][0]=="工作阶段",2250,9,"上一页只有表头")
    check(any("50分/篇" in r["values"] and r.get("continued_at",[0])[0]==6
              for r in group_at(records,2337,5)["rows"]),2337,6,"跨页计分单位恢复，保留待核标记")
    for i,n in [(7,59),(8,220)]:
        directions = [r for t in records[i]["tables"] for r in t["rows"] if "major" in r]
        check(len(directions)==n and all(r["school"] and r["major"] for r in directions),i,1,
              f"{n} 条招生方向有学院和专业层级")
    for i,start,end,kind in [(2276,14,18,"图片页"),(2335,7,7,"图片页"),(2314,18,18,"仅页码"),
                             (2337,16,16,"仅页码"),(2477,10,10,"仅页码")]:
        check(all(p["category"]==kind for p in records[i]["pages"][start-1:end]),i,start,
              f"旧库缺页 {start}–{end} 确认为{kind}")
    return cases


def old_flags(records):
    """检查原诊断的首行编号线索。用旧页码找到新表，再按课程号逐行查重。"""
    file = HERE / "outputs" / "20261221-202200" / "pdf_tables.csv"
    paths = {r["document"]["raw_path"]:i for i,r in records.items()}
    found = []
    with file.open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            if not int(row["首行编号待查数"]):
                continue
            i, p = paths[row["原件路径"]], int(row["文件页"])
            page = records[i]["pages"][p-1]
            t = page["tables"][int(row["页内表号"])-1]
            group = group_at(records,i,p,t["index"])
            cols = group["columns"]
            col = next(j for j,field in enumerate(cols) if field.startswith("课程号"))
            values = [r["values"] for r in group["rows"] if r["page"]==p and r["table"]==t["index"]]
            code = values[0][col]
            require(len(code)==10 and code.isdigit() and "inherited_from" in t,
                    f"旧诊断页首课程核对失败 {i}/{p}")
            found.append((i,p,int(row["首行编号待查数"]),code,sum(code in "".join(r) for r in values[1:])))
    require(len(found)==12 and sum(r[2] for r in found)==188, "诊断基线变化")
    return found


def audit(records):
    data = dict(pages=[], tables=[], links=[], images=[], review=[], documents=[], codes=[])
    stats = Counter()
    screens = set()
    for i,record in records.items():
        doc = record["document"]
        pages = record["pages"]
        groups = record["tables"]
        pending = set()
        def flag(p, category, reason, location="", priority="复查"):
            data["review"].append((priority,i,p,category,location,reason,f"viewer/{i}.html#p{p}"))
            pending.add(p)
            screens.add((i,p))
        for g in groups:
            if g["kind"] != "课程设置":
                continue
            number = next((k for k,x in enumerate(g["columns"]) if x.startswith(("课程号","课程代码"))),None)
            name = next((k for k,x in enumerate(g["columns"]) if x.startswith("课程名")),None)
            if number is None or name is None:
                continue
            by_code = defaultdict(list)
            for row in g["rows"]:
                values = row["values"]
                if re.fullmatch(r"\d{10}",values[number]) and values[name]:
                    by_code[values[number]].append(row)
            for code,rows in by_code.items():
                names = sorted({compact(r["values"][name]) for r in rows})
                if len(names)<2:
                    continue
                notice = f"同表课程号 {code} 对应{'、'.join(names)}"
                for r in rows:
                    data["codes"].append((i,g["id"],r["page"],r["table"],r["row"],code,r["values"][name]))
                for n in sorted({r["page"] for r in rows}):
                    flag(n,"同号异名",notice,f"逻辑表 {g['id']}","优先")
        for p in pages:
            n = p["page"]
            tags = list(p["issues"])
            for issue in p["issues"]:
                flag(n,"图片" if "图" in issue or "转写" in issue else "版面",issue,
                     priority="优先" if "转写" in issue or "字形" in issue else "复查")
            for t in p["tables"]:
                g = groups[t["logical_id"]-1]
                issues = t["issues"]
                tags += issues
                if issues:
                    flag(n,"表格","、".join(issues),f"页内表 {t['index']}",
                         "优先" if not g["known"] or t["gaps"] or t["overlaps"] else "复查")
                data["tables"].append((i,n,t["index"],g["id"],g["kind"],g["scope"],g["title"],
                    len(t["ys"])-1,len(t["xs"])-1,t["header_rows"],g["fragments"][0][0] if g["known"] else "",
                    "；".join(g["columns"]),sum(r["page"]==n and r["table"]==t["index"] for r in g["rows"]),
                    "、".join(issues)))
            for j,img in enumerate(p["images"],1):
                data["images"].append((i,n,j,*img["pixels"],f"{100*img['ratio']:.2f}",
                                      p["category"],"、".join(p["issues"])))
            data["pages"].append((i,n,p["category"],p["chars"],len(p["images"]),p["white"],p["before"],
                len(p["tables"]),p["scope"],p["section"],"、".join(dict.fromkeys(tags)),doc["raw_path"]))
            stats.update({"候选表框":p["before"],"图像页":int(bool(p["images"])),
                          "图片页":int(p["category"]=="图片页"),"仅页码":int(p["category"]=="仅页码"),
                          "含表格页":int(bool(p["tables"])),"补线页":int(bool(p["assisted"]))})
        for key,kind in [("table_links","表格"),("text_links","正文")]:
            for link in record[key]:
                a,b = link["start"],link["end"]
                if link["linked"]:
                    stats[kind+"接续"] += 1
                else:
                    flag(b,kind,link["decision"],f"第 {a}–{b} 页")
                    screens.add((i,a))
                if link.get("cells"):
                    screens.update([(i,a),(i,b)])
                    stats["跨页字段"] += len(link["cells"])
                details = "、".join(f"{e['column']}（{e['reason']}）" for e in link.get("cells",[]))
                data["links"].append((i,a,b,kind,link.get("table",""),"是" if link["linked"] else "否",
                                      link["decision"],details or link.get("excerpt","")))
        stats["逻辑表组"] += len(groups)
        stats["跨页表组"] += sum(len(g["fragments"])>1 for g in groups)
        stats["正文段"] += sum(b["role"]=="正文" for b in record["paragraphs"])
        stats["待核页"] += len(pending)
        data["documents"].append((i,doc["version_id"],doc["title"],len(pages),len(groups),len(pending),
                                  doc["raw_path"],doc["raw_sha256"]))
    stats.update({"文件":len(records),"页":len(data["pages"]),"表片段":len(data["tables"]),
                  "线索":len(data["review"])})
    data["review"].sort(key=lambda r: (r[0]!="优先",r[1],r[2]))
    return stats,data,screens
