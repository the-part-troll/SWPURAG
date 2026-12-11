"""Read a collection manifest and match its archived HTTP receipts by URL."""

from .capture import validate_url
from .discover import read_json


def read_manifest(path, sample_id=None):
    pages = read_json(path)
    if not isinstance(pages, list):
        raise ValueError(f"Expected a list of pages in {path}")
    for page in pages:
        validate_url(page)
    by_id = {page["id"]: page for page in pages}
    if len(by_id) != len(pages) or len({page["url"] for page in pages}) != len(pages):
        raise ValueError(f"Duplicate sample IDs or URLs in {path}")
    if sample_id is None:
        return pages
    if sample_id not in by_id:
        raise ValueError(f"Unknown sample ID {sample_id} in {path}")
    return [by_id[sample_id]]


def pair_captures(pages, path):
    receipts = read_json(path)
    if not isinstance(receipts, list):
        raise ValueError(f"Expected a list of captures in {path}")
    by_url = {receipt["url"]: receipt for receipt in receipts}
    if len(by_url) != len(receipts):
        raise ValueError(f"Duplicate receipt URLs in {path}")
    # 先检查整批收据是否齐全，再开始向目标库写入。
    missing = [page["id"] for page in pages if page["url"] not in by_url]
    if missing:
        raise ValueError(f"Missing receipts in {path}: {', '.join(missing)}")
    return [(page, by_url[page["url"]]) for page in pages]
