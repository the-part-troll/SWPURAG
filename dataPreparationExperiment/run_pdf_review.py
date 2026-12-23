"""阶段 4.2。只读 4.1 和原件，在独立目录重放审核、校验并导出。"""

import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import sys
from time import monotonic

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from preparation.pdf_layout.extract import read_gz, write_gz
from preparation.pdf_layout.quality import audit, group_at, regression
from preparation.pdf_review import annex, report
from preparation.pdf_review.revise import INTRO, GLYPHS, SLANTED, check_record, revise
from preparation.source import HERE, digest, require

BASE = HERE / "outputs" / "pdf-4.1" / "20261223-214900"
OUTPUT = HERE / "outputs" / "pdf-4.2"
MANUAL = HERE / "阶段4.2人工审核.md"


def csv_rows(file):
    with (BASE / file).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def baseline():
    manifest = BASE / "manifest.json"
    require(digest(manifest) == "f141cd03b9590f77cc9390c5cd25f0389bf7305b1c21bbbd3f59501aae700ab3",
            "4.1 基线已变更，不能直接复用本次复核")
    require(digest(MANUAL) == "e7d548d3b3b36db68d24bf0cb509e6c2b90d76d00c5a3f744a7abc43d995e668",
            "人工审核文件有新版本，请同步复核决定和摘要")
    info = json.loads(manifest.read_text(encoding="utf-8"))
    require(info["status"] == "completed" and info["scope"] == "pdf-layout-4.1", "非完整的 4.1 快照")
    for name, sha in info["files"].items():
        require(digest(BASE / name) == sha, f"4.1 文件校验失败 {name}")
    records = {}
    for key, expected in info["raw_sha256"].items():
        d = read_gz(BASE / "parsed" / f"{key}.json.gz")
        require(d["document"]["id"] == int(key) and d["document"]["raw_sha256"] == expected,
                f"文档身份不符 {key}")
        records[int(key)] = d
    require(len(records) == 120 and len(regression(records)) == 20, "4.1 基线验证失败")
    require({i for i, d in records.items() if d["document"]["doc_type"] == "team"} == INTRO.keys(),
            "团队材料范围改变")
    return records, annex.inputs()


def checks(records, codes, stats):
    """跨文件核对。页内所有原行、表行和网格归属由 check_record 逐份验证。"""
    require(stats["页"] == 1089 and stats["文件"] == 120 and stats["表片段"] == 468 and
            stats["逻辑表组"] == 253 and stats["跨页表组"] == 119, "复核结果覆盖范围异常")
    expected = [tuple(row.values()) for row in csv_rows("codes.csv")]
    require(len(expected) == 12 and sorted(expected) == sorted(tuple(map(str, x)) for x in codes),
            "同号异名的原文、行号或课程号发生变化")
    for i in INTRO:
        d = records[i]
        require(not d["tables"] and not any(p["images"] for p in d["pages"])
                and all(not p["order"] for p in d["pages"][1:]) and d["paragraphs"], f"团队截断错误 {i}")
    for i in GLYPHS:
        require(records[i]["paragraphs"][0]["role"] == "方案标题", f"误删方案标题 {i}")
    require(not any(p["images"] for p in records[2503]["pages"])
            and all(any(b["text"].startswith(f"第{n}步") for b in records[2503]["paragraphs"]) for n in "一二三四"),
            "2503 步骤缺失或图片未清空")
    p = records[2319]["pages"][13]
    require(not p["images"] and p["tables"] and "限选" in p["tables"][0]["notes"][0]["text"],
            "2319 的表格、表注或图像处理异常")
    r, = [r for r in group_at(records, 859, 57)["rows"] if r["values"][3] == "9015011020"]
    require(r["values"][-1] == "无损检测大赛" and len(records[859]["pages"][56]["order"]) == 2,
            "无损检测备注归位失败")
    for i, group, count in [(1956, 4, 50), (1957, 4, 50), (1959, 4, 52), (1959, 5, 50)]:
        g = records[i]["tables"][group-1]
        seq = list(map(str, range(1, count+1)))
        if (i, group) == (1959, 5):
            seq[42] = "42"  # 纸面确有两行 42，后一行不是重复记录。
            require([r["values"][3] for r in g["rows"][41:43]] == ["3623011020", "9923017020"],
                    "1959 两个序号 42 未保留")
        require([r["values"][2] for r in g["rows"][:-1]] == seq
                and all(r["values"][4] for r in g["rows"][:-1])
                and g["rows"][-1]["values"][0] in ("合计", "总计"), f"课程行或序号异常 {i}/{group}")
    groups = records[2276]["tables"][1:]
    require([len(g["rows"]) for g in groups] == [15, 5, 42, 46] and
            [len(g["notes"]) for g in groups] == [0, 0, 3, 3], "附表或表注缺失")
    require(groups[2]["rows"][-2]["values"][19:21] == ["12", "12"] and
            groups[3]["rows"][16]["values"][-1] == "三选二", "附表列错位")
    require(all(r["values"][0] and r["values"][1] for r in records[2337]["tables"][0]["rows"]),
            "成果认定存在未接续的类别")
    require(all(e["linked"] for d in records.values() for e in d["table_links"]), "出现新续表断点")
    require(not any(p["issues"] for d in records.values() for p in d["pages"]), "存在未解决的页面")
    require(not records[2314]["pages"][9]["order"] and not records[2314]["pages"][9]["images"]
            and all("课程体系架构图" not in b["text"] for i in (2314, 2319)
                    for b in records[i]["paragraphs"]), "架构图未排除")
    require([r["values"][0].replace(" ", "") for r in records[2481]["tables"][1]["rows"]
             if r["values"][1] == "研究与发展管理"] == ["B级"], "期刊复核结果不一致")


