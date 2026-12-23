"""三张实体表只存实验语料。原网页快照的解析入口、日志和待复核原因随本轮输出归档。"""

from collections import Counter
from dataclasses import replace
from pathlib import Path
import sqlite3

from .review import resolve
from .source import dump, require
from .chunking import SOFT, search_text, tokens


def connect(path, docs):
    require(not path.exists(), f"拒绝覆盖 {path}")
    db = sqlite3.connect(path)
    try:
        db.row_factory = sqlite3.Row
        db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        db.execute("BEGIN")
        db.executemany(
            """INSERT INTO documents VALUES(
          :id,:title,:url,:landing_url,:unit,:source_key,:format,:doc_type,
          :published_at,:raw_path,:raw_sha256,'pending')""",
            docs,
        )
        return db
    except BaseException:
        db.close()
        raise


def slice_text(lines, ref):
    """同一公式供入库校验和 --inspect 回查。block 为从 1 开始的规范化正文行。"""
    first, last = ref["block_start"], ref["block_end"]
    require(1 <= first <= last <= len(lines), "定位越界")
    joined = "\n".join(b.text for b in lines[first - 1 : last])
    return joined[ref.get("start", 0) : ref.get("end")]


def validate(doc, lines, removed, parents):
    """按行复原内容，保证每行要么进入正文，要么被显式归类。防止重复遍历嵌套表格。"""
    cursor = 1
    pieces = {}
    for p in parents:
        if p.heading:
            require(removed[p.heading] == "栏目标题", "栏目定位错误")
        require(doc["title"] in p.prefix and doc["unit"] in p.prefix, "缺少主体")
        for c in p.children:
            key = (c.first, c.last)
            if key not in pieces:
                while cursor in removed:
                    cursor += 1
                require(c.first == cursor, f"文档 {doc['id']} 第 {cursor} 行漏失或重复")
                cursor = c.last + 1
                pieces[key] = []
            require(bool(c.text.strip()) and slice_text(lines, c.locator()) == c.text, "子块定位错误")
            pieces[key].append(c.text)
    while cursor in removed:
        cursor += 1
    require(cursor == len(lines) + 1, "有正文未分配")
    for (first, last), parts in pieces.items():
        raw = "\n".join(b.text for b in lines[first - 1 : last])
        require(
            "".join(parts) == raw and not any(n in removed for n in range(first, last + 1)),
            f"文档 {doc['id']} 第 {first} 行回放失败",
        )


def save(db, doc, lines, removed, parents, stats, *, source_only=False):
    validate(doc, lines, removed, parents)
    require(not source_only or (not parents and len(removed) == len(lines)), "来源页仍有未处理的正文")
    did = doc["id"]
    counts = Counter()
    counts.update(
        lines=len(lines),
        grid=sum(b.grid for b in lines),
        headings=sum(reason == "栏目标题" for reason in removed.values()),
        omitted=sum(reason != "栏目标题" for reason in removed.values()),
    )
    for no, reason in removed.items():
        stats["structure"].append((did, no, reason))
    for p in parents:
        # 先预留原顺序中的 ID。删除孤立块只收紧页内 ordinal，后面的 ID 保持不变。
        stats["allocated"]["parent"] += 1
        pid = stats["allocated"]["parent"]
        offset = stats["allocated"]["child"]
        stats["allocated"]["child"] += len(p.children)
        if doc["phase"] == "faculty" and len(p.children) == 1 and p.children[0].issue:
            child = p.children[0]
            action, corrected = resolve(stats["decisions"], doc, child.locator(), child.text)
            if action:
                stats["applied"][action].append(offset + 1)
                if corrected is None:
                    counts["omitted"] += 1
                    stats["structure"].append((did, child.first, f"人工复核删除（{child.issue}）"))
                    continue
                # 父块正文由 children 生成，子块与上下文使用同一份修正值。
                p = replace(p, children=[replace(child, text=corrected, issue="")])
        counts["parents"] += 1
        loc = dict(block_start=p.children[0].first, block_end=p.children[-1].last)
        if p.heading:
            loc["heading"] = p.heading
        db.execute(
            "INSERT INTO parents(id,doc_id,ordinal,kind,prefix,body,locator) VALUES(?,?,?,?,?,?,?)",
            (pid, did, counts["parents"], p.kind, p.prefix, p.body, dump(loc)),
        )
        stats["sizes"]["parent"].append(tokens(search_text(p.prefix, p.body)))
        for j, c in enumerate(p.children, 1):
            text = search_text(p.prefix, c.text)
            length = tokens(text)
            status = "review" if c.issue else "ready"
            cid = offset + j
            db.execute(
                "INSERT INTO chunks(id,parent_id,ordinal,text,locator,status) VALUES(?,?,?,?,?,?)",
                (cid, pid, j, c.text, dump(c.locator()), status),
            )
            counts[status] += 1
            stats["kinds"][p.kind, status] += 1
            if c.issue:
                stats["review"].append((did, pid, cid, c.first, c.last, c.issue))
            else:
                stats["sizes"]["child"].append(length)
                if length > SOFT or len(text) > 480:
                    stats["long"].append((did, pid, cid, len(text), length))
    require(source_only or counts["ready"] + counts["review"] > 0, "文档缺少子块")
    db.execute("UPDATE documents SET stage='processed' WHERE id=?", (did,))
    stats["per_doc"][did] = counts


def verify_database(db, expected, source_only=frozenset()):
    require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "数据库校验失败")
    require(not db.execute("PRAGMA foreign_key_check").fetchall(), "外键异常")
    for table, key in [("parents", "doc_id"), ("chunks", "parent_id")]:
        require(
            not db.execute(
                f"SELECT {key} FROM {table} GROUP BY {key} HAVING min(ordinal)<>1 OR max(ordinal)<>count(*)"
            ).fetchone(),
            "顺序不连续",
        )
    processed = {r[0] for r in db.execute("SELECT id FROM documents WHERE stage='processed'")}
    require(
        processed == expected and source_only <= expected
        and expected - source_only == {r[0] for r in db.execute("SELECT DISTINCT doc_id FROM parents")},
        "待处理页面误入实验或缺页",
    )
    require(
        not db.execute(
            """SELECT p.id FROM parents p LEFT JOIN chunks c ON p.id=c.parent_id
                GROUP BY p.id HAVING count(c.id)=0 OR count(DISTINCT c.status)>1"""
        ).fetchone(),
        "父块无子块或混入未核实记录",
    )
    require(
        db.execute("SELECT count(*) FROM retrieval_chunks").fetchone()[0]
        == db.execute("SELECT count(*) FROM chunks WHERE status='ready'").fetchone()[0],
        "检索范围不符",
    )
