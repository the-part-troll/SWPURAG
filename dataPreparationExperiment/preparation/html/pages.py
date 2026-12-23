"""第三阶段的 DOM 抽取。只读取归档清单指定的正文区域，不运行网页脚本。"""

from dataclasses import dataclass, field
from datetime import date
import re

from swpurag.html import (
    BLOCKS, CONTAINERS, IGNORED, TreeParser, decode_html, elements, find_region, plain_text,
)
from .parser import clean
from .tables import contact, records
from ..source import require


@dataclass(frozen=True)
class Line:
    no: int
    text: str
    role: str = "text"
    building: str = ""
    table: int = 0
    row: int = 0
    issue: str = ""

    @property
    def grid(self):
        return self.role in {"row", "contact", "person"} and self.table > 0


@dataclass
class Page:
    lines: list = field(default_factory=list)
    removed: dict = field(default_factory=dict)
    tables: list = field(default_factory=list)
    images: int = 0
    before_image: set = field(default_factory=set)
    pdf: bool = False
    video: bool = False
    displayed: str = ""
    references: list = field(default_factory=list)


def classes(n):
    return (n.attrs.get("class") or "").split()


def compact(t):
    return re.sub(r"\s+", "", t)


def boilerplate(doc, page):
    """标出页面标题、栏目导航、下载控件和发布元数据。保留正文中的日期和普通超链接。"""
    title = compact(doc["title"].split(" - 西南石油大学图书馆")[0])
    wrapper = doc["selector"] in {
        ".content", ".container3", ".sub-right-con", ".subrt-cont", ".news-text",
        ".list_content", ".list-content",
    }
    title_no = next((b.no for b in page.lines[:14] if compact(b.text) == title), 0)
    for b in page.lines:
        if b.no in page.removed or b.grid:
            continue
        t = compact(b.text)
        if t == title and b.no == title_no and (wrapper or b.no <= 2):
            why = "重复页名"
        elif (b.no <= 2 and re.fullmatch(r"[\u3400-\u9fff]{2,16}〔\d{4}〕\d+号", t)
              or (b.no == len(page.lines) and re.fullmatch(r"\d{4}年\d{1,2}月\d{1,2}日更新", t))):
            page.references.append(b.text)
            why = "文号或更新日期并入前缀"
        elif wrapper and b.no < title_no:
            why = "正文前导航"
        elif re.match(r"^(?:上|下)一(?:条|篇)[：:]|^【关闭】$|^【打印】$|^关闭窗口$", t):
            why = "翻页或窗口控件"
        elif re.match(r"^附件【.*】已下载\d*次$", t):
            why = "附件下载控件"
        elif re.fullmatch(r".{1,35}[（(]签字[)）][：:]?", t):
            why = "空白签字栏"
        elif b.no <= 2 and re.match(r"^作者[：:].{0,50}审核[：:].{0,50}编辑[：:]", t):
            why = "网页发布信息"
        elif re.fullmatch(r"(?:各位读者|校内各单位|各相关导师和研究生|各研究生导师及研究生)[：:]", t):
            why = "称呼"
        elif b.role == "text" and re.fullmatch(r"附[：:]课程设置及培养环节一览表", t) and (
            b.no < len(page.lines) and page.lines[b.no].text.endswith("课程设置及培养环节一览表")
        ):
            why = "重复表名"
        elif (wrapper and b.no <= title_no + 8 and re.match(
                r"^(?:发布日期|发布时间|供稿|来源|编辑|作者|审核|点击|浏览次数|浏览量|更新时间)[：:]", t
        )) or re.match(r"^更新时间[：:]\d{4}年\d{1,2}月\d{1,2}日$", t):
            stamp = re.search(r"(?:发布日期|发布时间|日期)[：:](\d{4})[年./-](\d{1,2})[月./-](\d{1,2})", t)
            if stamp:
                page.displayed = date(*map(int, stamp.groups())).isoformat()
            why = "网页发布信息"
        elif t in {"人才培养方案", "点击下载", "点击进入", "已下载次"} and b.role == "link":
            why = "通用链接"
        else:
            continue
        page.removed[b.no] = why


