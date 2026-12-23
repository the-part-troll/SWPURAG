"""生成可回查的本轮台账与报告。明细不复制教师电话和邮箱。"""

import csv
from collections import Counter, defaultdict

from .source import dump
from .chunking import SOFT, PARENT

NAMES = dict(
    basic="基本信息与未分栏资料",
    bio="简介",
    education="教育经历",
    career="工作经历",
    experience="综合履历",
    research="研究领域",
    team="团队",
    teaching="教学",
    admission="招生与培养",
    output="综合成果",
    project="项目",
    paper="论文",
    book="著作",
    patent="专利及软件",
    award="荣誉奖励",
    service="社会与学术任职",
    other="其他",
    subsection="其他成果子栏目",
)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header.split())
        for row in rows:
            writer.writerow(
                [
                    "'" + x if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")) else x
                    for x in row
                ]
            )


def export(out, docs, stats, samples, metrics, cases, long_case):
    by_id = {d["id"]: d for d in docs}
    units = defaultdict(Counter)
    records = []
    for i, c in stats["per_doc"].items():
        d = by_id[i]
        units[d["unit"]].update(c)
        units[d["unit"]].update(docs=1, baseline=d["baseline_chunks"])
        records.append(
            (
                i,
                d["unit"],
                d["title"],
                int(i in samples),
                d["baseline_chunks"],
                c["lines"],
                c["grid"],
                c["headings"],
                c["omitted"],
                c["parents"],
                c["ready"],
                c["review"],
            )
        )
    with (out / "sources.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for d in docs:
            f.write(dump(d) + "\n")
    write_csv(
        out / "statistics.csv",
        "文档ID 发布单位 网页标题 首批样本标记 旧块数 规范化行数 结构化表格数据行 栏目行 其他未索引行 父块数 可检索子块数 待复核子块数",
        records,
    )
    write_csv(out / "review.csv", "文档ID 父块ID 子块ID 起始行 结束行 复核原因", stats["review"])
    write_csv(out / "structure.csv", "文档ID 规范化行号 未单独索引原因", stats["structure"])
    write_csv(out / "long_inputs.csv", "文档ID 父块ID 子块ID 含前缀字符数 Qwen词元数", stats["long"])

    def raw(did):
        return "../../../data/" + by_id[did]["raw_path"]

    m = metrics
    a, b, t = m["baseline"], m["ready"], m["aggregate"]
    pt, ct = m["parent_tokens"], m["child_tokens"]
    text = f"""# 教师主页清洗与父子分块复核

本次登记 **{len(docs):,} 份**当前原件。{len(units)} 个发布单位的 **{m['processed']:,} 份教师主页**已处理。共生成 {t['parents']:,} 个父块、{t['ready']+t['review']:,} 个子块。其中 **{t['ready']:,} 个**可供建立索引，另有 **{t['review']} 个**隔离待查。

其他 364 份 HTML 和 120 份 PDF 仅登记文档与出处。原件摘要、当前文档范围、外键、文内顺序、子块回查、检索视图和复核隔离均已检查。本轮未生成向量，也未评测召回率。

[实验库](corpus.sqlite3) · [原件清单](sources.jsonl) · [逐页统计](statistics.csv) · [待复核](review.csv) · [未单独索引的行](structure.csv) · [长输入](long_inputs.csv) · [运行清单](manifest.json)

## 1. 原始正文与新子块

只比较相同的教师主页。旧列统计旧库所有当前教师块，新列仅统计可检索子块的正文，均未拼接标题。

| 指标 | 原教师库 | 本次可检索子块 |
| --- | ---: | ---: |
| 数量 | {a['total']:,} | {b['total']:,} |
| 逐字不同的正文 | {a['distinct_text']:,} | {b['distinct_text']:,} |
| 长度不足 20 字符 | {a['short']:,}（{a['short']/a['total']:.2%}） | {b['short']:,}（{b['short']/b['total']:.2%}） |
| 最长正文字符数 | {a['longest']:,} | {b['longest']:,} |
| 正文仅有七种常见栏目名之一 | {a['heading']:,} | {b['heading']:,} |

七种栏目名包括个人简介、代表性成果、研究领域、主要研究项目、研究团队、个人经历、教育背景及工作经历。短块仍可能包含有效的研究方向和课程名称。单列成果增加了块数，不能据此判断检索效果。

规范化后共 {t['lines']:,} 行，其中 {t['headings']:,} 行作为标题识别，{t['omitted']:,} 行因控件、空字段或人工复核等原因未独立索引。在 {m['body_tables']} 个页面中按列名或同一行的单元格还原了 {t['grid']} 条表格记录。程序先逐行核对正文与原件，再应用人工复核决定。该检查无法识别原始网页中以图片展示的文字。

## 2. 真实样例及定位

表中左侧的旧 ID 用于和首轮诊断对照。新 ID 来自本次数据库。原件链接指向本地归档。

| 原件 | 旧块 | 新父块 | 新子块 | 进入检索文本的栏目与正文片段 |
| --- | --- | ---: | ---: | --- |"""
    lines = [text]
    for item in cases:
        lines.append(
            f"| [{item['name']}]({raw(item['doc'])}) | {item['old'] or '—'} | {item['parent_id']} | "
            f"{item['chunk_id']} | {item['section']} · {item['key']} |"
        )
    lines += [
        "",
        "以研究领域为例，以下是可直接读取的 search_text。",
        "",
        "~~~text",
        cases[0]["search_text"],
        "~~~",
        "",
        f"原块 2245（[张翀的主页]({raw(101)})）共 18,898 字符。已逐条比对原来的 128 行，"
        "5 个标题形成栏目，123 条记录依次完整保留。长列表可以有多个父块，同一成果不做固定窗口重叠。",
        "",
        "| 栏目 | 父块 | 子块 | 新子块 ID 范围 |",
        "| --- | ---: | ---: | --- |",
    ]
    for label, r in long_case.items():
        lines.append(f"| {label} | {r['parents']} | {r['n']} | {r['lo']}～{r['hi']} |")

    lines += [
        "",
        "## 3. 输入长度及复核边界",
        "",
        f"含单位、网页标题及可确认栏目的检索文本共有 {b['distinct_search']:,} 种。"
        "不同出处各自保留。按本机 Qwen3-Embedding-0.6B 分词器离线计数，禁用截断和补齐。",
        "",
        "| 对象 | 中位 Token | P95 | 最大值 | 超过软上限 |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| 可检索子块含前缀 | {ct['p50']} | {ct['p95']} | {ct['maximum']} | {ct['over']}（上限 {SOFT}） |",
        f"| 全部父块含前缀 | {pt['p50']} | {pt['p95']} | {pt['maximum']} | {pt['over']}（上限 {PARENT}） |",
        "",
        f"有 {m['beyond_480_chars']:,} 条检索文本超过 480 字符。该数字对应旧 BGE 中文模型客户端预切阈值，"
        "不代表服务端超长。long_inputs.csv 同时收录超过上述子块 Token 软上限的记录。",
        "",
    ]
    if m["reviewed_chunks"]:
        lines += ["本轮已应用[人工复核决定](../../preparation/faculty_review.csv)。原始网页保留不变。", ""]
        for action, ids in m["reviewed_chunks"].items():
            if action == "删除":
                lines.append(f"- 删除 {len(ids)} 个子块及其独立父块，保留其他块的原 ID。")
            else:
                detail = "将 20014 改为 2014" if action == "修正年份" else "移除两个替换字符，未推测缺失内容"
                lines.append(f"- 子块 {'、'.join(map(str, ids))} {detail}。已同步更新父块并开放检索。")
        lines.append("")
    if t["review"]:
        lines += ["以下子块隔离在独立父块中，等待复核。", ""]
    else:
        lines.append("目前没有待复核子块。")
    for reason, n in m["review_reasons"].items():
        found = next(row for row in stats["review"] if row[-1] == reason)
        lines.append(f"- {reason}有 {n} 条。可回查[文档 {found[0]}]({raw(found[0])})的子块 {found[2]}。")
    lines += [
        "",
        "栏目名和姓名按发布页及清单记录，不能据此确认在职、招生资格或当前研究状态。"
        "栏目识别仍可能误分少数非标准模板、混排成果及断行，自动复核通过不意味着全部事实经过人工认证。",
        "",
        "## 4. 按发布单位核对",
        "",
        "| 单位 | 页面 | 旧块 | 父块 | 可检索 | 待复核 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, n in sorted(units.items()):
        lines.append(
            f"| {name} | {n['docs']} | {n['baseline']:,} | {n['parents']:,} | {n['ready']:,} | {n['review']} |"
        )
    lines += [
        "",
        "## 5. 按栏目核对",
        "",
        "| 分类 | 代码 | 可检索 | 待复核 |",
        "| --- | --- | ---: | ---: |",
    ]
    for kind in sorted({k for k, s in stats["kinds"]}):
        lines.append(
            f"| {NAMES[kind]} | {kind} | {stats['kinds'][kind,'ready']:,} | {stats['kinds'][kind,'review']} |"
        )
    lines += [
        "",
        "## 6. 如何复查",
        "",
        f"首批抽样 {len(samples)} 个网页，按学院和正文模板选取，并加入长成果列表、中英文、嵌套经历表及专利表等样例。"
        "在项目根目录执行以下命令即可按新子块 ID 查看完整父块及原件定位。",
        "",
        "~~~powershell",
        f"python dataPreparationExperiment/run_preparation.py --dataset {out.name} --inspect {cases[0]['chunk_id']} {cases[1]['chunk_id']}",
        "~~~",
        "",
        "[程序、表结构和统计字段说明](../../PREPARATION.md)",
        "",
    ]
    (out / "quality_report.md").write_text("\n".join(lines), encoding="utf-8")
