"""只在生成数据后做对照。案例检查不参与切块或排序。"""

import hashlib
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing

from .review import load_decisions
from .source import DB, dump, require
from .chunking import SOFT, PARENT

# 沿用第一轮诊断的七个字面栏目，便于前后对比。
LABELS = (
    "个人简介",
    "代表性成果",
    "研究领域",
    "主要研究项目",
    "研究团队",
    "个人经历",
    "教育背景及工作经历",
)


def new_stats():
    return dict(
        sizes=defaultdict(list), structure=[], long=[], review=[], per_doc={}, kinds=Counter(),
        allocated=Counter(), decisions=load_decisions(), applied=defaultdict(list),
    )


def baseline():
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return dict(
            db.execute(
                """SELECT count(*) AS total, count(distinct c.text) AS distinct_text,
              sum(length(c.text)<20) AS short, max(length(c.text)) AS longest,
              sum(c.text IN (?,?,?,?,?,?,?)) AS heading
            FROM documents d JOIN versions v ON d.current_version_id=v.id
            JOIN chunks c ON c.version_id=v.id WHERE v.topic='faculty'""",
                LABELS,
            ).fetchone()
        )


def examples(db):
    """复核首轮的定点样本，也检查英文标题、表格列与跨栏目污染。"""
    cases = []
    targets = [
        (1374, "45147、45148", "赵琴琴", "研究领域", "消费者行为、旅游管理、人工智能、低碳经济"),
        (513, "19180", "苟如意", "研究方向", "油气产业机器人"),
        (1093, "39508", "孟庆成", "教育经历", "桥梁与隧道工程，博士研究生"),
        (61, "1911", "龚捷", "个人简历", "同年7月分配到西南石油大学"),
        (70, "", "GongJie", "Research Field", "Computer Architecture"),
        (2445, "", "黎舟", "代表性成果", "题名：How to generate a museum"),
        (588, "", "王兵", "教育背景", "学校及专业：西南石油学院环境工程专业"),
        (1670, "", "廖静宇", "学术论文", "陕西教育（高教版） ｜ 独著 ｜ 四类期刊"),
        (2156, "", "梁政", "教学科技成果奖", "四川省教学成果特等奖 ｜ 梁政（1） ｜ 2013"),
    ]
    for did, old, name, section, key in targets:
        row = db.execute(
            """SELECT r.chunk_id,r.parent_id,r.search_text,c.text
             FROM retrieval_chunks r JOIN chunks c ON r.chunk_id=c.id
             WHERE r.doc_id=? AND instr(r.search_text,?)>0 AND instr(r.search_text,?)>0
             AND instr(c.text,?)>0 ORDER BY r.chunk_id LIMIT 1""",
            (did, name, section, key),
        ).fetchone()
        require(row is not None, f"原件示例未通过，文档 {did} / {section}")
        cases.append(dict(row, doc=did, old=old, section=section, name=name, key=key))

    rows = db.execute(
        """SELECT p.prefix,min(c.id) lo,max(c.id) hi,count(distinct p.id) parents,
                  count(*) n FROM parents p JOIN chunks c ON p.id=c.parent_id
             WHERE p.doc_id=101 AND c.status='ready'
             GROUP BY p.prefix ORDER BY lo"""
    )
    labels = ["论文成果", "专著", "科研与教学获奖", "专利", "代表性主研项目"]
    long_case = {r["prefix"].split(" ｜ ")[-1]: dict(r) for r in rows}
    require(all(l in long_case for l in labels), "长成果块的栏目缺失")
    # 旧块的 128 行是 5 个栏目和 123 条记录。逐条检查，不假设旧 ID 可直接复用。
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)) as old:
        content = old.execute("SELECT text FROM chunks WHERE id=2245").fetchone()[0]
    lines = [x.strip() for x in content.splitlines() if x.strip()]
    body = [
        r[0]
        for r in db.execute(
            """SELECT c.text FROM chunks c JOIN parents p ON p.id=c.parent_id
                WHERE p.doc_id=101 AND p.prefix IN (?,?,?,?,?) ORDER BY p.ordinal,c.ordinal""",
            [long_case[l]["prefix"] for l in labels],
        )
    ]
    require([x for x in lines if x not in labels] == body, "旧 2245 的成果条目缺失、乱序或合并")
    require(
        not db.execute(
            """SELECT 1 FROM parents p JOIN chunks c ON c.parent_id=p.id
              WHERE p.doc_id=626 AND instr(p.prefix,'论文') AND instr(c.text,'专利名称：')"""
        ).fetchone(),
        "专利表错误沿用论文标题",
    )
    require(
        "大学英语听说课分小组教学实践与有效性研究" in cases[-2]["text"]
        and "石油天然气装备特色创新人才培养体系改革与实践" in cases[-1]["text"],
        "无表头成果表漏失行标题或跨行单元格",
    )
    return cases, {l: long_case[l] for l in labels}


def distribution(xs, limit):
    ordered = sorted(xs)
    return dict(
        count=len(xs),
        p50=ordered[(len(xs) - 1) // 2],
        p95=ordered[int(0.95 * (len(xs) - 1))],
        maximum=ordered[-1],
        over=sum(x > limit for x in xs),
    )


def summarize(db, docs, stats):
    prior = baseline()
    current = dict(
        db.execute(
            """SELECT count(*) total,count(distinct c.text) distinct_text,
           count(distinct r.search_text) distinct_search,sum(length(c.text)<20) short,
           sum(length(r.search_text)<20) short_search,max(length(c.text)) longest,
           sum(c.text IN (?,?,?,?,?,?,?)) AS heading
           FROM chunks c JOIN retrieval_chunks r ON r.chunk_id=c.id""",
            LABELS,
        ).fetchone()
    )
    require(
        prior["total"] == sum(d["baseline_chunks"] for d in docs if d["phase"] == "faculty"),
        "旧教师样本统计有变动",
    )
    require(
        current["total"] == len(stats["sizes"]["child"]) and current["heading"] == 0,
        "视图行数或孤立栏目异常",
    )
    require(all(c["ready"] > 0 for c in stats["per_doc"].values()), "存在无可检索内容的教师主页")
    # 标识真实检索输入的内容与顺序。模型、维度等设置另由未来索引记录。
    h = hashlib.sha256()
    for r in db.execute(
        "SELECT chunk_id,parent_id,doc_id,search_text FROM retrieval_chunks ORDER BY chunk_id"
    ):
        h.update((dump(tuple(r)) + "\n").encode("utf-8"))
    totals = sum(stats["per_doc"].values(), Counter())
    totals.setdefault("review", 0)  # Counter 相加会丢弃为零的字段。
    return dict(
        baseline=prior,
        ready=current,
        aggregate=dict(totals),
        docs=len(docs),
        processed=len(stats["per_doc"]),
        units=len({d["unit"] for d in docs if d["phase"] == "faculty"}),
        body_tables=sum(c["grid"] > 0 for c in stats["per_doc"].values()),
        child_tokens=distribution(stats["sizes"]["child"], SOFT),
        parent_tokens=distribution(stats["sizes"]["parent"], PARENT),
        review_reasons=dict(Counter(r[-1] for r in stats["review"])),
        reviewed_chunks=dict(stats["applied"]),
        beyond_480_chars=sum(c[3] > 480 for c in stats["long"]),
        retrieval_sha256=h.hexdigest(),
    )