def extract(doc, raw):
    tree = TreeParser()
    html = decode_html(raw, None)
    tree.feed(html)
    tree.close()
    nodes = list(elements(tree.root))
    page = Page()
    topic, kind = doc["topic"], doc["doc_type"]
    excludes = {item["selector"]: item["contains"] for item in doc.get("exclude_blocks", [])}
    buffer = []

    def emit(text, role="text", table=0, row=0, issue="", reason=""):
        text = clean(text)
        if not text:
            return
        no = len(page.lines) + 1
        page.lines.append(Line(no, text, role, building, table, row, issue))
        if reason:
            page.removed[no] = reason

    def flush():
        # 源码折行只作空白，段落边界来自 DOM 或显式 br。
        text = clean("".join(buffer))
        if topic == "contacts" and text:
            value, role, issue = contact([text])
            emit(value, role, issue=issue)
        else:
            emit(text)
        buffer.clear()

    def visit(n, path):
        if path in excludes:
            flush()
            text = plain_text(n)
            require(excludes.pop(path) in text, f"清单排除标记不匹配 {path}")
            emit(text, reason="采集清单指定排除")
            return
        if n.tag in IGNORED or n.tag in {"button", "video", "audio", "select", "nav", "svg"}:
            return
        if n.tag == "img":
            if page.lines and not clean("".join(buffer)):
                page.before_image.add(len(page.lines))
            return
        if n.tag == "table":
            flush()
            mode, count, data = records(n, topic, kind)
            number = len(page.tables) + 1
            page.tables.append((number, mode, count))
            if data is not None:
                for idx, text, role, issue in data:
                    if role == "row" and kind == "leadership":
                        role = "person"
                    emit(text, role, number, idx, issue, "表头已并入数据行" if role == "columns" else "")
                return
        if kind == "leadership" and "people-item" in classes(n):
            flush()
            emit(" ｜ ".join(plain_text(n).splitlines()), "person")
            return
        if topic == "library":
            if {"sque", "title_span"}.intersection(classes(n)):
                flush()
                emit(plain_text(n), "section")
                return
            if doc["page_type"] == "借阅权限" and n.tag == "p":
                flush()
                # 读者类别标题之后是各自的列表，末尾的外借复印规定独立适用。
                t = clean(plain_text(n))
                emit(t, "standalone" if "。" in t else "section")
                return
        if n.tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            flush()
            emit(plain_text(n), "heading")
            return
        if n.tag == "a" and clean(plain_text(n)) in {"人才培养方案", "点击下载", "点击进入"}:
            flush()
            emit(plain_text(n), "link")
            return
        boundary = n.tag in BLOCKS | CONTAINERS | {"br", "hr", "table", "ol", "ul"}
        if boundary:
            flush()
        for child in n.children:
            if isinstance(child, str):
                buffer.append(child)
            else:
                sub = f"{path} > {child.tag}:nth-of-type({child.index})" if excludes else ""
                visit(child, sub)
        if boundary:
            flush()

    for region in doc["regions"]:
        selector = region["selector"]
        building = region.get("building", "")
        root = find_region(nodes, selector)
        page.images += sum(n.tag == "img" for n in elements(root))
        page.video |= any(
            getattr(child, "tag", "") == "video"
            or (getattr(child, "tag", "") == "script" and child.attrs.get("name") == "_videourl")
            for n in elements(root) for child in n.children
        )
        page.pdf |= any(
            getattr(child, "tag", "") == "script" and "showVsbpdfIframe" in plain_text(child)
            for n in elements(root) for child in n.children
        )
        visit(root, selector)
        flush()
    require(not excludes, f"文档 {doc['id']} 未定位到清单排除段落")
    require(page.lines, f"文档 {doc['id']} 未提取到文字，请核对正文容器")
    boilerplate(doc, page)
    usable = [b for b in page.lines if b.no not in page.removed]
    if len(usable) == 1 and re.fullmatch(r".{0,100}[，,。]见附件[。.]?", usable[0].text):
        page.removed[usable[0].no] = "仅指向附件"
    return page
