"""Expand explicit day lists while retaining their shared month and optional year."""

import re


_DAY_LIST = re.compile(
    r'(?P<prefix>(?:(?:19|20)\d{2}\s*年\s*)?\d{1,2}\s*月\s*)'
    r'(?P<days>\d{1,2}(?:\s*[日号]?\s*[、，,和及]\s*\d{1,2})+)\s*[日号]'
)


def expand_day_lists(text):
    # 只展开逐项列出的日期；“至”“到”和横线范围仍交原来的区间判断。
    return _DAY_LIST.sub(lambda match: '、'.join(
        match['prefix'] + day + '日' for day in re.findall(r'\d{1,2}', match['days'])), text)
