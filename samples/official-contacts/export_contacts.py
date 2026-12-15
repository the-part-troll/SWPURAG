"""从已处理数据库导出官网通讯录条目及分组标题。"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from swpurag.collect import write_json
from swpurag.store import Store


def export_contacts(db_path, output):
    records = []
    other_blocks = []
    with Store(db_path, read_only=True) as store:
        for row in store.current_chunks(topic="contacts"):
            scope = row["locator"]["contact_scope"]
            if scope["channels"]:
                record = {key: scope[key] for key in
                          ("unit", "section", "office", "campus", "channels", "value_raw")}
                record["source"] = {key: row[key] for key in
                                    ("url", "version_id", "chunk_id", "raw_path", "raw_sha256",
                                     "fetched_at", "locator")}
                records.append(record)
            else:
                other_blocks.append({
                    "unit": scope["unit"], "text": row["text"],
                    "header": scope["is_header"], "locator": row["locator"],
                })

    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "contacts.json", records)
    write_json(output / "non-contact-blocks.json", other_blocks)
    print(f"已导出 {len(records)} 条联系方式及 {len(other_blocks)} 个其他正文块。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "corpus.sqlite3")
    parser.add_argument("--output", type=Path, required=True, help="两份 JSON 的输出目录")
    args = parser.parse_args()
    export_contacts(args.db, args.output)
