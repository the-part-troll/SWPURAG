"""本次诊断只分析已经冻结的首轮语料，所有报告写入独立运行目录。"""
import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pypdfium2 as pdfium

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
DB = DATA / "corpus.sqlite3"
SNAPSHOT = ROOT / "embeddingExperiment/outputs/baseline/20261217-193310-full"
EVALUATION = SNAPSHOT / "evaluation/v1/20261217-213756"
DATASET = ROOT / "embeddingExperiment/evaluation/datasets/v1"
# 文字解读和原件目视抽查绑定这一轮样本，防止旧案例套到下一次分块。
ROWS_SHA = "7be65032da0eb21bfa36150f207275243cc213827473130e484bf3b791069347"
QUESTIONS_SHA = "da0a7fdea03346e14645b00ba25e0c016d8cc75f2a085d8c9e7a4f8b44b481ed"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, header, rows):
    # Excel 直接打开时识别中文，并避免把来自网页的文字当作公式。
    def cell(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows([cell(v) for v in row] for row in rows)


def validate(db):
    """对照云端实际使用的每一行检查正文、定位和顺序，校验题集与实验签名。"""
    info = read(SNAPSHOT / "corpus.json")
    exp = read(EVALUATION / "experiment.json")
    dataset = read(DATASET / "manifest.json")
    check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "SQLite 完整性检查未通过")
    check(not db.execute("PRAGMA foreign_key_check").fetchall(), "存在外键异常")
    check(info["rows_sha256"] == exp["rows_sha256"] == ROWS_SHA, "快照版本与本报告不符")
    check(exp["questions_sha256"] == digest(DATASET / "questions.jsonl") == QUESTIONS_SHA,
          "题集已改变，请更新案例和统计口径")
    sql = """SELECT c.id chunk_id,c.version_id,c.ordinal,c.text,c.locator,
                    d.url,v.title,v.unit,v.raw_sha256,v.raw_path,v.content_sha256
             FROM documents d JOIN versions v ON d.current_version_id=v.id AND v.document_id=d.id
             JOIN chunks c ON c.version_id=v.id ORDER BY c.id"""
    rows = []
    sha, corpus = hashlib.sha256(), hashlib.sha256()
    with (SNAPSHOT / "rows.jsonl").open("rb") as stream:
        for i, (row, line) in enumerate(zip(db.execute(sql), stream, strict=True)):
            sha.update(line)
            payload = [row[k] for k in ("chunk_id", "raw_sha256", "ordinal", "text")]
            corpus.update(json.dumps(payload, ensure_ascii=False).encode() + b"\n")
            check(json.loads(line) == dict(row, row=i, locator=json.loads(row["locator"])),
                  f"数据库与云端行映射在第 {i} 行不同")
            rows.append(row)
    check(sha.hexdigest() == ROWS_SHA and len(rows) == info["rows"] == exp["rows"], "行映射签名或行数不符")
    check(corpus.hexdigest() == info["corpus_sha256"] == dataset["corpus"]["corpus_sha256"]
          == exp["corpus_sha256"], "语料、题集与评测版本不一致")
    return rows


def documents(db):
    sql = """SELECT d.id doc,v.id version,v.title,v.raw_path,v.raw_sha256,s.source_key source
             FROM documents d JOIN versions v ON d.current_version_id=v.id AND v.document_id=d.id
             JOIN sources s ON d.source_id=s.id ORDER BY d.id"""
    docs = {r["version"]: dict(r) for r in db.execute(sql)}
    check(len(docs) == db.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
          "有文档缺失有效当前版本")
    return docs


def verify_originals(docs):
    """分线程并发读取小文件。PDFium 不支持多线程，检查页数时只使用主线程。"""
    def verify(doc):
        path = DATA / doc["raw_path"]
        check(path.parent == DATA / "raw" and path.suffix in (".pdf", ".html"), "原件路径异常")
        try:
            return "通过" if digest(path) == doc["raw_sha256"] else "哈希不符"
        except OSError:
            return "无法读取"

    with ThreadPoolExecutor(max_workers=8) as pool:
        for doc, status in zip(docs.values(), pool.map(verify, docs.values()), strict=True):
            doc["status"] = status
    missing = [d["version"] for d in docs.values() if d["status"] != "通过"]
    check(not missing, f"以下版本的原件未通过校验，停止引用历史目视结论：{missing}")
    for doc in docs.values():
        if doc["raw_path"].endswith(".pdf"):
            with pdfium.PdfDocument(str(DATA / doc["raw_path"])) as pdf:
                doc["pages"] = len(pdf)
