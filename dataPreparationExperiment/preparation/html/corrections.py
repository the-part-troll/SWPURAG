"""在内存中按原件证据修订第三阶段结果。普通 HTML 已全部分配 ID，新增记录从末尾追加。"""

from collections import Counter
import json

from . import pages, supplements
from ..chunking import PARENT, SOFT, search_text, tokens
from ..source import dump, read_raw, require


REASONS = {
    "jobs": "勤工助学图片转写",
    "assistants": "研究生三助图片转写",
    "degrees": "学位点图片转表格",
    "awards": "通知附件1",
    "year": "人工修正预约年份",
}


def reason(rule):
    if rule["action"] != "phone":
        return REASONS[rule["action"]]
    return "用户确认电话续行" if rule.get("confirmed") else "依原表排版合并电话续行"


def targets(db, rule, lines):
    """必须命中本轮的原始独立待审块。电话还要核对所属科室及紧邻的每一行。"""
    anchor = rule["id"]
    count = rule.get("continuations", 0) + 1
    rows = db.execute(
        """SELECT c.*,p.doc_id,p.prefix,p.kind,p.ordinal AS position,p.locator AS parent_ref,
           (SELECT count(*) FROM chunks x WHERE x.parent_id=p.id) AS siblings
           FROM chunks c JOIN parents p ON p.id=c.parent_id WHERE c.id BETWEEN ? AND ? ORDER BY c.id""",
        (anchor, anchor + count - 1),
    ).fetchall()
    require(len(rows) == count, f"复核对象数量不符 {anchor}")
    for j, row in enumerate(rows):
        n = rule["line"] + j
        lead = j == 0 and rule["action"] == "phone"
        require(
            row["doc_id"] == rule["doc"] and row["text"] == lines[n-1].text
            and json.loads(row["locator"]) == {"block_start": n, "block_end": n}
            and row["position"] == rows[0]["position"] + j
            and row["prefix"] == rows[0]["prefix"] and row["ordinal"] == row["siblings"]
            and (row["status"] == "ready" and row["kind"] == "contact" if lead
                 else row["status"] == "review" and row["siblings"] == 1),
            f"子块 {row['id']} 已变更，停止应用旧决定",
        )
    return rows


def write_groups(db, rule, rows, groups, order):
    """锚点沿用原 ID。续行归入首行。一对多的证据按材料中的顺序插在原位置。"""
    first = rows[0]
    original_pid = first["parent_id"]
    last_line = rule["line"] + len(rows) - 1
    result = []
    for row in rows[1:]:
        db.execute("DELETE FROM chunks WHERE id=?", (row["id"],))
        db.execute("DELETE FROM parents WHERE id=?", (row["parent_id"],))
        order.remove(row["parent_id"])
    for index, group in enumerate(groups):
        prefix = first["prefix"] + (" ｜ " + group.title if group.title else "")
        ref = dict(json.loads(first["parent_ref"]), block_end=last_line, review_id=first["id"])
        body = "\n".join(t for _, t in group.parts)
        if rule["action"] == "phone":
            # 首行可能不是该父块的第一条，保留同一父块内前面所有岗位。
            earlier = db.execute("SELECT text FROM chunks WHERE parent_id=? AND ordinal<? ORDER BY ordinal",
                                 (original_pid, first["ordinal"]))
            body = "".join(r[0] + "\n" for r in earlier) + body
        require(tokens(search_text(prefix, body)) <= PARENT, "复核后父块超长")
        if index == 0:
            pid = original_pid
            db.execute("UPDATE parents SET prefix=?,body=?,locator=? WHERE id=?", (prefix, body, dump(ref), pid))
        else:
            pid = db.execute(
                """INSERT INTO parents(doc_id,ordinal,kind,prefix,body,locator)
                   VALUES(?,(SELECT max(ordinal)+1 FROM parents WHERE doc_id=?),?,?,?,?)""",
                (first["doc_id"], first["doc_id"], first["kind"], prefix, body, dump(ref)),
            ).lastrowid
            order.insert(order.index(original_pid) + index, pid)
        for j, (where, text) in enumerate(group.parts, 1):
            require(text.strip() and tokens(search_text(prefix, text)) <= SOFT, "复核后子块为空或超长")
            loc = dump(dict(block_start=rule["line"], block_end=last_line, review_id=first["id"],
                            source=rule["action"], position=where))
            if not result:
                cid = first["id"]
                db.execute("UPDATE chunks SET text=?,locator=?,status='ready' WHERE id=?", (text, loc, cid))
            else:
                cid = db.execute(
                    "INSERT INTO chunks(parent_id,ordinal,text,locator,status) VALUES(?,?,?,?,'ready')",
                    (pid, j, text, loc),
                ).lastrowid
            result.append((cid, pid, where))
    return result


