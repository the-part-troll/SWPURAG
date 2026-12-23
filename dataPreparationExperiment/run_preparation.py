"""PyCharm 直接运行。第一阶段核对全部原件，第二阶段只清洗教师主页。"""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from time import monotonic

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tokenizers
from preparation import database, quality, report, review, source
from preparation.chunking import SOFT, TARGET, PARENT, TOKEN_SHA
from preparation.html.faculty import prepare
from preparation.html.parser import extract
from preparation.source import ROOT, HERE, DB, DATASETS, digest, require


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def new_folder(base="v2"):
    DATASETS.mkdir(exist_ok=True)
    suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
    for i in range(1000):
        name = base if i == 0 else base + "-" + suffix + (f"-{i:02d}" if i > 1 else "")
        path = DATASETS / name
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue
    raise FileExistsError("无法创建独立运行目录")


def parser_files():
    folder = HERE / "preparation"
    paths = [
        HERE / "run_preparation.py",
        folder / "schema.sql",
        review.DECISIONS,
        *sorted(folder.rglob("*.py")),
        ROOT / "swpurag/html.py",
        ROOT / "swpurag/discover.py",
    ]
    return {path.relative_to(ROOT).as_posix(): digest(path) for path in paths}


def process(db, docs, selected, stats):
    completed = 0
    for d in docs:
        if d["id"] not in selected:
            continue
        require(d["phase"] == "faculty", "本阶段只能清洗教师页面")
        lines, removed, parents = prepare(d)
        database.save(db, d, lines, removed, parents, stats)
        completed += 1
        if completed % 250 == 0 or completed == len(selected):
            print(f"  已核对 {completed:,}/{len(selected):,} 个网页", flush=True)
    database.verify_database(db, selected)
    return quality.examples(db)


def build(sample_only=False):
    started = now()
    start = monotonic()
    checksum = digest(DB)
    scripts = parser_files()
    print("1/4  以只读方式核对旧库、采集清单和每份原件的 SHA-256", flush=True)
    docs, receipts = source.snapshot()
    sample = source.faculty_samples(docs)
    expected = {d["id"] for d in docs if d["phase"] == "faculty"}
    require(sample <= expected, "教师抽样不在当前范围")
    print(f"2/4  已锁定 {len(docs):,} 份原件，开始在内存中验证 {len(sample)} 个样例", flush=True)
    with closing(database.connect(Path(":memory:"), docs)) as db:
        quality_cases, long_case = process(db, docs, sample, quality.new_stats())
        if sample_only:
            for case in quality_cases:
                print(case["name"], case["section"], case["key"])
            print("旧 2245 对照条数", sum(g["n"] for g in long_case.values()))
            print("样例通过，未生成新文件。")
            return
    # 全量重新从原件生成，按旧文档 ID 和页内阅读顺序分配确定的本轮父子块 ID。
    print("3/4  生成教师主页实验库，其余文档只登记出处", flush=True)
    stats = quality.new_stats()
    with closing(database.connect(Path(":memory:"), docs)) as db:
        cases, long_case = process(db, docs, expected, stats)
        metrics = quality.summarize(db, docs, stats)
        db.commit()
        require(checksum == digest(DB), "原库在运行期间发生变化")
        require(parser_files() == scripts, "本轮运行期间解析程序发生变化")
        require(all(digest(ROOT / f) == sha for f, sha in receipts.items()), "本轮运行期间清单发生变化")
        print("4/4  写出独立数据库、复核清单和报告", flush=True)
        out = new_folder()
        with closing(sqlite3.connect(out / "corpus.sqlite3")) as dest:
            db.backup(dest)
            dest.row_factory = sqlite3.Row
            database.verify_database(dest, expected)
        report.export(out, docs, stats, sample, metrics, cases, long_case)
    manifest = dict(
        scope="v2-faculty",
        status="completed",
        started_at=started,
        finished_at=now(),
        elapsed_seconds=round(monotonic() - start, 2),
        baseline_database=DB.relative_to(ROOT).as_posix(),
        baseline_sha256=checksum,
        python=sys.version.split()[0],
        sqlite=sqlite3.sqlite_version,
        tokenizers=tokenizers.__version__,
        tokenizer="Qwen/Qwen3-Embedding-0.6B",
        tokenizer_sha256=TOKEN_SHA,
        limits=dict(target=TARGET, child=SOFT, parent=PARENT),
        sample_docs=sorted(sample),
        source_manifests=receipts,
        parser_files=scripts,
        metrics=metrics,
        files={f.name: digest(f) for f in sorted(out.iterdir()) if f.is_file()},
    )
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print("运行完成", out / "quality_report.md")


