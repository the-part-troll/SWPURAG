"""阶段 4.3。PyCharm 直接运行，生成新的完整实验快照，不修改旧库或已复核的输入。"""

import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tokenizers
from run_preparation import new_folder, now, parser_files
from preparation import database
from preparation.source import DATASETS, HERE, ROOT, DATA, DB, digest, dump, read_raw, require
from preparation.chunking import SOFT, TARGET, PARENT, TOKEN_SHA
from preparation.pdf_layout.extract import read_gz
from preparation.pdf_chunks import audit, report
from preparation.pdf_chunks.model import child_locator, parents
from preparation.pdf_chunks.text import prepare

HTML = DATASETS / "v2-html-reviewed"
PDF = HERE / "outputs/pdf-4.2/20261226-004152"
HTML_SHA = "7849cdeb3adbd32097cfc95f76878935451d9a85d6ab9ea75f0ae26f2c61c349"
PDF_SHA = "4c688ffb13f4019afdc36e6360f80d41d4e801cc1c1e33aa3f38edd724438406"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def readonly(path):
    return closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True))


def check_files(folder, files):
    for name, sha in files.items():
        require(digest(folder/name) == sha, f"文件摘要不符 {name}")


def inputs():
    require(digest(HTML/"manifest.json") == HTML_SHA and digest(PDF/"manifest.json") == PDF_SHA,
            "输入快照不符，不能套用本轮审核结果")
    html = read_json(HTML/"manifest.json")
    pdf = read_json(PDF/"manifest.json")
    require(html["status"] == pdf["status"] == "completed" and pdf["revision"] == "confirmed"
            and not pdf["metrics"]["待确认"] and html["tokenizer_sha256"] == TOKEN_SHA, "输入未定稿")
    check_files(HTML, html["files"])
    check_files(PDF, pdf["files"])
    check_files(HERE, {k: v for k, v in pdf["sources"].items() if not k.endswith(".py")})
    require(digest(DB) == html["baseline_sha256"], "原始库有更新，需重新确定对照范围")
    layout = HERE/pdf["base"]
    check_files(layout, {"codes.csv": read_json(layout/"manifest.json")["files"]["codes.csv"]})
    docs = [json.loads(line) for line in (HTML/"sources.jsonl").read_text(encoding="utf-8").splitlines()]
    require(len({d["id"] for d in docs}) == len(docs) == 2685, "文档清单不完整")
    return docs, html, pdf, layout


def pdf_record(doc, pdf):
    i = doc["id"]
    name = f"parsed/{i}.json.gz"
    read_raw(doc)
    d = read_gz(PDF/name)
    require(all(doc[key] == val for key, val in d["document"].items()), f"复核文档不匹配 {i}")
    doc.update(phase="pdf", pdf_record=(PDF/name).relative_to(HERE).as_posix(),
               pdf_record_sha256=pdf["files"][name])
    sources = [g["source"] for g in d["tables"] if "source" in g]
    if sources:
        doc["pdf_supplements"] = sources
    return d


def logical_hash(db):
    """按行核对三张表，包括不出现在检索视图里的上下文、来源、定位、状态及顺序。"""
    h = hashlib.sha256()
    for table in ("documents", "parents", "chunks"):
        for row in db.execute(f"SELECT * FROM {table} ORDER BY id"):
            h.update((dump(tuple(row))+"\n").encode())
    return h.hexdigest()


def build(db):
    docs, html, pdf, layout = inputs()
    with readonly(HTML/"corpus.sqlite3") as base:
        base.backup(db)
    db.execute("PRAGMA foreign_keys=ON")
    with readonly(DB) as source:
        old = audit.old_stats(source, docs)
    empty = {r[0] for r in db.execute("""SELECT id FROM documents WHERE format='html'
             AND NOT EXISTS (SELECT 1 FROM parents WHERE doc_id=documents.id)""")}
    results = audit.Audit(db, layout/"codes.csv")
    for doc in sorted(docs, key=lambda x: x["id"]):
        if doc["format"] == "pdf":
            results.save(db, pdf_record(doc, pdf))
    db.commit()
    ids = {d["id"] for d in docs}
    database.verify_database(db, ids, empty)
    metrics = audit.retrieval(db, results.last_html, html["metrics"])
    metrics.update(pdf=results.finish(old), documents=len(docs), source_only=sorted(empty),
                   total_parents=db.execute("SELECT count(*) FROM parents").fetchone()[0],
                   total_chunks=db.execute("SELECT count(*) FROM chunks").fetchone()[0],
                   logical_sha256=logical_hash(db))
    require(metrics["ready"] == metrics["html_ready"] + metrics["pdf"]["ready"], "检索条目数不符")
    examples = report.examples(db, old["examples"])
    require(digest(DB) == html["baseline_sha256"] and digest(HTML/"corpus.sqlite3") == html["files"]["corpus.sqlite3"],
            "建库期间输入发生变化")
    return docs, html, results, metrics, examples


def dataset(name):
    path = (DATASETS/name).resolve(strict=True)
    require(path.parent == DATASETS.resolve() and path.name.startswith("v2-full"), "请使用完整快照目录名")
    info = read_json(path/"manifest.json")
    require(info["status"] == "completed" and info["scope"] == "v2-full"
            and info["pdf_manifest_sha256"] == PDF_SHA and info["base_manifest_sha256"] == HTML_SHA,
            "不匹配的完整快照")
    check_files(path, info["files"])
    return path, info


