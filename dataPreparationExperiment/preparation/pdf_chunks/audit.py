"""阶段 4.3 的入库、索引和证据核验。不会向原始库或 4.2 结构回写内容。"""

from collections import Counter, defaultdict
import csv
import hashlib
import re

from ..chunking import search_text, tokens, SOFT, PARENT
from ..quality import distribution
from ..source import dump, require
from .model import child_locator, parent_locator, parents
from .text import prepare


def page_text(loc):
    return str(loc["page"]) + (f"–{loc['page_end']}" if "page_end" in loc else "")


def retrieval(db, last_html, expected):
    """按旧快照的序列化方式独立比对全部 HTML 检索输入。"""
    full, html = hashlib.sha256(), hashlib.sha256()
    ready = count = 0
    for row in db.execute("SELECT chunk_id,parent_id,doc_id,search_text FROM retrieval_chunks ORDER BY chunk_id"):
        data = (dump(tuple(row))+"\n").encode()
        full.update(data)
        ready += 1
        if row[0] <= last_html:
            html.update(data)
            count += 1
    require(html.hexdigest() == expected["retrieval_sha256"] and count == expected["ready"],
            "已复核的 HTML 编号、父子关系或检索文本发生变化")
    return dict(ready=ready, html_ready=count, html_retrieval_sha256=html.hexdigest(),
                retrieval_sha256=full.hexdigest())


def old_stats(db, docs):
    versions = {d["version_id"] for d in docs if d["format"] == "pdf"}
    sizes = [n for v, n in db.execute("SELECT version_id,length(trim(text)) FROM chunks") if v in versions]
    require(len(sizes) == sum(d["baseline_chunks"] for d in docs if d["format"] == "pdf"), "旧版计数不符")
    samples = dict(db.execute("SELECT id,text FROM chunks WHERE id IN (27065,27075)"))
    return dict(count=len(sizes), short=sum(n < 20 for n in sizes), examples=samples)


