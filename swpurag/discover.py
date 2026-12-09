"""Plan and run one bounded acquisition pass for a notices homepage."""

import argparse
import json
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .capture import capture, read_archive
from .html import ERROR_TITLES, Element, TreeParser, decode_html, elements, find_region, plain_text


YEAR = 2027
CURRENT_MANIFESTS = (
    Path("samples/pages.json"),
    Path("samples/discovery/pages.json"),
    Path("samples/library-discovery/pages.json"),
    Path("samples/school-calendar/pages.json"),
    Path("samples/library-update/pages.json"),
    Path("samples/calendar-column/pages.json"),
    Path("samples/campus-services/academic/pages.json"),
    Path("samples/campus-services/aid/pages.json"),
    Path("samples/scs-faculty/pages.json"),
    Path("samples/scs-selected/pages.json"),
    Path("samples/college-expansion/pages.json"),
    Path("samples/official-contacts/pages.json"),
)
SEPARATED_DATE = r"([0-9]+)\s*[/.]\s*([0-9]+)\s*[/.]\s*([0-9]+)"


@dataclass(frozen=True)
class NoticeColumn:
    url: str
    article_prefix: str
    article_pattern: str
    records: Path
    max_details: int
    title_contains: str
    listing_selector: str
    date_class: str
    date_pattern: str = SEPARATED_DATE
    link_class: str | None = None
    register_only_path: str | None = None

    @property
    def host(self):
        return urlsplit(self.url).netloc

    def sample(self, url, prefix):
        return {"url": url, "host": self.host, "path_prefix": prefix}

    def is_article(self, url):
        value = urlsplit(url)
        return (
            value.scheme == "https" and value.netloc == self.host
            and not value.query and not value.fragment
            and re.fullmatch(self.article_pattern, value.path) is not None
        )


