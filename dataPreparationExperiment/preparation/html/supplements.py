"""第三阶段人工复核的证据。建库和 --inspect 共享相同的原件校验与材料读取逻辑。"""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from xml.etree import ElementTree
from zipfile import ZipFile

from ..source import HERE, digest, dump, require


CATALOG = Path(__file__).with_name("reviewed.json")
FOLDER = HERE / "supplements" / "html"


def catalog():
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    for entry in data["files"].values():
        path = FOLDER / entry["file"]
        require(path.resolve().parent == FOLDER.resolve() and digest(path) == entry["sha256"],
                f"补充材料与审核版本不符 {path.name}")
    return data


def original(doc, lines, rule):
    """原编号只作锚点，再核对原件摘要、规范化行号及全部待处理文字。"""
    first = rule["line"]
    last = first + rule.get("continuations", 0)
    blocks = lines[first - 1:last]
    texts = [b.text for b in blocks]
    key = dump([doc["raw_sha256"], first, texts]).encode("utf-8")
    require(doc["id"] == rule["doc"] and hashlib.sha256(key).hexdigest() == rule["signature"],
            f"复核对象有变动，请重新确认子块 {rule['id']}")
    return texts


def sheet(path, name, columns, height):
    """只读取已核验的两份单工作表附件，支持共享字符串和内联文字，不执行公式。"""
    def text(node):
        return "".join(t.text or "" for t in node.iterfind(".//{*}t")).strip()

    with ZipFile(path) as z:
        def xml(member):
            return ElementTree.fromstring(z.read(member))
        sheets = xml("xl/workbook.xml").findall(".//{*}sheet")
        require([s.get("name") for s in sheets] == [name], "工作表名与审核记录不符")
        shared = [text(n) for n in xml("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in z.namelist() else []
        root = xml("xl/worksheets/sheet1.xml")
        values = {}
        for cell in root.iterfind(".//{*}c"):
            require(cell.find("{*}f") is None, "附件中有未经核对的公式")
            val = cell.findtext("{*}v", "")
            if cell.get("t") == "s":
                val = shared[int(val)]
            elif cell.get("t") == "inlineStr":
                val = text(cell)
            if val.strip():
                values[cell.get("r")] = val.strip()
        # 仅填充 Excel 明确声明的纵向合并区，保留学科代码前导零和“暂停”状态。
        for merge in root.iterfind(".//{*}mergeCell"):
            span = re.fullmatch(r"([A-Z])(\d+):\1(\d+)", merge.get("ref"))
            require(span is not None, "需复核横向合并单元格")
            col, a, b = span.groups()
            for j in range(int(a) + 1, int(b) + 1):
                values[col + str(j)] = values[col + a]
    require(set(values) == {f"{c}{r}" for c in columns for r in range(1, height + 1)}, "清单单元格范围异常")
    return values


@dataclass
class Group:
    # 每组生成一个父块。子块依次记录该段材料的定位和正文。
    title: str
    parts: list[tuple[str, str]]


def awards(path):
    data = sheet(path, "Sheet1", "ABCDEFG", 7)
    headers = [data[c + "1"].replace("\n", "") for c in "ABCDEFG"]
    require(headers == ["序号", "评选项目", "资助名额", "资助标准", "申请条件", "评定程序", "评审材料时间规范"],
            "奖助学金附件列名有变动")
    groups = []
    for row in range(2, 8):
        require(data[f"A{row}"] == str(row - 1), "项目序号不符")
        parts = []
        for columns in ("CD", "E", "FG"):
            body = "\n".join(f"{data[c+'1']}：{data[c+str(row)]}" for c in columns)
            coords = f"Sheet1!B{row}、{columns[0]}{row}"
            if len(columns) > 1:
                coords += f":{columns[-1]}{row}"
            parts.append((coords, body))
        groups.append(Group(f"附件1 ｜ 评选项目：{data['B'+str(row)]}", parts))
    return groups


def degrees(path):
    data = sheet(path, "学位点构成", "ABCD", 13)
    require([data[c + "1"] for c in "ABCD"] == ["类别", "专业名称", "代码", "备注"], "学位点列名有变动")
    parts = []
    for row in range(2, 14):
        body = " ｜ ".join(f"{data[c+'1']}：{data[c+str(row)]}" for c in "ABCD")
        parts.append((f"学位点构成!A{row}:D{row}", body.replace("\n", "")))
    return [Group("学位点构成", parts)]


def procedures(path, rule):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    if rule["action"] == "assistants":
        n = rule["md_line"]
        name, steps = lines[n-1].split(":", 1)
        parts = [s.strip() for s in steps.strip().rstrip(".").split(",")]
        require(len(parts) == 4 and all(parts), "三助流程缺少步骤")
        body = name.replace(",", "、") + "：" + " → ".join(parts)
        return [Group("", [(f"第 {n} 行", body)])]
    # 文字版与 Mermaid 描述同一流程，只有文字版参与索引。
    starts = [j for j, t in enumerate(lines) if t.startswith("## ")]
    require(len(starts) == 2, "勤工助学招聘路径有变化")
    parts = []
    for index, start in enumerate(starts):
        end = starts[index+1] if index + 1 < len(starts) else len(lines)
        while not lines[end-1].strip():
            end -= 1
        steps = lines[start+1:end]
        require(len(steps) == (8, 4)[index] and all(
            t.startswith(f"{j}. ") for j, t in enumerate(steps, 1)), "勤工助学步骤有变动")
        parts.append((f"第 {start+1}–{end} 行", "\n".join([lines[start][3:], *steps])))
    return [Group(lines[0].removeprefix("# "), parts)]


def materialize(doc, lines, rule, files):
    texts = original(doc, lines, rule)
    action = rule["action"]
    if action == "phone":
        i = rule["line"] - 1
        blocks = lines[i:i+len(texts)]
        require(all(b.role == "contact" and b.table == blocks[0].table and b.row == blocks[0].row+j
                    for j, b in enumerate(blocks)), "电话续行跨表或错位")
        office, number = texts[0].split(" ｜ ", 1)
        numbers = [number, *texts[1:]]
        require(office == rule["office"] and all(re.fullmatch(r"\d{8}", n) for n in numbers)
                and len(numbers) == len(set(numbers)), "科室名或电话与复核内容不符")
        where = f"表 {blocks[0].table} 第 {blocks[0].row}–{blocks[-1].row} 行"
        return [Group("", [(where, office + " ｜ " + "、".join(numbers))])]
    if action == "year":
        require(texts[0].startswith("2024年10月31日"), "预约日期有变动")
        return [Group("", [("人工核定预约年份", texts[0].replace("2024年", "2025年", 1))])]
    path = FOLDER / files[action]["file"]
    if action == "awards":
        return awards(path)
    if action == "degrees":
        return degrees(path)
    require(action in {"assistants", "jobs"}, "未知补充材料")
    return procedures(path, rule)
