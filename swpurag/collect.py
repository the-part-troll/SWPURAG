"""Collect public HTML columns using a source profile and the existing archive/importer."""

import argparse
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .capture import capture, read_archive, validate_url
from .html import TreeParser, decode_html, elements, extract, plain_text


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for attempt in range(12):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            if attempt == 11:
                raise
            time.sleep(0.1)


def read_tree(data_dir, receipt):
    if receipt.get('error') or receipt.get('http_status') != 200:
        raise ValueError(receipt.get('error') or 'Capture did not succeed')
    body = read_archive(data_dir, receipt, 'html')
    tree = TreeParser()
    tree.feed(decode_html(body, receipt.get('charset')))
    tree.close()
    return body, list(elements(tree.root))


def plan_columns(profile, data_dir, cached=()):
    """Record every discovered article, including exclusions and its listing provenance."""
    receipts = {item['url']: item for item in cached}
    plan = {}
    for column in profile['columns']:
        url = column['url']
        parts = urlsplit(url)
        sample = dict(url=url, host=parts.netloc, path_prefix=parts.path)
        if url not in receipts:
            receipts[url] = capture(sample, data_dir)
            time.sleep(1)
        receipt = receipts[url]
        _, nodes = read_tree(data_dir, receipt)
        for node in nodes:
            if node.tag != 'a' or not node.attrs.get('href'):
                continue
            href = urljoin(url, node.attrs['href'])
            target = urlsplit(href)
            if (target.scheme != 'https' or target.netloc != parts.netloc or target.query
                    or target.fragment or not re.fullmatch(column['article_pattern'], target.path)):
                continue
            title = plain_text(node).strip()
            include = bool(title and re.search(column.get('include', '.'), title))
            include = include and not bool(re.search(column.get('exclude', '(?!)'), title))
            row = dict(url=href, title=title, topic=column['topic'], unit=column['unit'],
                       path_prefix=column['path_prefix'], source_key=column['source_key'],
                       decision='fetch' if include else 'exclude',
                       reason='匹配本轮办事资料范围' if include else '不属于本轮选定事项或为旧版',
                       listing_url=url, listing_raw_sha256=receipt['raw_sha256'], listing_line=node.line)
            plan.setdefault(href, row)
    return list(plan.values()), list(receipts.values())


def acquire(plan, profile, data_dir, output, cached=()):
    """Resume completed captures without repeating requests and admit only usable text bodies."""
    receipt_path = output / 'captures.json'
    receipts = json.loads(receipt_path.read_text(encoding='utf-8')) if receipt_path.exists() else []
    cache = {item['url']: item for item in [*cached, *receipts]}
    pages, issues = [], []
    for row in plan:
        if row['decision'] != 'fetch':
            continue
        sample = {key: row[key] for key in ('url', 'topic', 'unit', 'path_prefix', 'source_key')}
        sample.update(id=row['topic'] + '-' + re.sub(r'\W+', '-', urlsplit(row['url']).path).strip('-'),
                      host=urlsplit(row['url']).netloc, page_type=profile.get('page_type', '公开办事指南与管理文件'),
                      minimum_body_chars=profile.get('minimum_body_chars', 100),
                      date_labels=profile.get('date_labels', {'published_at': '发布日期'}))
        if row.get('directory_category'):
            sample['directory_category'] = row['directory_category']
        validate_url(sample)
        receipt = cache.get(row['url'])
        if receipt is None:
            receipt = capture(sample, data_dir)
            cache[row['url']] = receipt
            time.sleep(1)
        if row['url'] not in {item['url'] for item in receipts}:
            receipts.append(receipt)
            write_json(receipt_path, receipts)
        try:
            body, nodes = read_tree(data_dir, receipt)
            selector = next((selector for selector in profile['body_selectors']
                             if len([node for node in nodes if
                                     (node.attrs.get('id') == selector[1:] if selector[0] == '#'
                                      else selector[1:] in (node.attrs.get('class') or '').split())]) == 1), None)
            if selector is None:
                raise ValueError('No unique configured body region')
            sample['body_selector'] = selector
            published = next((node.attrs.get('content') for node in nodes if node.tag == 'meta'
                              and node.attrs.get('name', '').lower() == 'pubdate'), None)
            if published and re.match(r'\d{4}-\d{2}-\d{2}', published):
                sample['published_at'] = published[:10]
            title, chunks, dates = extract(body, receipt.get('charset'), sample)
            sample.update(dates)
            sample['verified_title'] = title
            sample['extracted_blocks'] = len(chunks)
            sample['discovered_from'] = row['listing_url']
            pages.append(sample)
            print('accepted', row['topic'], len(chunks), title, flush=True)
        except (ValueError, OSError) as error:
            images = []
            if receipt.get('raw_path'):
                _, nodes = read_tree(data_dir, receipt)
                images = [urljoin(row['url'], n.attrs['src']) for n in nodes
                          if n.tag == 'img' and n.attrs.get('src')]
            issues.append(dict(url=row['url'], title=row['title'], reason=str(error), images=images))
            print('excluded', row['title'], str(error), flush=True)
        write_json(output / 'pages.json', pages)
        write_json(output / 'issues.json', issues)
    return pages, issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, default=Path('data'))
    parser.add_argument('--cached', type=Path, help='reuse verified captures from this acquisition')
    parser.add_argument('--offline', action='store_true', help='replay saved plan and captures')
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding='utf-8'))
    cached = json.loads(args.cached.read_text(encoding='utf-8')) if args.cached else []
    args.output.mkdir(parents=True, exist_ok=True)
    if args.offline:
        plan = json.loads((args.output / 'plan.json').read_text(encoding='utf-8'))
        receipts = json.loads((args.output / 'captures.json').read_text(encoding='utf-8'))
        if any(row['decision'] == 'fetch' and row['url'] not in {r['url'] for r in receipts} for row in plan):
            raise ValueError('Offline replay requires a receipt for every selected URL')
        cached = receipts
    else:
        plan, listings = plan_columns(profile, args.data_dir, cached)
        write_json(args.output / 'plan.json', plan)
        write_json(args.output / 'listing-captures.json', listings)
    pages, issues = acquire(plan, profile, args.data_dir, args.output, cached)
    print(json.dumps(dict(documents=len(pages), excluded=len(issues)), ensure_ascii=False))


if __name__ == '__main__':
    main()
