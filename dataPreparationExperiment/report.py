"""同一份 Markdown 生成两种阅读方式。HTML 自带示例和原件截图。"""
import base64
import json
import re
from html import escape

from markdown_it import MarkdownIt

from audit_io import HERE, DATA, check
from pdf_audit import _picture

EXAMPLES = [
    (27065,"表中数字缺列名"),(27333,"同一行出现在卓越班"),(27075,"只有学期表头"),
    (27076,"创新班总学分"),(27344,"卓越班总学分"),(68018,"续表混入上一门课程"),
    (65663,"最后一块只提到附表"),(69137,"PDF 字形占位"),
    (45147,"独立教师栏目"),(2245,"一块包含多个栏目"),(58312,"英文在词内断开"),
    (722,"借阅对象在前一块"),(854,"结论在更早的条款"),(3453,"下一条链接"),
    (2950,"专业命中，学分缺席"),(2988,"学分命中，专业缺席"),(50898,"日期失去事项"),
]


def cases(rows):
    by_id = {r["chunk_id"]:r for r in rows}
    by_position = {(r["version_id"],r["ordinal"]):r for r in rows}
    result = []
    for cid, title in EXAMPLES:
        r = by_id[cid]
        group = []
        for delta in (-1,0,1):
            item = by_position.get((r["version_id"],r["ordinal"]+delta))
            if item is None:
                group.append(None)
                continue
            loc = json.loads(item["locator"])
            meta = [f"序号 {item['ordinal']}", f"{len(item['text']):,} 字符"]
            meta += [f"{label} {loc[k]}" for k,label in
                     (("page","文件页"),("table","表"),("row","行"),("paragraph","段"))
                     if k in loc]
            group.append(dict(id=item["chunk_id"], meta=" · ".join(meta), text=item["text"]))
        page = json.loads(r["locator"]).get("page")
        result.append(dict(title=f"{cid}　{title}",doc=f"{r['title']}  ·  版本 {r['version_id']}",
                           href="../../../data/"+r["raw_path"]+(f"#page={page}" if page else ""),
                           rows=group))
    return result


def introduction(s, date):
    return f"""# 西南石油大学问答语料质量诊断

{date} 生成 · 当前版本 {s['documents']:,} 份文档 · {s['rows']:,} 个正文块 · 云端检索初评 v1

**建议先处理原件中存在、检索库中缺失或错配的证据。** 本地原件全部通过哈希校验，可以保留这批资料做下一轮对照。最先复查的三个位置分别涉及表格整页缺失、课程名称错配和专业信息脱离正文。

| 优先核查 | 在哪里看到 | 可能怎样影响问答 |
| --- | --- | --- |
| 有表格却没有对应页的块 | 版本 2277 在 65663 结束，PDF 还有 5 页课程与学分表 | 这些原页数据没有机会参与检索 |
| 一条课程记录混入另一门课 | 68018 前面出现“军事技能”，同页后 25 行都带入该课 | 用户按课程号查询时，可能召回另一门课程的数据 |
| 专业与答案分离 | q0001 的软件工程培养方案标题排第 1，学分证据排第 16 | 4B、1024 维的 Top 15 会漏掉标注的学分条款 |
| 评测未覆盖部分问题 | {s['positive_ids']} 个不同正例中有 {s['positive_ids_split']} 个在送入接口前被切分 | 现有分数无法验证长正例的处理效果 |

**如何阅读**　逐条数据库查询与日志统计描述现状。标有“核实”的案例还对照过原件。“待查”表示规则命中，需要看原文才能决定。不同条件可能命中同一块，不计算合并错误率。全程未改动语料、未生成新分块，也没有请求模型接口。
"""