class Audit:
    def __init__(self, db, code_path):
        self.pid = db.execute("SELECT max(id) FROM parents").fetchone()[0]
        self.cid = self.last_html = db.execute("SELECT max(id) FROM chunks").fetchone()[0]
        self.per_doc, self.by_kind, self.totals = [], Counter(), Counter()
        self.children, self.parent_sizes, self.child_sizes = [], [], []
        self.structure, self.rows, self.codes, self.dupes = [], [], [], []
        self.long, self.review = [], []
        with code_path.open(encoding="utf-8-sig", newline="") as stream:
            self.known = {(int(r["文档ID"]), int(r["逻辑表号"]), int(r["文件页"]), int(r["页内表号"]),
                           int(r["表内行号"])): (r["课程号"], r["课程名称"]) for r in csv.DictReader(stream)}

    def save(self, db, d):
        book = prepare(d)
        i = book.did
        cnt = Counter(pages=len(d["pages"]), tables=len(d["tables"]), paragraphs=len(d["paragraphs"]),
                      structural=len(book.structural), excluded_rows=len(book.excluded_rows))
        sources, repeats = defaultdict(list), defaultdict(list)
        chunks, inputs = {}, {}
        for k, p in enumerate(parents(book), 1):
            self.pid += 1
            pl = parent_locator(book, p)
            cnt["parents"] += 1
            self.parent_sizes.append(tokens(search_text(p.prefix, p.body)))
            db.execute("INSERT INTO parents(id,doc_id,ordinal,kind,prefix,body,locator) VALUES(?,?,?,?,?,?,?)",
                       (self.pid, i, k, p.kind, p.prefix, p.body, dump(pl)))
            for j, c in enumerate(p.children, 1):
                self.cid += 1
                cid, u = self.cid, book.units[c.first]
                loc = child_locator(book, c)
                require(1 <= loc["page"] <= loc.get("page_end", loc["page"]) <= cnt["pages"], "超出原件页数")
                full = search_text(p.prefix, c.text)
                if i in (2314, 2319):
                    require("架构图" not in full, "已排除的架构图混入正文")
                if i == 2314:
                    require(not loc["page"] <= 10 <= loc.get("page_end", loc["page"]), "2314 图页仍有子块")
                size = tokens(full)
                require(not re.search(r"[\x00-\x08\x0b-\x1f\ufffd\ue000-\uf8ff]", full),
                        f"{i} 子块 {cid} 含无效字符")
                status = "review" if c.issue else "ready"
                db.execute("INSERT INTO chunks(id,parent_id,ordinal,text,locator,status) VALUES(?,?,?,?,?,?)",
                           (cid, self.pid, j, c.text, dump(loc), status))
                self.by_kind[p.kind] += 1
                self.children.append((i, self.pid, cid, p.kind, page_text(loc), status, size, p.prefix, c.text, dump(loc)))
                cnt[status] += 1
                cnt["cross"] += "page_end" in loc
                cnt["split"] += bool(c.start)
                cnt["short"] += len(c.text.strip(" ")) < 20
                cnt["short_input"] += len(full.strip(" ")) < 20
                cnt["transcribed"] += "transcription" in loc
                cnt["table_chunks"] += "table" in loc
                if c.issue:
                    self.review.append((i, self.pid, cid, page_text(loc), c.issue, c.text))
                else:
                    self.child_sizes.append(size)
                    if len(full) > 480 or size > SOFT:
                        self.long.append((i, self.pid, cid, len(full), size))
                chunks[cid] = c.text
                inputs[cid] = full
                repeats[full].append((cid, page_text(loc)))
                for ref in u.rows:
                    sources[ref].append(cid)
        for full, hits in repeats.items():
            if len(hits) > 1:
                self.dupes.append((i, "、".join(str(n) for n, _ in hits), "、".join(p for _, p in hits), full))
        for n, why in sorted(book.structural.items()):
            b = d["paragraphs"][n-1]
            self.structure.append((i, b["refs"][0][0], "段落", n, why, b["text"]))
        for g in d["tables"]:
            gid = g["id"]
            cnt["cross_tables"] += len({pn for pn, *_ in g["fragments"]}) > 1
            for n, r in enumerate(g["rows"], 1):
                ref = gid, n
                cnt["rows"] += 1
                hits = sources[ref]
                omission = book.excluded_rows.get(ref, "")
                require(bool(hits) != bool(omission), "表格出现无去向行")
                if omission:
                    self.structure.append((i, r["page"], "逻辑表/行", f"{gid}/{n}", omission, dump(r["values"])))
                src = (i, gid, r["page"], r["table"], r["row"])
                ids = "、".join(map(str, hits))
                if src in self.known:
                    number, title = self.known[src]
                    require(any(number in chunks[cid] and title in chunks[cid] for cid in hits),
                            f"同号异名课程丢失 {src}")
                    self.codes.append((*src, number, title, ids))
                if r.get("major"):
                    require(any(r["school"] in inputs[cid] and r["major"] in inputs[cid] for cid in hits),
                            f"招生院系或专业丢失 {src}")
                    cnt["directions"] += 1
                self.rows.append((*src, n, dump(r["continued_at"]) if "continued_at" in r else "",
                                  r.get("sheet_row", ""), g["kind"], ids, omission))
        require(cnt["ready"] > 0, f"文档 {i} 无可用证据")
        require(db.execute("UPDATE documents SET stage='processed' WHERE id=? AND stage='pending' AND format='pdf'",
                           (i,)).rowcount == 1, f"{i} 状态异常")
        self.totals.update(cnt)
        self.per_doc.append((i, book.meta["title"], cnt["pages"], cnt["tables"], cnt["rows"], cnt["excluded_rows"],
                             cnt["paragraphs"], cnt["structural"], cnt["parents"], cnt["ready"], cnt["review"],
                             cnt["cross"], cnt["short"]))

    def finish(self, old):
        require(len(self.known) == len(self.codes) == 12, "同号异名核对次数不符")
        require(self.totals["directions"] == 279, "招生方向数量不符")
        require(self.totals["rows"] == 7771 and self.totals["tables"] == 253, "复核版表格覆盖不符")
        require(self.totals["pages"] == 1089 and len(self.per_doc) == 120, "PDF 覆盖不符")
        return dict(**self.totals, docs=len(self.per_doc), kinds=dict(self.by_kind), review_count=len(self.review),
                    duplicate_groups=len(self.dupes), same_code_rows=len(self.codes), long_inputs=len(self.long),
                    child_tokens=distribution(self.child_sizes, SOFT), parent_tokens=distribution(self.parent_sizes, PARENT),
                    baseline={k: old[k] for k in ("count", "short")})

    def export(self, folder):
        files = [
            ("statistics", "文档ID 标题 原件页数 逻辑表 逻辑行 排除行 复核段落 结构段落 父块 可检索子块 待核子块 跨页子块 正文不足20字", self.per_doc),
            ("pdf_chunks", "文档ID 父块ID 子块ID 类型 文件页 状态 含前缀词元数 检索前缀 子块正文 定位", self.children),
            ("table_rows", "文档ID 逻辑表号 文件页 页内表号 表内行号 逻辑行号 续接位置 工作表行 类型 子块ID 排除原因", self.rows),
            ("same_codes", "文档ID 逻辑表号 文件页 页内表号 表内行号 课程号 课程名称 子块ID", self.codes),
            ("structure", "文档ID 首个文件页 对象 编号 处理原因 内容", self.structure),
            ("duplicates", "文档ID 子块ID 文件页 完全相同的检索输入", self.dupes),
            ("long_inputs", "文档ID 父块ID 子块ID 含前缀字符数 Qwen词元数", self.long),
            ("review", "文档ID 父块ID 子块ID 文件页 原因 正文", self.review),
        ]
        for name, fields, values in files:
            with (folder/f"{name}.csv").open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(fields.split())
                writer.writerows(values)
