"""全库段落向量使用的文件校验和与有序语料签名。"""

import hashlib
import json


def digest_file(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def corpus_signature(rows):
    digest = hashlib.sha256()
    for row in rows:
        payload = [row[key] for key in ("chunk_id", "raw_sha256", "ordinal", "text")]
        digest.update(json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n")
    return digest.hexdigest()
