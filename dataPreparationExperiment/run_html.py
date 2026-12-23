"""第三阶段。在 PyCharm 直接运行，复用已审核的教师快照，离线清洗其余 HTML。"""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tokenizers
from run_preparation import inspect, new_folder, now, parser_files
from preparation import database, quality, html_quality
from preparation.chunking import SOFT, TARGET, PARENT, TOKEN_SHA
from preparation.html import corrections, pages, sections, supplements
from preparation.source import DATASETS, DB, HERE, ROOT, digest, read_raw, require


REVIEWED_DATASET = "v2-html-reviewed"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def scripts():
    files = parser_files()
    for path in (HERE / "run_html.py", ROOT / "swpurag/contacts.py", supplements.CATALOG):
        files[path.relative_to(ROOT).as_posix()] = digest(path)
    return files


def read_base():
    base = DATASETS / "v2"
    info = load(base / "manifest.json")
    require(info["scope"] == "v2-faculty" and info["status"] == "completed", "请先完成教师主页清洗")
    require(info["tokenizer_sha256"] == TOKEN_SHA, "分词器与教师快照不一致")
    require(info["metrics"]["aggregate"]["review"] == 0, "请先完成教师主页复核")
    require(info["baseline_sha256"] == digest(DB), "旧库与本批原件基线不一致")
    for name, sha in info["files"].items():
        require(Path(name).name == name and sha == digest(base / name), f"教师快照已变化 {name}")
    entries = {}
    for name, sha in info["source_manifests"].items():
        path = ROOT / name
        require(sha == digest(path), f"采集清单已变化 {name}")
        entries[name] = {r["url"]: r for r in load(path)}
    docs = [json.loads(s) for s in (base / "sources.jsonl").read_text(encoding="utf-8").splitlines()]
    pdfs = defaultdict(list)
    for d in docs:
        if d["format"] == "pdf" and d["landing_url"]:
            pdfs[d["landing_url"]].append(d["id"])
    for d in docs:
        if d["format"] != "html" or d["phase"] == "faculty":
            continue
        entry = entries[d["manifest"]][d["url"]]
        require(entry["id"] == d["entry_id"], "采集行与快照未对齐")
        regions = entry.get("body_sections") or [{"selector": d["selector"]}]
        d.update(
            phase="html",
            regions=[dict(selector=r["selector"], building=r.get("scope", {}).get("building", "")) for r in regions],
            exclude_blocks=entry.get("exclude_blocks", []),
            pdf_ids=pdfs[d["url"]],
        )
    require(Counter(d["phase"] for d in docs) == {"faculty": 2201, "html": 364, "pending": 120},
            "文档范围变化，请先核对清单")
    return docs, info


def outcome(doc, page, parents):
    if parents:
        return "已分块"
    if page.pdf:
        return "内嵌PDF已关联" if doc["pdf_ids"] else "内嵌PDF未关联"
    if page.video:
        return "仅视频"
    require("仅指向附件" in page.removed.values(), f"文档 {doc['id']} 无正文且原因不明")
    return "仅附件说明"


def process(db, docs, stats):
    selected = [d for d in docs if d["phase"] == "html"]
    source_only = set()
    stats.update(tables=[], page_info={}, rows=[])
    for n, d in enumerate(selected, 1):
        did = d["id"]
        page = pages.extract(d, read_raw(d))
        parents = sections.prepare(d, page)
        d["html_result"] = outcome(d, page, parents)
        d["displayed_date"] = page.displayed or None
        if not parents:
            source_only.add(did)
        start = stats["allocated"]["child"]
        database.save(db, d, page.lines, page.removed, parents, stats, source_only=not parents)
        require(not parents or stats["per_doc"][did]["ready"], f"文档 {did} 无可检索正文")
        stats["page_info"][did] = (page.images, page.pdf, page.video)
        for number, mode, size in page.tables:
            lines = [b for b in page.lines if b.table == number and b.grid]
            stats["tables"].append((did, number, mode, size, len(lines), sum(bool(b.issue) for b in lines)))
        for p in parents:
            for child in p.children:
                start += 1
                b = page.lines[child.first - 1]
                if b.grid:
                    stats["rows"].append((did, b.table, b.row, b.no, start))
        require(start == stats["allocated"]["child"], "子块回查编号不一致")
        if n % 60 == 0 or n == len(selected):
            print(f"  已处理 {n}/{len(selected)} 页", flush=True)
    return source_only


