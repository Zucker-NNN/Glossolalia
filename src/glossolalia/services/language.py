"""内容语言：自动探测 + 名称映射。

AI 提示词与练习文案都通过这里拿"目标语言 / 解释语言"，避免把
English + 简体中文写死在模板里。
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Iterable

#: 目标语言代码 → 提示词里使用的名字
LANGUAGE_NAMES = {
    "en": "English",
    "ja": "日本語",
    "ko": "한국어",
    "zh": "简体中文",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "ru": "Русский",
}

#: 解释语言代码 → 名字
NATIVE_NAMES = {"zh": "简体中文", "en": "English"}


def guess_language(text: str) -> str:
    """按字符脚本粗判语言，用于 ``content_language=auto``。"""
    sample = (text or "")[:200]
    if not sample:
        return "en"
    kana = sum(1 for ch in sample if "\u3040" <= ch <= "\u30ff")
    hangul = sum(1 for ch in sample if "\uac00" <= ch <= "\ud7af")
    han = sum(1 for ch in sample if "\u4e00" <= ch <= "\u9fff")
    cyrillic = sum(1 for ch in sample if "\u0400" <= ch <= "\u04ff")
    latin = sum(1 for ch in sample if ch.isascii() and ch.isalpha())
    total = max(1, len(sample))
    if kana / total > 0.05:
        return "ja"
    if hangul / total > 0.2:
        return "ko"
    if cyrillic / total > 0.2:
        return "ru"
    if han / total > 0.3 and latin / total < 0.2:
        return "zh"
    return "en"


_KANA_RE = re.compile(r"[\u3040-\u30ff]")
_JA_HINTS = ("日本語", "日语", "日文", "みんなの")
_KO_HINTS = ("한국", "韩语", "韓国")


def _deck_hint(words: Iterable[object]) -> str:
    """从卡组名推断语言：日语汉字词（如「勉強」）只靠脚本判断会误判成中文。"""
    names: list[str] = []
    for word in words:
        name = getattr(word, "deck_name", "") or ""
        if name:
            names.append(name)
    joined = " ".join(names)
    if not joined:
        return ""
    if _KANA_RE.search(joined) or any(hint in joined for hint in _JA_HINTS):
        return "ja"
    if any(hint in joined for hint in _KO_HINTS):
        return "ko"
    return ""


def _deck_override(settings, words: Iterable[object]) -> str:
    mapping = getattr(settings, "deck_languages", {}) or {}
    for word in words:
        deck_id = getattr(word, "deck_id", 0) or 0
        code = mapping.get(str(deck_id))
        if code:
            return code
    return ""


def resolve_target_language(settings, words: Iterable[object] = ()) -> str:
    """优先级：卡组覆盖 → 全局设置 → 词脚本 → 卡组名 → 兜底 en。"""
    word_list = list(words)
    override = _deck_override(settings, word_list)
    if override:
        return override
    configured = getattr(settings, "content_language", "auto")
    if configured in LANGUAGE_NAMES:
        return configured

    votes: Counter[str] = Counter()
    han_only = 0
    for word in word_list:
        text = getattr(word, "word", "") or ""
        if not text:
            continue
        code = guess_language(text)
        votes[code] += 1
        if code == "zh" and not _KANA_RE.search(text):
            han_only += 1
    if not votes:
        return _deck_hint(word_list) or "en"
    best, _count = votes.most_common(1)[0]
    if best == "zh" and han_only == sum(votes.values()):
        # 全是汉字：可能是日语汉字词，用卡组名再判一次
        hint = _deck_hint(word_list)
        if hint:
            return hint
    return best


def resolve_native_language(settings) -> str:
    native = getattr(settings, "explanation_language", "zh")
    return native if native in NATIVE_NAMES else "zh"


def target_name(code: str) -> str:
    return LANGUAGE_NAMES.get(code, LANGUAGE_NAMES["en"])


def native_name(code: str) -> str:
    return NATIVE_NAMES.get(code, NATIVE_NAMES["zh"])