def conclusions(s):
    return f"""## 6. 下一轮先验证哪些问题

### 6.1 按影响范围安排复查

| 顺序 | 复查对象 | 依据 | 可用于检验的具体问题 |
| --- | --- | --- | --- |
| 1 | 缺页与乱码 | 版本 2277 的 5 页表格未定位，4 个块含 PDF 字形占位符 | 能否从原件定位到每张表、每个课程号和对应数值？只含页码的页面是否被排除？ |
| 2 | 页首数据被当作列名 | {s['suspect_tables']} 个页内表格片段的 {s['suspect_course_rows']} 行命中十位编号条件 | 对照 68017～68019，能否把课程号 2224001020 限定在军事技能一行？ |
| 3 | 主体与条款分离 | 班型、专业、教师姓名、适用人群分别落在标题或相邻块 | 询问创新班和卓越班 4-1 总学分，证据能否分别指向 19.3 和 18.3？ |
| 4 | 无关控件与极端长度 | {s['html_rules']['页面控件']} 条网页控件线索，另有栏目独立和多栏目合一的情况 | 是否能排除 3454 的关闭链接，同时保留 721 的适用对象和 50898 的日期？ |
| 5 | 标注覆盖与重复计分 | 题目与正例配对中有 {s['all_miss_pairs']} 对在所有配置 Top 50 均未命中 | 漏掉一个正例 ID 时，是否从其他出处取得了相同答案？ |

### 6.2 怎么做一次公平的后续对照

1. **先固定原始证据。** 按原件摘要、页表行或 HTML 位置、必要引文和适用范围登记证据。先复查旧题，再补充跨页课程、同专业不同班型、单独日期和长主页中的具体成果等题目。另留一部分题做最终验证。
2. **分别验证分块和上下文。** 可从 Qwen3-Embedding-4B、1024 维起步。保持同一批原件、查询、提示、相似度和 K，依次对比原始基线、调整分块、在相同分块上补充主体及标题。只有实际跑过才能评估召回变化。
3. **先看证据能否入围，再看完整性。** 检查 Top 15～50 的原始证据覆盖。候选已丢失的证据无法靠仅重排原候选找回。对已入围但缺少上下文的片段，后续可固定候选池、重排器和最终 Token 预算，比较重排前后扩展的差异。
4. **区分重复正文和重复事实。** 同文异班须保留出处，多个等价正例可另计事实命中。新分块改变 ID 后应回指原始证据，不能直接沿用旧 ID 计算新系统得分。

### 6.3 统计范围与复查入口

本报告只分析本次已冻结的语料、[31 题标注](../../../embeddingExperiment/evaluation/datasets/v1/questions.jsonl)和既有排名。对照的个案为定向抽查，不能外推为全库错误率。没有对全部图像进行 OCR，也没有对每个块做语义人工判定。页面有定位不代表提取无遗漏，未标注不代表不相关。

| 想复查的内容 | 文件 |
| --- | --- |
| 逐文档缺页、全库长度、Token、重复与异常 | [文档](documents.csv) · [逐块](chunk_audit.csv) · [同文组](same_text.csv) · [来源](sources.csv) |
| 网页片段、表格行绑定 | [HTML](html_review.csv) · [PDF](pdf_tables.csv) |
| 预切分、候选重复、正例名次和相邻关系 | [向量化](embedding_jobs.csv) · [逐档 K](ranking_summary.csv) · [正例](ranking_evidence.csv) · [距离](ranking_distance.csv) |
| 字段、运行参数、输入及导出文件校验值 | [字段说明](csv-help.md) · [运行记录](metrics.json) · [程序说明](../../README.md) |

在项目根目录可以运行下列命令查看完整正文及同版本前后各一块。结果含原件路径与页表行信息。

```powershell
python dataPreparationExperiment/run_diagnosis.py --inspect 27065 27075 68018
```
"""


def write(out, manifest, sections, rows):
    s = manifest["stats"]
    img = _picture(out, DATA/next(r["raw_path"] for r in rows if r["version_id"]==2277),
                   14, (79,70,508,222), "page14.png", "版本 2277 第 14 页上部，实际可见课程结构表")
    sections[0] = sections[0].replace("### 1.3", img+"\n\n### 1.3")
    blocks = [introduction(s,manifest["started_at"][:10]),*sections,conclusions(s)]
    md = "\n\n".join(x.strip() for x in blocks)+"\n"
    (out/"quality_report.md").write_text(md,encoding="utf-8")
    (out/"csv-help.md").write_text((HERE/"csv-help.md.in").read_text(encoding="utf-8"),encoding="utf-8")
    renderer = MarkdownIt("commonmark",{"html":False}).enable("table")
    def render(text):
        content = renderer.render(text)
        # 帮助阅读宽表，图片也打包进 HTML，复制单个报告即可离线阅读。
        content = content.replace("<table>",'<div class="tablebox"><table>').replace("</table>","</table></div>")
        def embed(m):
            path = out/m[1]
            check(path.parent == out and path.is_file(),f"截图缺失 {path}")
            return 'src="data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode()+'"'
        return re.sub(r'src="([a-z0-9_]+\.png)"',embed,content)
    markup = []
    for index,block in enumerate(blocks):
        markup.append(f'<section id="part{index}">{render(block)}</section>')
        if index==0:
            markup.append('<div id="cases"></div>')
        if index==1:
            markup[-1] = markup[-1].replace('<h3>1.4','<div id="chart"></div><h3>1.4')
    payload = dict(cases=cases(rows),bins=s["bin_labels"],dist=s["distribution"])
    html = (HERE/"template.html").read_text(encoding="utf-8")
    html = html.replace("{{date}}",escape(manifest["started_at"][:10])).replace("{{content}}","\n".join(markup))
    html = html.replace("{{data}}",json.dumps(payload,ensure_ascii=False).replace("<",r"\u003c"))
    (out/"report.html").write_text(html,encoding="utf-8")