def run(args):
    started = datetime.now().astimezone()
    start = monotonic()
    print("校验阶段 4.1 快照、审核文件和补充附表……", flush=True)
    records, books = baseline()
    source_files = [Path(__file__).resolve(), BASE / "manifest.json", MANUAL, *books.values(),
                    HERE / "preparation" / "source.py",
                    *(HERE / "preparation" / "pdf_layout").glob("*.py"),
                    *(HERE / "preparation" / "pdf_review").glob("*.py")]
    sources = {p.relative_to(HERE).as_posix(): digest(p) for p in sorted(source_files)}
    changes = []
    for i, d in records.items():
        records[i] = revise(d, books, changes)
    stats, data, _ = audit(records)
    checks(records, data["codes"], stats)
    decisions = report.decisions(csv_rows("review.csv"), records)
    metrics = {key: stats[key] for key in ("文件", "页", "表片段", "逻辑表组", "跨页表组", "表格接续", "正文接续", "补线页")}
    metrics.update({"原线索": len(decisions), "已处理": sum(r[-3] != "暂缓" for r in decisions),
                    "待确认": len(report.PENDING), "附件单元格差异": len(changes),
                    "同号异名原行": len(data["codes"]), "重解析表页": sum(map(len, SLANTED.values()))})
    print(json.dumps(metrics, ensure_ascii=False))
    if args.check:
        print("全量检查通过，未写入结果。")
        return
    if args.verify:
        folder = (OUTPUT / args.verify).resolve(strict=True)
        require(folder.parent == OUTPUT.resolve(), "请选择 4.2 结果目录名")
        result = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        require(result["status"] == "completed" and result["sources"] == sources and
                result["metrics"] == metrics, "运行来源或统计已变更")
        for file, sha in result["files"].items():
            require(digest(folder / file) == sha, f"文件变动 {file}")
        for i, d in records.items():
            saved = read_gz(folder / "parsed" / f"{i}.json.gz")
            check_record(saved)
            require(saved == d, f"重放不一致 {i}")
        print("归档校验通过，120 份结构与重新运行逐项一致。")
        return
    folder = OUTPUT / started.strftime("%Y%m%d-%H%M%S")
    (folder / "parsed").mkdir(parents=True)
    for i, d in records.items():
        write_gz(folder / "parsed" / f"{i}.json.gz", d)
    report.export(folder, BASE, records, decisions, changes, metrics)
    files = {p.relative_to(folder).as_posix(): digest(p) for p in sorted(folder.rglob("*")) if p.is_file()}
    result = dict(scope="pdf-review-4.2", revision="confirmed", status="completed", started=started.isoformat(),
                  finished=datetime.now().astimezone().isoformat(), seconds=round(monotonic()-start, 2),
                  python=sys.version.split()[0], base=BASE.relative_to(HERE).as_posix(),
                  sources=sources, metrics=metrics, files=files)
    (folder / "manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(folder / "report.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="仅完整重放和检查，不导出")
    mode.add_argument("--verify", metavar="年月日-时分秒", help="校验指定输出，并与重放结果逐份比较")
    run(parser.parse_args())
