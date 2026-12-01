"""从笔记字段里提取「单词 / 音标 / 释义 / 例句」。

胶囊式卡片模板（柯林斯、红宝书）字段又多又杂，但结构上有共性：
第一个字段通常是词，其后是音标，再往后是释义与助记。这里用启发式
提取，**只用于学习页和语境页的可读呈现**，不参与卡片渲染。
"""

from __future__ import annotations

import html as html_lib
import re
from typing import Iterable, Sequence

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_PHONETIC_RE = re.compile(r"^\s*(?:[/\[{].{1,60}?[/\]}]|\[[^\]]{1,40}\])\s*$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?。！？])\s+|<br\s*/?>|[\r\n]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_SOUND_RE = re.compile(r"\[sound:[^\]]*\]", re.I)
_ANKI_RE = re.compile(r"\[anki:[^\]]*\]", re.I)
_MNEMONIC_HINTS = (
    "【记】", "【助记】", "助记", "字源", "词根", "联想", "巧记", "谐音",
    "related:", "synonyms", "反义词", "同义词",
)


def plain(text: str) -> str:
    value = _SOUND_RE.sub(" ", text or "")
    value = _ANKI_RE.sub(" ", value)
    value = _TAG_RE.sub(" ", value)
    return _WS_RE.sub(" ", html_lib.unescape(value)).strip()


def fields_of(values: Sequence[str]) -> list[str]:
    return [plain(value) for value in values]


def word_of(fields: Sequence[str]) -> str:
    for value in fields:
        cleaned = value.strip()
        if cleaned and len(cleaned) <= 40 and not _PHONETIC_RE.match(cleaned):
            return cleaned
    return ""


def phonetic_of(fields: Sequence[str]) -> str:
    for value in fields[1:3]:
        cleaned = value.strip()
        if cleaned and _PHONETIC_RE.match(cleaned):
            return cleaned
    return ""


def meaning_of(fields: Sequence[str]) -> str:
    """第一个「像释义」的字段：不是音标、不是单词本身、通常含中文。"""
    word = word_of(fields)
    for value in fields[1:]:
        cleaned = value.strip()
        if not cleaned or cleaned == word:
            continue
        if _PHONETIC_RE.match(cleaned):
            continue
        if _CJK_RE.search(cleaned) or len(cleaned) > 2:
            return cleaned
    return ""


def examples_of(
    fields: Sequence[str], word: str, limit: int = 2, max_length: int = 240
) -> list[str]:
    """抽出包含目标词的例句（不包含助记/词源类文本）。"""
    if not word:
        return []
    target = word.strip().lower()
    meaning = meaning_of(fields)
    found: list[str] = []
    for value in fields:
        if value == meaning or value == word:
            continue
        lowered = value.lower()
        if any(hint in lowered for hint in _MNEMONIC_HINTS):
            continue
        for sentence in _SENTENCE_SPLIT_RE.split(value):
            cleaned = sentence.strip(" \t;；,，")
            # 中日文句子更短，长度阈值按是否含 CJK 放宽
            min_length = 6 if _CJK_RE.search(cleaned) else 12
            if not cleaned or len(cleaned) < min_length or len(cleaned) > max_length:
                continue
            if target not in cleaned.lower():
                continue
            if _CJK_RE.search(cleaned) and not re.search(r"[A-Za-z]", cleaned):
                # 纯中文句子也可能是译文，保留但排到后面
                pass
            if cleaned not in found:
                found.append(cleaned)
            if len(found) >= limit * 3:
                break
    # 优先含目标词且同时有拉丁字母的句子（真例句）
    found.sort(key=lambda item: (0 if re.search(r"[A-Za-z]", item) else 1))
    return found[:limit]


def highlight(sentence: str, word: str, color: str) -> str:
    """把目标词包成高亮 span（输入按 HTML 转义）。"""
    if not word:
        return html_lib.escape(sentence)
    pattern = re.compile(re.escape(word), re.IGNORECASE)
    parts: list[str] = []
    cursor = 0
    for match in pattern.finditer(sentence):
        parts.append(html_lib.escape(sentence[cursor : match.start()]))
        parts.append(
            f'<span style="color:{color};font-weight:600;">'
            f"{html_lib.escape(match.group(0))}</span>"
        )
        cursor = match.end()
    parts.append(html_lib.escape(sentence[cursor:]))
    return "".join(parts)


def summarize(values: Iterable[str]) -> dict[str, object]:
    """便捷入口：一次拿到学习页需要的全部字段。"""
    fields = fields_of(list(values))
    word = word_of(fields)
    return {
        "word": word,
        "phonetic": phonetic_of(fields),
        "meaning": meaning_of(fields),
        "examples": examples_of(fields, word),
        "fields": fields,
    }
