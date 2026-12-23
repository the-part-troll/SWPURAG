"""只回放已审核的教师主页记录。原件、位置或正文有变化时继续留待复核。"""

import csv
import hashlib
from pathlib import Path

from .source import dump, require

DECISIONS = Path(__file__).with_name("faculty_review.csv")


def load_decisions():
    # 原子块 ID 只供人查对，分块顺序变化或抽样运行时不能靠 ID 匹配。
    decisions = {}
    with DECISIONS.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (int(row["文档ID"]), int(row["规范化行号"]))
            action = row["处理方式"]
            require(key not in decisions, f"复核记录重复 {key}")
            require(action in {"删除", "修正年份", "移除乱码"}, f"复核操作有误 {key}")
            decisions[key] = row["原件及正文指纹"], action
    return decisions


def resolve(decisions, doc, ref, text):
    """返回操作及处理后的正文。空操作表示未匹配，None 正文表示整行删除。"""
    entry = decisions.get((doc["id"], ref["block_start"]))
    if entry is None:
        return "", text
    expected, action = entry
    key = dump([doc["raw_sha256"], ref, text]).encode("utf-8")
    if hashlib.sha256(key).hexdigest() != expected:
        return "", text
    if action == "删除":
        return action, None
    old, new = ("20014", "2014") if action == "修正年份" else ("\ufffd\ufffd", "")
    require(text.count(old) == 1, "复核修订与原文不符")
    return action, text.replace(old, new)