def inspect(folder, ids):
    require(Path(folder).name == folder and folder not in ("", ".", ".."), "请提供 datasets 下的目录名")
    root = (DATASETS / folder).resolve(strict=True)
    require(root.parent == DATASETS.resolve(), "快照路径不正确")
    info = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    index = root / "sources.jsonl"
    require(info["files"][index.name] == digest(index), "原件清单已变化")
    docs = {d["id"]: d for d in map(json.loads, index.read_text(encoding="utf-8").splitlines())}
    decisions = review.load_decisions()
    uri = (root / "corpus.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        mapping = info["metrics"].get("html", {}).get("resolved", {})
        for requested in ids:
            matches = mapping.get(str(requested), [requested])
            if not matches:
                print(f"原待审子块 {requested} 已按人工复核决定删除，详见 {root / 'reviewed.csv'}")
                continue
            cid = matches[0]
            if matches != [requested]:
                print(f"\n原待审子块 {requested} 对应现有子块", "、".join(map(str, matches)))
            row = db.execute(
                """SELECT c.id,c.text,c.status,c.locator,p.id AS pid,p.doc_id,
                              p.prefix,p.body,p.locator AS parent_ref,
                              (SELECT search_text FROM retrieval_chunks WHERE chunk_id=c.id) AS search_text
                              FROM chunks c JOIN parents p ON c.parent_id=p.id
                              WHERE c.id=?""",
                (cid,),
            ).fetchone()
            if row is None:
                print("未找到新子块", cid)
                continue
            doc = docs[row["doc_id"]]
            if doc["phase"] == "html":
                from preparation.html import pages
                lines = pages.extract(doc, source.read_raw(doc)).lines
            else:
                lines = extract(doc, source.read_raw(doc))
            ref = json.loads(row["locator"])
            original = database.slice_text(lines, ref)
            evidence = None
            if "review_id" in ref:
                from preparation.html import corrections, supplements
                data = supplements.catalog()
                require(data["files"] == info["supplements"], "补充材料版本与快照不一致")
                rule = next(r for r in data["edits"] if r["id"] == ref["review_id"])
                groups = supplements.materialize(doc, lines, rule, data["files"])
                require(ref["source"] == rule["action"] and original == "\n".join(
                    supplements.original(doc, lines, rule)), "原件复核范围不符")
                require(any((ref["position"], row["text"]) in g.parts and row["prefix"].endswith(g.title)
                            and row["text"] in row["body"] for g in groups), "补充材料回查失败")
                action = corrections.reason(rule)
                if ref["source"] in doc.get("supplements", {}):
                    evidence = supplements.FOLDER / doc["supplements"][ref["source"]]["file"]
            elif original != row["text"]:
                action, corrected = review.resolve(decisions, doc, ref, original)
                applied = info["metrics"].get("reviewed_chunks", {})
                require(
                    cid in applied.get(action, []) and corrected == row["text"] == row["body"],
                    "子块与归档原件或人工复核记录不符，请核对程序版本",
                )
            print(f"\n文档 {doc['id']}  父块 {row['pid']}  子块 {cid}  {row['status']}")
            print(doc["url"], source.DATA / doc["raw_path"], doc["selector"] or doc.get("regions"), sep="\n")
            if doc["phase"] == "html":
                line = lines[ref["block_start"] - 1]
                print("正文区域", line.building or doc["selector"])
                if line.table:
                    print(f"本页第 {line.table} 张表，第 {line.row} 行")
            print("子块定位", row["locator"], "父块定位", row["parent_ref"])
            print("\n检索输入\n" + (row["search_text"] or "该条未进入检索视图"))
            print("\n原件回查通过\n" + original)
            if evidence:
                print("补充材料回查通过", evidence, ref["position"])
            if original != row["text"]:
                print(f"\n人工复核（{action}）\n" + row["text"])
            print("\n所属父块\n" + row["prefix"] + "\n" + row["body"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", help="只检查原件范围和抽样页面，不落库")
    mode.add_argument("--inspect", type=int, nargs="+", help="用新子块 ID 回查本轮父块和归档原件")
    parser.add_argument("--dataset", default="v2", help="回查时选用的 datasets 子目录名，默认 v2")
    args = parser.parse_args()
    if args.inspect:
        inspect(args.dataset, args.inspect)
    else:
        build(args.sample)


if __name__ == "__main__":
    main()