def recount(db, stats, boundary):
    """原始行数和结构审计保留网页口径。所有和检索有关的统计按修订后的库重算。"""
    for c in stats["per_doc"].values():
        c["ready"] = c["review"] = c["parents"] = 0
    stats["long"].clear()
    stats["sizes"].clear()
    stats["kinds"].clear()
    seen = set()
    for r in db.execute(
        """SELECT c.id,c.parent_id,c.text,c.status,p.doc_id,p.kind,p.prefix,p.body
           FROM chunks c JOIN parents p ON p.id=c.parent_id WHERE c.id>? ORDER BY c.id""", (boundary,)
    ):
        did, pid, status = r["doc_id"], r["parent_id"], r["status"]
        counts = stats["per_doc"][did]
        if pid not in seen:
            seen.add(pid)
            counts["parents"] += 1
            stats["sizes"]["parent"].append(tokens(search_text(r["prefix"], r["body"])))
        counts[status] += 1
        stats["kinds"][r["kind"], status] += 1
        if status == "ready":
            text = search_text(r["prefix"], r["text"])
            length = tokens(text)
            stats["sizes"]["child"].append(length)
            if len(text) > 480 or length > SOFT:
                stats["long"].append((did, pid, r["id"], len(text), length))


def apply(db, docs, stats, boundary):
    data = supplements.catalog()
    by_id = {d["id"]: d for d in docs}
    pending_reasons = {r[2]: r[-1] for r in stats["review"]}
    orders, cached, resolved, log = {}, {}, {}, []
    for rule in data["edits"]:
        did, action = rule["doc"], rule["action"]
        doc = by_id[did]
        require(doc["phase"] == "html", "第三阶段修订不得影响其他阶段的文档")
        if did not in cached:
            cached[did] = pages.extract(doc, read_raw(doc)).lines
            orders[did] = [r[0] for r in db.execute("SELECT id FROM parents WHERE doc_id=? ORDER BY ordinal", (did,))]
        lines = cached[did]
        rows = targets(db, rule, lines)
        if action == "delete":
            # 仅删除已核准且独占父块的待审行。保留原编号空洞，避免后续子块错位。
            supplements.original(doc, lines, rule)
            row = rows[0]
            cid, pid = row["id"], row["parent_id"]
            require(len(rows) == row["siblings"] == 1 and cid in pending_reasons
                    and row["status"] == "review", f"删除对象不再是独立待审行 {cid}")
            db.execute("DELETE FROM chunks WHERE id=?", (cid,))
            db.execute("DELETE FROM parents WHERE id=?", (pid,))
            orders[did].remove(pid)
            resolved[cid] = []
            note = f"人工复核删除（{pending_reasons[cid]}）"
            stats["per_doc"][did]["omitted"] += 1
            stats["structure"].append((did, rule["line"], note))
            log.append((did, str(cid), None, None, note, "原网页", f"规范化行 {rule['line']}"))
            continue
        groups = supplements.materialize(doc, lines, rule, data["files"])
        results = write_groups(db, rule, rows, groups, orders[did])
        old_ids = [r["id"] for r in rows if r["status"] == "review"]
        for old_id in old_ids:
            require(old_id not in resolved, f"重复复核 {old_id}")
            resolved[old_id] = [cid for cid, _, _ in results]
        file = data["files"].get(action)
        if file:
            doc.setdefault("supplements", {})[action] = file
        for cid, pid, position in results:
            log.append((did, "、".join(map(str, old_ids)), pid, cid, reason(rule),
                        file["file"] if file else "原网页", position))

    for did, order in orders.items():
        # 先避开唯一键区间，再连续重排文档内部顺序，父块 ID 不变。
        stop = db.execute("SELECT max(ordinal) FROM parents WHERE doc_id=?", (did,)).fetchone()[0]
        db.execute("UPDATE parents SET ordinal=ordinal+? WHERE doc_id=?", (stop, did))
        db.executemany("UPDATE parents SET ordinal=? WHERE id=?", enumerate(order, 1))
    require(set(resolved) <= pending_reasons.keys(), "修订范围越过待复核清单")
    stats["review"] = [r for r in stats["review"] if r[2] not in resolved]
    stats["resolved"] = resolved
    stats["review_log"] = log
    # 已删除行仅保留结构审计，多个号码行仍可指向同一条记录。
    stats["rows"] = [(did, t, r, b, target)
                     for did, t, r, b, cid in stats["rows"] for target in resolved.get(cid, [cid])]
    pending = {r[2] for r in stats["review"]}
    issues = Counter((d, t) for d, t, r, b, cid in stats["rows"] if cid in pending)
    stats["tables"] = [(d, t, mode, physical, n, issues[d, t]) for d, t, mode, physical, n, _ in stats["tables"]]
    recount(db, stats, boundary)
