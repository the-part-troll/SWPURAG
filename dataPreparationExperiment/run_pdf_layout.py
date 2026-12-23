"""阶段 4.1。离线解析原始 PDF 的版面和逻辑结构，不生成检索块或更新数据库。"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from importlib.metadata import version
import json
from pathlib import Path
import sys
from time import monotonic

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from preparation.pdf_layout.extract import parse_file, read_gz, write_gz, checksum, cache_key
from preparation.pdf_layout.structure import analyze, validate
from preparation.pdf_layout.quality import audit, old_flags, regression
from preparation.pdf_layout.report import export
from preparation.source import DATASETS, HERE, digest, require


BASE = DATASETS / "v2-html-reviewed"
OUTPUT = HERE / "outputs" / "pdf-4.1"
MODULE = HERE / "preparation" / "pdf_layout"
DIAGNOSIS = HERE / "outputs" / "20261221-202200" / "pdf_tables.csv"


def inputs():
    info = json.loads((BASE / "manifest.json").read_text(encoding="utf-8"))
    require(info["status"] == "completed" and info["scope"] == "v2-html", "请先完成 HTML 复核")
    path = BASE / "sources.jsonl"
    require(digest(path) == info["files"][path.name], "原件清单已变更")
    docs = [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()]
    pending = [d for d in docs if d["format"] == "pdf" and d["phase"] == "pending"]
    require(len(pending) == len({d["id"] for d in pending}) == 120, "待解析 PDF 范围变化")
    return pending


def prepare(docs, cache, workers, refresh):
    cache.mkdir(exist_ok=True, parents=True)
    pages = hits = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        # 大文档先排队，多个工作进程仅并行读取互相独立的 PDF。
        jobs = [pool.submit(parse_file, d, cache, refresh)
                for d in sorted(docs, key=lambda d: -d["baseline_chunks"])]
        for n, future in enumerate(as_completed(jobs), 1):
            _, count, hit = future.result()
            pages += count
            hits += hit
            if n % 20 == 0 or n == len(jobs):
                print(f"  原件已核验 {n}/{len(jobs)} 份，共 {pages} 页，复用 {hits} 份版面缓存", flush=True)
    return pages


def sources():
    files = [Path(__file__).resolve(), HERE/"preparation"/"source.py", DIAGNOSIS,
             BASE/"manifest.json", BASE/"sources.jsonl", MODULE/"report.css", *MODULE.glob("*.py")]
    return {p.relative_to(HERE).as_posix():digest(p) for p in sorted(files)}


def run(args):
    start = monotonic()
    started = datetime.now().astimezone()
    frozen = sources()
    docs = inputs()
    cache = OUTPUT / "cache"
    count = prepare(docs, cache, args.workers, args.refresh)
    require(count == 1089, "与本批诊断原件页数不一致")
    print(f"版面提取和校验完成，用时 {monotonic()-start:.1f} 秒", flush=True)
    if args.cache_only:
        return
    records = {}
    for doc in docs:
        data = read_gz(cache / f"{doc['id']}.json.gz")
        require(data["key"] == cache_key(doc) and checksum(data["pages"]) == data["checksum"],
                "缓存版本或内容变化，请重新运行")
        records[doc["id"]] = analyze(doc,data["pages"])
    stats, tables, screens = audit(records)
    tables["cases"] = regression(records)
    tables["baseline"] = old_flags(records)
    print("结构检查通过",dict(stats),flush=True)
    if args.check:
        return
    # 每次完整执行保留独立结果。只有输出全部校验完成才写入 manifest。
    out = OUTPUT / started.strftime("%Y%m%d-%H%M%S")
    out.mkdir()
    print("生成对照页与报告", out, flush=True)
    (out/"parsed").mkdir()
    for i,record in records.items():
        dest = out/f"parsed/{i}.json.gz"
        write_gz(dest,record)
        validate(read_gz(dest))
    export(out,records,stats,tables,screens)
    require(sources() == frozen, "运行期间程序或输入变动")
    manifest = dict(
        scope="pdf-layout-4.1", status="completed", started=started.isoformat(),
        finished=datetime.now().astimezone().isoformat(), seconds=round(monotonic()-start,2),
        python=sys.version.split()[0], dependencies={k:version(k) for k in
                     ["pdfplumber","pdfminer.six","pypdfium2","Pillow"]},
        workers=args.workers, refresh=args.refresh, sources=frozen,
        metrics=stats, checks=len(tables["cases"]), baseline_pages=len(tables["baseline"]),
        raw_sha256={i:d["document"]["raw_sha256"] for i,d in records.items()},
        files={p.relative_to(out).as_posix():digest(p) for p in sorted(out.rglob("*")) if p.is_file()},
    )
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("已完成",out/"report.html",flush=True)


def inspect(doc_id, page, folder):
    if folder:
        root = (OUTPUT/folder).resolve(strict=True)
        require(root.parent==OUTPUT.resolve(), "请传入本阶段的运行目录名")
    else:
        runs = sorted(p.parent for p in OUTPUT.glob("*/manifest.json"))
        require(bool(runs), "尚无完成的解析，请先运行程序")
        root = runs[-1]
    info = json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    name = f"parsed/{doc_id}.json.gz"
    require(info["status"]=="completed" and name in info["files"] and digest(root/name)==info["files"][name],
            "请检查文档 ID 和快照内容")
    record = read_gz(root/name)
    require(1<=page<=len(record["pages"]),"文件页超出范围")
    p = record["pages"][page-1]
    print(record["document"]["title"], p["category"],p["issues"])
    for t in p["tables"]:
        g = record["tables"][t["logical_id"]-1]
        print(g["scope"],g["title"],g["fragments"],t["issues"])
        print(" ｜ ".join(g["columns"]))
        for r in g["rows"]:
            if [r["page"],r["table"]]==[page,t["index"]] or r.get("continued_at",[])[:2]==[page,t["index"]]:
                print(r["row"]," ｜ ".join(r["values"]))
    for b in record["paragraphs"]:
        if any(ref[0]==page for ref in b["refs"]):
            print(b["role"],b["refs"],b["text"])
    print((root/f"viewer/{doc_id}.html").as_uri()+f"#p{page}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--refresh", action="store_true", help="忽略已有缓存，重新分析字符和网格")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cache-only", action="store_true", help="仅提取物理版面")
    mode.add_argument("--check", action="store_true", help="校验缓存和全部结构，不导出报告")
    mode.add_argument("--inspect", type=int, nargs=2, metavar=("DOC_ID","PAGE"), help="回查文档 ID 与文件页")
    parser.add_argument("--run", help="回查指定轮次，默认最新完整结果")
    args = parser.parse_args()
    if args.inspect:
        inspect(*args.inspect,args.run)
    else:
        run(args)


if __name__ == "__main__":
    main()
