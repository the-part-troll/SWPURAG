-- 一个文件对应一次固定的实验快照。文档 ID 复用采集库 documents.id，块 ID 只在本快照内有效。
PRAGMA foreign_keys=ON;
PRAGMA user_version=2;
CREATE TABLE documents(
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    landing_url TEXT,
    unit TEXT NOT NULL,
    source_key TEXT NOT NULL,
    format TEXT NOT NULL CHECK(format IN ('html','pdf')),
    doc_type TEXT NOT NULL,
    published_at TEXT,
    raw_path TEXT NOT NULL,
    raw_sha256 TEXT NOT NULL CHECK(length(raw_sha256)=64),
    stage TEXT NOT NULL CHECK(stage IN ('pending','processed'))
);
CREATE TABLE parents(
    id INTEGER PRIMARY KEY,
    doc_id INTEGER NOT NULL REFERENCES documents(id),
    ordinal INTEGER NOT NULL CHECK(ordinal>=1),
    kind TEXT NOT NULL,
    prefix TEXT NOT NULL,
    body TEXT NOT NULL CHECK(length(trim(body))>0),
    locator TEXT NOT NULL CHECK(json_valid(locator) AND json_type(locator)='object'),
    UNIQUE(doc_id,ordinal)
);
CREATE TABLE chunks(
    id INTEGER PRIMARY KEY,
    parent_id INTEGER NOT NULL REFERENCES parents(id),
    ordinal INTEGER NOT NULL CHECK(ordinal>=1),
    text TEXT NOT NULL CHECK(length(trim(text))>0),
    locator TEXT NOT NULL CHECK(json_valid(locator) AND json_type(locator)='object'),
    status TEXT NOT NULL CHECK(status IN ('ready','review','excluded')),
    UNIQUE(parent_id,ordinal)
);
-- 只提供可参与初检的子块。向量与 BM25 在相同快照上读取 search_text。
CREATE VIEW retrieval_chunks AS
SELECT c.id AS chunk_id,p.id AS parent_id,p.doc_id,
       CASE WHEN p.prefix='' THEN c.text ELSE p.prefix || char(10) || c.text END AS search_text
FROM chunks c JOIN parents p ON p.id=c.parent_id JOIN documents d ON d.id=p.doc_id
WHERE c.status='ready' AND d.stage='processed';
