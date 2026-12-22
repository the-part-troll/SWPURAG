"""通用父子分块。字符偏移为 Python 规范化文本的左闭右开区间，长度按含前缀的真实检索输入估算。"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re

from tokenizers import Tokenizer

from .source import digest, require

SOFT = 400
PARENT = 1500
TARGET = 300
TOKEN_SHA = "def76fb086971c7867b829c23a26261e38d9d74e02139253b38aeb9df8b4b50a"


@lru_cache(maxsize=1)
def tokenizer():
    model = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3-Embedding-0.6B"
    for file in model.glob("snapshots/*/tokenizer.json"):
        if digest(file) == TOKEN_SHA:
            tok = Tokenizer.from_file(str(file))
            tok.no_padding()
            tok.no_truncation()
            return tok
    raise FileNotFoundError("未找到基线使用的 Qwen3-Embedding-0.6B 分词器 tokenizer.json")


@lru_cache(maxsize=4096)
def tokens(text):
    return len(tokenizer().encode(text).ids)


@dataclass(frozen=True)
class Segment:
    text: str
    first: int
    last: int
    start: int = 0
    end: int | None = None
    issue: str = ""

    def locator(self):
        ref = {"block_start": self.first, "block_end": self.last}
        if self.start or self.end is not None:
            ref.update(start=self.start, end=self.end)
        return ref


@dataclass
class Parent:
    kind: str
    prefix: str
    children: list[Segment]
    heading: int | None

    @property
    def body(self):
        # 父块保留有序正文。相同原段的长文切片按原样拼回。
        parts = []
        previous = None
        for child in self.children:
            if previous and not (
                previous.first == child.first
                and previous.last == child.last
                and previous.end == child.start
            ):
                parts.append("\n")
            parts.append(child.text)
            previous = child
        return "".join(parts)


def search_text(prefix, text):
    return prefix + "\n" + text if prefix else text


# 不在小数点、拉丁词、课程代码或网址内部设切点。无安全切点时保留整段，转入待核。
BREAKS = (
    re.compile(r"\n|[。！？]|[.!?](?=\s)"),
    re.compile(r"[；;，、]|,(?=\s)|\s+"),
    re.compile(r"(?<=[\u3400-\u9fff])(?=[\u3400-\u9fff])"),
)


def split_long(prefix, s):
    if tokens(search_text(prefix, s.text)) <= SOFT:
        yield s
        return
    text = s.text
    start = 0
    while start < len(text):
        tail = text[start:]
        if tokens(search_text(prefix, tail)) <= SOFT:
            end = len(text)
        else:
            enc = tokenizer().encode(tail, add_special_tokens=False)
            budget = max(1, SOFT - tokens(prefix) - 6)
            cap = enc.offsets[min(len(enc.ids), budget) - 1][1]
            pos = 0
            for pattern in BREAKS:
                # 优先保留完整句子，不向后吞掉下一个字段或引文。
                choices = [m.end() for m in pattern.finditer(tail[: cap + 1]) if m.end() <= cap]
                if choices:
                    pos = max(pos, choices[-1])
                    if pos >= cap * 0.45:
                        break
            if not pos or not tail[:pos].strip():
                yield Segment(tail, s.first, s.last, s.start + start, s.start + len(text), "无安全切点")
                break
            end = start + pos
        if not text[end:].strip():
            end = len(text)
        yield Segment(text[start:end], s.first, s.last, s.start + start, s.start + end, s.issue)
        start = end


def build_parents(kind, prefix, heading, records):
    """不跨栏目拼接。列表记录先保留边界，最后才检查 Token。异常记录隔离成独立父块。"""
    children = []
    size = tokens(prefix)
    for item in records:
        fragments = list(split_long(prefix, item))
        require("".join(c.text for c in fragments) == item.text, "分段丢失文本")
        for child in fragments:
            cost = tokens(child.text) + 1
            if children and (child.issue or size + cost > PARENT):
                yield Parent(kind, prefix, children, heading)
                children = []
                size = tokens(prefix)
            children.append(child)
            size += cost
            if child.issue:
                yield Parent(kind, prefix, children, heading)
                children = []
                size = tokens(prefix)
    if children:
        yield Parent(kind, prefix, children, heading)