ADMISSIONS = NoticeColumn(
    url="https://www.swpu.edu.cn/gs/zsgz/tzgg.htm",
    article_prefix="/gs/info/1074/",
    article_pattern=r"/gs/info/1074/\d+\.htm",
    records=Path("samples/discovery"),
    max_details=8,
    title_contains="通知公告",
    listing_selector="tr",
    date_class="timestyle200922",
    link_class="c200922",
    register_only_path="/gs/content.jsp",
)
LIBRARY = NoticeColumn(
    url="https://lib.swpu.edu.cn/1849.8080/noticex/index.html",
    article_prefix="/1849.8080/noticex/",
    article_pattern=r"/1849\.8080/noticex/\d{8}\.html",
    records=Path("samples/library-discovery"),
    max_details=4,
    title_contains="通知公告",
    listing_selector="ul#page_ul_1 li",
    date_class="date",
)
SCHOOL_CALENDAR = NoticeColumn(
    url="https://www.swpu.edu.cn/xgb/tjgz/tjyd.htm",
    article_prefix="/info/1312/",
    article_pattern=r"/info/1312/[0-9]+\.htm",
    records=Path("samples/calendar-column"),
    max_details=4,
    title_contains="推荐阅读-学工部",
    listing_selector="ul.list-ul > li",
    date_class="fr",
    date_pattern=r"([0-9]{4})\s*年\s*([0-9]{1,2})\s*月\s*([0-9]{1,2})\s*日",
)
COLUMNS = {"admissions": ADMISSIONS, "library": LIBRARY, "school-calendar": SCHOOL_CALENDAR}
LIBRARY_TARGETS = {
    "20260915.html": "核对 2026 年中秋、国庆闭馆及恢复开放的适用日期与馆舍",
    "20251020.html": "核对 2025 年延时安排，并与已有的 2026 年同名公告按 URL 和实际日期区分",
}
HOLIDAY = r"(?:法定节假日|节假日|元旦节?|春节|清明节?|劳动节|五一(?:劳动节)?|端午节?|中秋节?|国庆节?|寒假|暑假)"
SCHOOL_HOLIDAY_NOTICE = re.compile(
    rf"(?:关于)?(?:西南石油大学|学校)?(?:20[0-9]{{2}}年)?(?:(?:春季|秋季)学期)?"
    rf"{HOLIDAY}(?:[、，,和及与]{1,2}{HOLIDAY})*(?:期间)?"
    r"(?:放假(?:(?:和|及|与)?调休)?(?:安排)?|调休(?:安排)?|安排)(?:的)?通知"
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        dump_json(stream, value)


def dump_json(stream, value):
    json.dump(value, stream, ensure_ascii=False, indent=2)
    stream.write("\n")


def listing_row_fields(nodes, selector):
    # 三类归档只用标签、唯一列表区域及直属/后代行，避免纳入导航和其他分页。
    region, direct, row_tag = selector.partition(" > ")
    if not direct:
        region, _, row_tag = selector.rpartition(" ")
    if region:
        match = re.fullmatch(r"([a-z]+)([.#][a-zA-Z_][a-zA-Z_0-9-]*)", region)
        if match is None:
            raise ValueError(f"Unsupported listing region: {region}")
        tag, region_selector = match.groups()
        container = find_region((node for node in nodes if node.tag == tag), region_selector)
        nodes = container.children if direct else elements(container)
    for row in (node for node in nodes if isinstance(node, Element) and node.tag == row_tag):
        # 直属列表行只取直属字段，外层空行不能把嵌套列表的条目提升到本栏。
        yield [node for node in row.children if isinstance(node, Element)] if direct else list(elements(row))


def listing_rows(body, charset, column=ADMISSIONS):
    tree = TreeParser()
    tree.feed(decode_html(body, charset))
    tree.close()
    nodes = list(elements(tree.root))
    title = next((plain_text(node) for node in nodes if node.tag == "title"), "")
    if column.title_contains not in title or ERROR_TITLES.search(title):
        raise ValueError("Expected a notices listing, got an invalid title")
    rows = []
    seen = set()
    for children in listing_row_fields(nodes, column.listing_selector):
        links = [node for node in children if node.tag == "a"
                 and (column.link_class is None or node.attrs.get("class") == column.link_class)]
        dates = [node for node in children if node.tag == "span" and node.attrs.get("class") == column.date_class]
        if len(links) != 1 or len(dates) != 1:
            continue
        link = links[0]
        url = urljoin(column.url, link.attrs.get("href") or "")
        resolved = urlsplit(url)
        # 招生栏目还登记站内内容页，其地址仍不能通过正文 URL 检查。
        register_link = (
            resolved.scheme == "https" and resolved.netloc == column.host
            and not resolved.fragment and resolved.path == column.register_only_path
        )
        if not (column.is_article(url) or register_link):
            continue
        if url in seen:
            continue
        seen.add(url)
        stamp = re.fullmatch(column.date_pattern, plain_text(dates[0]))
        if stamp is None:
            raise ValueError(f"Invalid listing date at line {dates[0].line}")
        # 列表标注日期可能是转载时间，正文发布日期由对应的正文清单和原件确定。
        listed_on = date(*map(int, stamp.groups())).isoformat()
        rows.append({"title": plain_text(link), "url": url, "listing_date": listed_on, "listing_line": link.line})
    if not rows:
        raise ValueError("The archived listing contained no recognizable dated notices")
    return rows


def classify(row, existing, column=ADMISSIONS):
    if row["url"] in existing:
        return "register", "已有样本原件或其发布页", existing[row["url"]]
    if column == LIBRARY:
        target = LIBRARY_TARGETS.get(urlsplit(row["url"]).path.rsplit("/", 1)[-1])
        if target:
            return "fetch", target, None
        return "register", "非本轮指定的节假日开闭馆或同名延时公告，保留登记", None
    title = row["title"]
    if column == SCHOOL_CALENDAR:
        if SCHOOL_HOLIDAY_NOTICE.fullmatch(re.sub(r"\s+", "", title)):
            return "fetch", "校级放假或调休候选，待核对正文的发布机关、适用对象和生效日期", None
        return "register", "标题不指向校级放假或调休安排，保留登记", None
    year = re.search(r"(20\d{2})年", title)
    if re.search(r"博士|导师|推免|免试|单独考试|专项计划|交叉学科", title):
        return "register", "博士、导师或特定招生类别，不属于本轮普通硕士范围", None
    if year and int(year[1]) < YEAR:
        return "register", "标题年度早于本轮招生年度", None
    if ("硕士研究生招生考试" in title and "网上报名" in title
            and (year and int(year[1]) == YEAR
                 or not year and row["listing_date"][:4] == str(YEAR - 1))):
        return "fetch", "网报流程或解读可能补充既有公告，正文确认发布机关、年份及新增内容后决定入库", None
    return "register", "标题不指向新的普通硕士报考、网报或确认规则", None


def known_pages(manifests):
    existing = {row[key]: row["id"] for manifest in manifests for row in manifest
                for key in ("url", "source_page") if row.get(key)}
    bodies = {row["url"] for manifest in manifests for row in manifest}
    return existing, bodies


def make_plan(rows, manifests, column=ADMISSIONS, *, review=None, new=None, new_reason=None):
    existing, bodies = known_pages(manifests)
    listed = {row["url"] for row in rows}
    if review is not None and (review not in listed or review not in bodies or not column.is_article(review)):
        raise ValueError("Review URL must be an existing body URL on the archived listing")
    if new is not None and (column != LIBRARY or new not in listed or new in existing or not column.is_article(new)):
        raise ValueError("New URL must be an unregistered library article on the archived listing")
    if (new is None) != (new_reason is None) or (new_reason is not None and not new_reason.strip()):
        raise ValueError("Supply --new and a nonempty --new-reason together")
    for row in rows:
        url = row["url"]
        if review and url == review:
            decision, reason, existing_id = "review", "显式复核已入库正文，检查原件和正文是否变化", existing[url]
        elif new and url == new:
            decision, reason, existing_id = "fetch", new_reason.strip(), None
        else:
            decision, reason, existing_id = classify(row, existing, column)
            # 本次核定的复核和新正文清单优先，保留其他通知的发现与登记记录。
            if column == LIBRARY and (review or new) and decision == "fetch":
                decision, reason = "register", "未列入本轮显式选定的更新计划"
        row.update(decision=decision, reason=reason)
        if existing_id:
            row["existing_sample"] = existing_id
    detail_samples(rows, column)
    return rows


def detail_samples(rows, column=ADMISSIONS):
    reviews = [row["url"] for row in rows if row["decision"] == "review"]
    additions = [row["url"] for row in rows if row["decision"] == "fetch"]
    if len(reviews) > 1:
        raise ValueError("The approved list may review at most one existing article")
    if column == LIBRARY and reviews and len(additions) > 1:
        raise ValueError("One library update may add at most one new article")
    selected = reviews + additions
    if len(set(selected)) != len(selected) or len(selected) > column.max_details:
        raise ValueError(f"The approved list must contain at most {column.max_details} distinct detail URLs")
    for url in selected:
        # 不跟随重定向，也不将不在本栏目正文路径中的地址传给采集器。
        if not column.is_article(url):
            raise ValueError("The approved detail URL is outside the notice article path")
    return [column.sample(url, column.article_prefix) for url in selected]


def read_listing(data_dir, record, column=ADMISSIONS):
    receipt = read_json(record)
    if receipt.get("error") or receipt.get("http_status") != 200 or receipt.get("final_url") != column.url:
        raise ValueError("The listing request did not succeed at the declared URL")
    body = read_archive(data_dir, receipt, "html")
    return listing_rows(body, receipt.get("charset"), column)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("listing", "plan", "fetch"))
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--column", choices=COLUMNS, default="admissions")
    parser.add_argument("--records", type=Path, help="record directory; defaults to the selected column's records")
    parser.add_argument("--existing", type=Path, action="append", help="override the current manifests (repeatable)")
    parser.add_argument("--review", action="append", metavar="URL", help="plan an explicit review of an existing article URL")
    parser.add_argument("--new", action="append", metavar="URL", help="plan one new library article from the archived listing")
    parser.add_argument("--new-reason", help="record why the selected new article applies to the library update")
    args = parser.parse_args()
    if args.phase != "plan" and (args.review or args.new or args.new_reason):
        parser.error("--review, --new and --new-reason are plan options")
    if len(args.review or ()) > 1 or len(args.new or ()) > 1:
        parser.error("choose at most one review URL and one new URL")
    column = COLUMNS[args.column]
    records = args.records or column.records
    listing = records / "listing.json"
    plan = records / "plan.json"
    captures = records / "captures.json"
    output = {"listing": listing, "plan": plan, "fetch": captures}[args.phase]
    if output.exists():
        parser.error(f"Record already exists: {output}")
    if args.phase == "listing":
        listing.parent.mkdir(parents=True, exist_ok=True)
        with listing.open("x", encoding="utf-8", newline="\n") as stream:
            dump_json(stream, capture(column.sample(column.url, urlsplit(column.url).path), args.data_dir))
    elif args.phase == "plan":
        rows = read_listing(args.data_dir, listing, column)
        manifests = [read_json(path) for path in (args.existing or CURRENT_MANIFESTS)]
        write_json(plan, make_plan(rows, manifests, column, review=args.review[0] if args.review else None,
                                   new=args.new[0] if args.new else None, new_reason=args.new_reason))
    else:
        rows = read_json(plan)
        samples = detail_samples(rows, column)
        available = {row["url"] for row in read_listing(args.data_dir, listing, column)}
        if any(sample["url"] not in available for sample in samples):
            parser.error("A detail URL is absent from the archived listing")
        existing, bodies = known_pages([read_json(path) for path in (args.existing or CURRENT_MANIFESTS)])
        for row in rows:
            if row["decision"] == "review" and row["url"] not in bodies:
                parser.error("The reviewed URL is not an existing body")
            if row["decision"] == "fetch" and row["url"] in existing:
                parser.error("A new detail URL is already registered; choose an explicit review instead")
        # 先占用收据文件；即使中断，也不会用同一记录路径悄悄重跑请求。
        with captures.open("x", encoding="utf-8", newline="\n") as stream:
            receipts = []
            dump_json(stream, receipts)
            stream.flush()
            for sample in samples:
                if receipts:
                    time.sleep(1)
                receipts.append(capture(sample, args.data_dir))
                stream.seek(0)
                dump_json(stream, receipts)
                stream.truncate()
                stream.flush()
    print(output)


if __name__ == "__main__":
    main()
