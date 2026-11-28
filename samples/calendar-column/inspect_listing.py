"""Check the two preselected portal URLs in the archived recommendation list."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
from urllib.parse import urljoin

from swpurag.capture import read_archive
from swpurag.discover import ADMISSIONS, read_json, read_listing, write_json
from swpurag.html import TreeParser, decode_html, elements, plain_text


def inspect(records):
    config = read_json(records / "acquisition.json")
    receipt = read_json(records / "listing.json")
    if receipt.get("error") or receipt["http_status"] != 200 or receipt["final_url"] != config["listing"]["url"]:
        raise ValueError("The archived listing receipt did not succeed at the planned URL")
    try:
        # 仅测试当前标题和布局是否能复用招生栏目解析器，不发起请求。
        read_listing(Path("data"), records / "listing.json",
                     column=replace(ADMISSIONS, url=receipt["url"]))
    except ValueError as error:
        baseline_error = str(error)
    else:
        baseline_error = None

    parser = TreeParser()
    parser.feed(decode_html(read_archive(Path("data"), receipt, "html"), receipt["charset"]))
    parser.close()
    region, = (node for node in elements(parser.root) if node.tag == "ul" and node.attrs.get("class") == "list-ul")
    approved = {sample["url"] for sample in config["articles"]}
    matches = []
    for row in (node for node in elements(region) if node.tag == "li"):
        link, = (node for node in elements(row) if node.tag == "a")
        url = urljoin(receipt["url"], link.attrs["href"])
        if url not in approved:
            continue
        date_tag, = (node for node in elements(row) if node.tag == "span" and node.attrs.get("class") == "fr")
        matches.append(dict(url=url, title=plain_text(link), listed_date=plain_text(date_tag), line=link.line))
    if len(matches) != len(approved) or {row["url"] for row in matches} != approved:
        raise ValueError("A preselected URL was missing or duplicated")
    return dict(listing=receipt["url"], raw_sha256=receipt["raw_sha256"], baseline_parser_error=baseline_error,
                original_list="ul.list-ul > li", matches=matches)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--records", type=Path, default=Path("samples/calendar-column"))
    cli.add_argument("--output", required=True, type=Path)
    args = cli.parse_args()
    report = inspect(args.records)
    write_json(args.output, report)
    print(json.dumps(report, ensure_ascii=False))
