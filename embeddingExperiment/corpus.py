"""冻结一份当前语料，所有模型和维度共用同一套行号。"""

import hashlib
import json
import sqlite3
from collections import defaultdict
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from embeddingExperiment.layout import corpus_folder


def digest_file(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def corpus_signature(rows):
    digest = hashlib.sha256()
    for row in rows:
        if "parent_id" in row.keys():
            # 同阶段 4.3 的 retrieval_sha256，按 chunk_id 逐行验证父子关系及实际检索输入。
            payload = [row[k] for k in ("chunk_id", "parent_id", "doc_id", "text")]
            digest.update(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode() + b"\n")
            continue
        payload = [row[key] for key in ("chunk_id", "raw_sha256", "ordinal", "text")]
        digest.update(json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n")
    return digest.hexdigest()


def read_current_chunks(db_path, limit=None):
    # Store 的普通构造会检查或迁移库。这里以只读连接一次取完快照，随后释放锁。
    uri = db_path.resolve(strict=True).as_uri() + "?mode=ro"
    query = """
        SELECT c.id AS chunk_id, c.version_id, c.ordinal, c.text, c.locator,
               d.url, v.title, v.unit, v.raw_sha256, v.raw_path, v.content_sha256
        FROM documents AS d
        JOIN versions AS v ON v.id = d.current_version_id
        JOIN chunks AS c ON c.version_id = v.id
        ORDER BY c.id
        LIMIT ?
    """
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        return db.execute(query, (-1 if limit is None else limit,)).fetchall()


def read_v2(db_path, limit=None):
    """父子版只取 ready 视图。将带前缀的完整检索输入映射到通用编码字段 text。"""
    db_path = db_path.resolve(strict=True)
    manifest = db_path.with_name("manifest.json")
    info = json.loads(manifest.read_text(encoding="utf-8"))
    if info.get("status") != "completed" or info.get("scope") != "v2-full":
        raise ValueError("需要阶段 4.3 已完成的 v2-full 快照。")
    sha = digest_file(db_path)
    if sha != info["files"].get(db_path.name):
        raise ValueError("完整语料库与阶段 4.3 清单的文件摘要不一致。")
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT r.chunk_id, r.parent_id, r.doc_id, c.ordinal, r.search_text AS text,
                   c.locator, p.kind, d.url, d.title, d.unit, d.raw_sha256, d.raw_path
            FROM retrieval_chunks r
            JOIN chunks c ON c.id=r.chunk_id AND c.parent_id=r.parent_id
            JOIN parents p ON p.id=r.parent_id AND p.doc_id=r.doc_id
            JOIN documents d ON d.id=r.doc_id
            ORDER BY r.chunk_id
        """).fetchall()
    expected = info["metrics"]
    if len(rows) != expected["ready"] or corpus_signature(rows) != expected["retrieval_sha256"]:
        raise ValueError("检索视图条数或摘要不符，停止提交。")
    return rows[:limit], dict(input="retrieval_chunks.search_text", database_sha256=sha,
                             source_manifest_sha256=digest_file(manifest),
                             retrieval_sha256=expected["retrieval_sha256"])


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write_json(path: Path, data: dict):
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


@contextmanager
def lock_snapshot(folder: Path):
    """防止 PyCharm 重复启动同一实验。进程退出时 SQLite 会自动释放文件锁。"""
    folder.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(folder / ".run.lock", timeout=0)) as db:
        try:
            db.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise RuntimeError(f"无法锁定 {folder}，请检查是否已有进程在运行。") from exc
        yield


class Corpus:
    def __init__(self, db: Path, limit: int | None, experiment: Path, *, v2=False):
        if v2:
            self.rows, source = read_v2(db, limit)
        else:
            self.rows, source = read_current_chunks(db, limit), {"input": "chunks.text"}
        if not self.rows:
            raise ValueError("没有可向量化的当前正文块。")
        # 仅合并完全相同的字符串。不同来源的 chunk_id 在结果矩阵中仍各占一行。
        self.groups = defaultdict(list)
        digest = hashlib.sha256()
        for i, row in enumerate(self.rows):
            text = row["text"]
            if not text or not text.strip():
                raise ValueError(f"chunk_id={row['chunk_id']} 的正文为空，请先核对源数据。")
            self.groups[text].append(i)
            digest.update(self.mapping_line(i))

        self.sha = digest.hexdigest()
        self.signature = corpus_signature(self.rows)
        self.experiment = experiment
        self.folder = corpus_folder(experiment, self.sha, limit)
        self.info = {
            **source,
            "database": str(db.resolve()), "limit": limit, "rows": len(self.rows),
            "unique_texts": len(self.groups), "unique_chars": sum(map(len, self.groups)),
            "corpus_sha256": self.signature, "rows_sha256": self.sha,
        }

    def mapping_line(self, i: int) -> bytes:
        record = dict(self.rows[i])
        record["locator"] = json.loads(record["locator"]) if record["locator"] else None
        record["row"] = i
        if "parent_id" in record:
            record["text_sha256"] = hashlib.sha256(record["text"].encode()).hexdigest()
        return (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode()

    def save(self):
        # 另一个进程可能在本次读库期间已建立同一份快照。加锁后重新按签名定位。
        with lock_snapshot(self.experiment):
            self.folder = corpus_folder(self.experiment, self.sha, self.info["limit"], self.folder)
            self._save_mapping()

    def _save_mapping(self):
        path = self.folder / "rows.jsonl"
        self.folder.mkdir(exist_ok=True)
        if path.exists():
            if digest_file(path) != self.sha:
                raise RuntimeError(f"快照行映射与数据库不一致，请检查 {path}，未覆盖原文件。")
        else:
            temp = path.with_suffix(".jsonl.tmp")
            with temp.open("wb") as out:
                out.writelines(self.mapping_line(i) for i in range(len(self.rows)))
            temp.replace(path)
        manifest = self.folder / "corpus.json"
        if not manifest.exists():
            write_json(manifest, {**self.info, "created_at": now()})
        else:
            existing = json.loads(manifest.read_text(encoding="utf-8"))
            if existing["rows_sha256"] != self.sha or any(
                existing.get(k) != self.info.get(k) for k in ("corpus_sha256", "retrieval_sha256", "database_sha256")
            ):
                raise RuntimeError(f"快照校验失败，请检查 {manifest}。")


def cut_position(text: str, limit: int) -> int:
    """优先在后 1/3 的段落或句末断开，没有合适边界时按字符切。"""
    pos = max(text.rfind(ch, limit * 2 // 3, limit) for ch in "\n。！？；.!?;")
    return pos + 1 if pos >= 0 else limit


def fragments(text: str, limit: int, cuts: dict[str, int]):
    """先按模型预切分，再重放接口明确报超长时记录的额外切分。"""
    while text:
        pos = cut_position(text, limit) if len(text) > limit else len(text)
        part, text = text[:pos], text[pos:]
        if part in cuts:
            mid = cuts[part]
            yield from fragments(part[:mid], limit, cuts)
            yield from fragments(part[mid:], limit, cuts)
        elif part.strip():
            yield part


def batches(parts, size: int, char_budget: int):
    batch = []
    chars = 0
    for part in parts:
        if batch and (len(batch) == size or chars + len(part) > char_budget):
            yield batch
            batch, chars = [], 0
        batch.append(part)
        chars += len(part)
    if batch:
        yield batch
