"""第一阶段。旧库只提供当前文件、文档元数据与对照统计，正文一律读原件。"""

import hashlib
import json
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from swpurag.discover import CURRENT_MANIFESTS

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
DATA = ROOT / "data"
DB = DATA / "corpus.sqlite3"
DATASETS = HERE / "datasets"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def read_raw(doc):
    # 不跟随指到原件目录之外的路径。每次读取都校验，防止建库期间换了文件。
    path = (DATA / doc["raw_path"]).resolve(strict=True)
    require(
        path.parent == (DATA / "raw").resolve() and path.suffix in {".pdf", ".html"},
        f"原件路径异常，文档 {doc['id']}",
    )
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == doc["raw_sha256"], f"原件摘要不符，文档 {doc['id']}")
    return raw


def snapshot():
    catalog = {}
    receipts = {}
    # 12 份清单按原回放顺序处理，重复 URL 取最后一份清单中的入口。
    for path in CURRENT_MANIFESTS:
        payload = (ROOT / path).read_bytes()
        receipts[path.as_posix()] = hashlib.sha256(payload).hexdigest()
        for entry in json.loads(payload.decode("utf-8-sig")):
            catalog[entry["url"]] = (path.as_posix(), entry)
    sql = """SELECT d.id, d.url, v.title, v.unit, s.source_key, v.id version_id,
                    v.raw_path, v.raw_sha256, v.published_at, v.topic, v.fetched_at,
                    v.page_type, v.updated_at, v.final_url,
                    (SELECT count(*) FROM chunks WHERE version_id=v.id) baseline_chunks
             FROM documents d
             JOIN versions v ON d.current_version_id=v.id AND v.document_id=d.id
             JOIN sources s ON s.id=d.source_id ORDER BY d.id"""
    with closing(sqlite3.connect(DB.resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        docs = [dict(row) for row in con.execute(sql)]
        require(
            len(docs) == con.execute("SELECT count(*) FROM documents").fetchone()[0], "缺少当前文档版本"
        )
    require({d["url"] for d in docs} == catalog.keys(), "当前网址与归档清单不匹配")
    for d in docs:
        path, sample = catalog[d["url"]]
        fmt = Path(d["raw_path"]).suffix[1:]
        scope = sample.get("college_scope", {})
        topic = d["topic"] or d["source_key"]
        if topic == "faculty":
            require(
                d["title"] == sample["verified_title"]
                and sample["topic"] == topic
                and fmt == "html"
                and sample["body_selector"],
                f"教师标题或选择器不符，文档 {d['id']}",
            )
        d.update(
            format=fmt,
            doc_type=scope.get("kind") or topic,
            landing_url=(
                (scope.get("publication_url") or sample.get("source_page")) if fmt == "pdf" else None
            ),
            selector=sample.get("body_selector"),
            manifest=path,
            entry_id=sample["id"],
            phase="faculty" if topic == "faculty" else "pending",
        )
    # 这一轮以已诊断的基线为控制变量，范围变化时显式核实，避免误用后面的案例。
    counts = Counter((d["format"], d["phase"]) for d in docs)
    require(
        counts == {("html", "faculty"): 2201, ("html", "pending"): 364, ("pdf", "pending"): 120},
        f"文档基线有变动，请核对清单 {counts}",
    )
    with ThreadPoolExecutor(max_workers=8) as workers:
        for _ in workers.map(lambda d: len(read_raw(d)), docs):
            pass
    return docs, receipts


def faculty_samples(docs):
    """每种单位和正文模板选一个页面，再覆盖长列表、教师表格、中英页面等定点案例。"""
    import re

    groups = {}
    for d in docs:
        if d["phase"] == "faculty":
            key = (d["unit"], re.sub(r"\d+", "#", d["selector"]))
            groups.setdefault(key, d["id"])
    return set(groups.values()) | {
        50,
        61,
        70,
        101,
        200,
        202,
        215,
        218,
        226,
        251,
        513,
        588,
        593,
        626,
        856,
        1093,
        1374,
        1670,
        2156,
        2445,
    }