def run(check, verify):
    start, stamp = monotonic(), now()
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        docs, html, results, metrics, examples = build(db)
        sources = "".join(dump(doc)+"\n" for doc in docs)
        print("检索总数", metrics["ready"], "其中 PDF", metrics["pdf"]["ready"],
              "PDF 父块", metrics["pdf"]["parents"], "待核", len(results.review))
        if check:
            print("内存检查通过", dump(metrics["pdf"]))
            return
        if verify:
            out, info = dataset(verify)
            require(info["metrics"] == metrics, "重建统计或内容摘要不一致")
            require((out/"sources.jsonl").read_text(encoding="utf-8") == sources, "重建的来源清单不符")
        else:
            out = new_folder("v2-full")
            with closing(sqlite3.connect(out/"corpus.sqlite3")) as result:
                db.backup(result)
            (out/"sources.jsonl").write_text(sources, encoding="utf-8", newline="\n")
    with readonly(out/"corpus.sqlite3") as saved:
        database.verify_database(saved, {d["id"] for d in docs}, set(metrics["source_only"]))
        require(logical_hash(saved) == metrics["logical_sha256"], "落盘内容与重建结果不一致")
        require(audit.retrieval(saved, results.last_html, html["metrics"])["retrieval_sha256"]
                == metrics["retrieval_sha256"], "检索视图不一致")
    if verify:
        print("已逐表比对、复算检索视图并校验清单和全部导出文件", out)
        return
    results.export(out)
    report.export(out, metrics, docs, examples, results.dupes)
    files = {p.relative_to(out).as_posix(): digest(p) for p in sorted(out.rglob("*")) if p.is_file()}
    parsers = parser_files()
    parsers[Path(__file__).resolve().relative_to(ROOT).as_posix()] = digest(Path(__file__))
    info = dict(scope="v2-full", status="completed", started_at=stamp, finished_at=now(),
                elapsed_seconds=round(monotonic()-start, 2), base_snapshot=HTML.name,
                base_manifest_sha256=HTML_SHA, pdf_snapshot=PDF.relative_to(HERE).as_posix(),
                pdf_manifest_sha256=PDF_SHA, last_html_chunk_id=results.last_html,
                baseline_database=html["baseline_database"], baseline_sha256=html["baseline_sha256"],
                python=sys.version.split()[0], sqlite=sqlite3.sqlite_version, tokenizers=tokenizers.__version__,
                tokenizer=html["tokenizer"], tokenizer_sha256=TOKEN_SHA,
                limits=dict(target=TARGET, child=SOFT, parent=PARENT), source_manifests=html["source_manifests"],
                supplements=html["supplements"], parser_files=parsers, metrics=metrics, files=files)
    (out/"manifest.json").write_text(json.dumps(info, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("已生成", out/"report.html")


def inspect(name, ids):
    out, info = dataset(name)
    with readonly(out/"corpus.sqlite3") as db:
        db.row_factory = sqlite3.Row
        for cid in ids:
            row = db.execute("""SELECT c.text,c.status,c.locator,c.ordinal AS child_no,
                p.id AS pid,p.prefix,p.body,p.ordinal AS parent_no,d.id,d.format,d.raw_path,d.landing_url,d.url
                FROM chunks c JOIN parents p ON c.parent_id=p.id JOIN documents d ON d.id=p.doc_id
                WHERE c.id=?""", (cid,)).fetchone()
            require(row is not None, f"编号不存在或已在此前复核中删除 {cid}")
            print(f"\n子块 {cid}（{row['status']}） 父块 {row['pid']} 文档 {row['id']}")
            path = (DATA/row["raw_path"]).as_uri()
            loc = json.loads(row["locator"])
            if row["format"] == "pdf":
                require(cid > info["last_html_chunk_id"], "编号范围异常")
                file = PDF/f"parsed/{row['id']}.json.gz"
                require(digest(PDF/"manifest.json") == PDF_SHA and digest(file) ==
                        read_json(PDF/"manifest.json")["files"][f"parsed/{row['id']}.json.gz"], "复核记录变化")
                book = prepare(read_gz(file))
                p = list(parents(book))[row["parent_no"]-1]
                c = p.children[row["child_no"]-1]
                require((p.prefix, p.body, c.text, dump(child_locator(book, c))) ==
                        (row["prefix"], row["body"], row["text"], row["locator"]), "回查结果不符")
                path += f"#page={loc['page']}"
                for g, n in book.units[c.first].rows:
                    r = book.row((g, n))
                    print(f"逻辑表 {g} 行 {n}，第 {r['page']} 页第 {r['table']} 表第 {r['row']} 行",
                          dump(r.get("reviewed_fields", {})))
            print(path, row["landing_url"] or row["url"], row["locator"], row["prefix"],
                  row["text"], "—— 父块正文 ——", row["body"], sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="在内存中试建和核验，不写文件")
    action.add_argument("--verify", metavar="快照名", help="从输入重放，与已导出的完整快照核对")
    action.add_argument("--inspect", nargs="+", type=int, metavar="子块ID", help="回查子块、父块和原件")
    parser.add_argument("--dataset", default="v2-full", help="回查时使用的完整快照名")
    args = parser.parse_args()
    if args.inspect:
        inspect(args.dataset, args.inspect)
    else:
        run(args.check, args.verify)
