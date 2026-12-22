"""PyCharm 直接运行，或在项目根目录执行 python dataPreparationExperiment/run_diagnosis.py。"""
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from audit_io import (HERE, ROOT, DB, SNAPSHOT, EVALUATION, DATASET, ROWS_SHA, QUESTIONS_SHA,
                      check, csv_rows, digest, documents, validate, verify_originals)
import encoding_audit
import html_audit
import pdf_audit
import ranking_audit
import overview
import report


def new_folder():
    # 只创建新目录。重复运行和同秒启动均不覆盖旧报告。
    tag = datetime.now().strftime("%Y%m%d-%H%M%S")
    for i in range(1,1000):
        folder = HERE / "outputs" / (tag if i==1 else f"{tag}-{i:02d}")
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            continue
    raise FileExistsError("无法创建独立报告目录")


def inspect(ids, db):
    """只读回查任意块，前后关系以版本与 ordinal 为准。"""
    for cid in ids:
        row = db.execute("""SELECT c.*,v.title,v.raw_path,d.current_version_id FROM chunks c
                        JOIN versions v ON v.id=c.version_id JOIN documents d ON d.id=v.document_id
                        WHERE c.id=?""", (cid,)).fetchone()
        if not row:
            print(f"未找到 {cid}")
            continue
        print(f"\n{row['title']}  ·  版本 {row['version_id']}  ·  "
              f"{'当前' if row['current_version_id']==row['version_id'] else '历史'}")
        print(ROOT / "data" / row["raw_path"])
        for r in db.execute("""SELECT * FROM chunks WHERE version_id=? AND ordinal BETWEEN ? AND ?
                             ORDER BY ordinal""",(row["version_id"],row["ordinal"]-1,row["ordinal"]+1)):
            loc = json.loads(r["locator"])
            print("\n", "▶" if r["id"] == cid else " ", r["id"],"序号",r["ordinal"],
                  {k:loc[k] for k in ("page","table","row","paragraph") if k in loc})
            print(r["text"])


def run(db):
    start = datetime.now().astimezone()
    before = digest(DB)
    print("1/5  核对当前版本、逐行映射与评测签名",flush=True)
    rows, docs = validate(db), documents(db)
    print(f"2/5  逐份核验 {len(docs):,} 份原件并检查 PDF 物理页",flush=True)
    verify_originals(docs)
    out = new_folder()
    print(f"3/5  回放分段与请求记录，离线统计 Token。运行目录 {out}",flush=True)
    encoding, models, counts, splits = encoding_audit.analyze(rows,out)
    print("4/5  核对重复、短块、字符异常、HTML、PDF 及检索排名",flush=True)
    overview_md, stats = overview.analyze(db,rows,docs,counts,splits,out)
    sections = [overview_md, html_audit.analyze(db,out), pdf_audit.analyze(db,out), encoding,
                ranking_audit.analyze(db,out,SNAPSHOT,EVALUATION,DATASET)]
    html = csv_rows(out/"html_review.csv")
    pdf = csv_rows(out/"pdf_tables.csv")
    evidence = csv_rows(out/"ranking_evidence.csv")
    ranks = csv_rows(out/"ranking_summary.csv")
    check(len(ranks)==84 and len(evidence)==85, "历史评测明细不全")
    focus = next(r for r in ranks if r["model"]=="Qwen/Qwen3-Embedding-4B"
                 and r["dimensions"]=="1024" and r["top_k"]=="30")
    positive_ids = {int(r["chunk_id"]) for r in evidence}
    stats.update(html_rules=dict(Counter(r["rule"] for r in html)),
                 html_flagged_rows=len({r["chunk_id"] for r in html}),
                 table_fragments=len(pdf),suspect_course_rows=sum(int(r["首行编号待查数"]) for r in pdf),
                 suspect_tables=sum(int(r["首行编号待查数"])>0 for r in pdf),
                 marked_pairs=len(evidence), positive_ids=len(positive_ids),
                 positive_ids_split=len(positive_ids & set().union(*splits.values())),
                 all_miss_pairs=sum(int(r["hit_configs"])==0 for r in evidence),
                 qwen4b_1024_top30_repeats=int(focus["repeat_slots"]), encoding=models)
    print("5/5  生成 Markdown、离线 HTML 和统计索引",flush=True)
    check(digest(DB) == before, "诊断期间数据库文件变化，请核对实验版本")
    manifest = dict(started_at=start.isoformat(timespec="seconds"),
                    database=str(DB.relative_to(ROOT).as_posix()), database_sha256=before,
                    rows_sha256=ROWS_SHA, questions_sha256=QUESTIONS_SHA,
                    snapshot=SNAPSHOT.relative_to(ROOT).as_posix(),
                    ranking_sha256=digest(EVALUATION/"rankings.jsonl"), stats=stats)
    report.write(out,manifest,sections,rows)
    manifest["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    manifest["files"] = {p.name:digest(p) for p in sorted(out.iterdir()) if p.is_file()}
    (out/"metrics.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("报告已保存",out/"report.html",flush=True)


def main():
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inspect",type=int,nargs="+",help="仅按 ID 查看原始块和同版本相邻块，不生成新报告")
    args = p.parse_args()
    with closing(sqlite3.connect(DB.resolve(strict=True).as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if args.inspect:
            inspect(args.inspect,db)
        else:
            run(db)


if __name__ == "__main__":
    main()