def build(check=False):
    start, started = monotonic(), now()
    print("1/4  核验教师快照、原始采集清单与旧库", flush=True)
    code = scripts()
    materials = supplements.catalog()["files"]
    base = DATASETS / "v2"
    frozen = digest(base / "manifest.json")
    docs, info = read_base()
    teachers = {d["id"] for d in docs if d["phase"] == "faculty"}
    html = {d["id"] for d in docs if d["format"] == "html"}
    uri = (base / "corpus.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        with closing(sqlite3.connect(uri, uri=True)) as previous:
            previous.backup(db)
        db.execute("PRAGMA foreign_keys=ON")
        database.verify_database(db, teachers)
        stats = quality.new_stats()
        # 教师人工复核留下的 ID 空洞必须保留，不能按记录总数分配新编号。
        for key, table in (("parent", "parents"), ("child", "chunks")):
            stats["allocated"][key] = db.execute(f"SELECT max(id) FROM {table}").fetchone()[0]
        boundary = stats["allocated"]["child"]
        print("2/4  从原件清洗非教师 HTML，保留采集时的范围限制", flush=True)
        empty = process(db, docs, stats)
        print("  核验人工修订、电话续行与本地补充材料", flush=True)
        corrections.apply(db, docs, stats, boundary)
        print("3/4  核对父子块、原件定位、教师快照和真实例证", flush=True)
        database.verify_database(db, html, empty)
        metrics, cases = html_quality.measure(db, docs, stats, boundary, info)
        db.commit()
        require(code == scripts() and frozen == digest(base / "manifest.json"), "程序或教师快照在运行时变化")
        require(materials == supplements.catalog()["files"], "补充材料运行期间变化")
        require(info["files"]["corpus.sqlite3"] == digest(base / "corpus.sqlite3"), "教师库运行期间变化")
        require(info["baseline_sha256"] == digest(DB), "旧库运行期间变化")
        print(json.dumps(metrics["html"], ensure_ascii=False, indent=2))
        if check:
            print("全量检查通过，未生成新文件。")
            return
        print("4/4  写出完整 HTML 实验库、本阶段的复核清单与报告", flush=True)
        out = new_folder(REVIEWED_DATASET)
        with closing(sqlite3.connect(out / "corpus.sqlite3")) as dest:
            db.backup(dest)
            database.verify_database(dest, html, empty)
        html_quality.export(out, docs, stats, metrics, cases)
    manifest = dict(
        scope="v2-html", status="completed", started_at=started, finished_at=now(),
        elapsed_seconds=round(monotonic() - start, 2),
        base_snapshot="v2", base_manifest_sha256=frozen, last_faculty_chunk_id=boundary,
        baseline_database=info["baseline_database"], baseline_sha256=info["baseline_sha256"],
        python=sys.version.split()[0], sqlite=sqlite3.sqlite_version, tokenizers=tokenizers.__version__,
        tokenizer=info["tokenizer"], tokenizer_sha256=TOKEN_SHA,
        limits=dict(target=TARGET, child=SOFT, parent=PARENT),
        source_manifests=info["source_manifests"], parser_files=code, supplements=materials, metrics=metrics,
        files={p.name: digest(p) for p in sorted(out.iterdir()) if p.is_file()},
    )
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("已完成", out / "quality_report.md")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="只在内存中完成全量检查")
    mode.add_argument("--inspect", type=int, nargs="+", help="按子块 ID 或原待审编号查看原文与父块")
    parser.add_argument("--dataset", default=REVIEWED_DATASET, help="默认回查复核版，指定 v2-html 可查看首轮结果")
    args = parser.parse_args()
    if args.inspect:
        inspect(args.dataset, args.inspect)
    else:
        build(args.check)
