"""Quality checking for model output.

Model output is never trusted blindly: JSON shape, required fields, target
word coverage, translations and duplicates are verified before the result is
shown or cached.
"""

from __future__ import annotations

import json
import re
from typing import Any

from glossolalia.ai.errors import AiError, AiErrorKind
from glossolalia.ai.schemas import QualityReport

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_WORD_CHARS = re.compile(r"\s+")


def parse_json_object(raw: str) -> dict[str, Any]:
    """Extract and parse a JSON object from a model response."""
    text = (raw or "").strip()
    if not text:
        raise AiError(AiErrorKind.BAD_RESPONSE, "模型返回为空")
    text = _FENCE_RE.sub("", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise AiError(AiErrorKind.BAD_RESPONSE, "未找到 JSON 对象")
    candidate = text[start : end + 1]
    try:
        data = json.loads(candidate)
    except ValueError as error:
        raise AiError(AiErrorKind.BAD_RESPONSE, f"JSON 解析失败: {error}") from error
    if not isinstance(data, dict):
        raise AiError(AiErrorKind.BAD_RESPONSE, "顶层不是 JSON 对象")
    return data


def _word_pattern(word: str) -> re.Pattern[str]:
    word = word.strip()
    # Accept common inflections without pretending to do full lemmatisation.
    if word.lower().endswith("y"):
        stem = re.escape(word[:-1])
        return re.compile(
            rf"(?<![A-Za-z]){stem}(?:y|ies|ied|ying|ily)?(?![A-Za-z])", re.IGNORECASE
        )
    escaped = re.escape(word)
    return re.compile(
        rf"(?<![A-Za-z]){escaped}(?:s|es|ed|d|ing)?(?![A-Za-z])", re.IGNORECASE
    )


def coverage(words: list[str], texts: list[str]) -> list[str]:
    haystack = "\n".join(text for text in texts if text)
    missing: list[str] = []
    for word in words:
        if not word.strip():
            continue
        if not _word_pattern(word).search(haystack):
            missing.append(word)
    return missing


def _cjk_ratio(text: str) -> float:
    relevant = [ch for ch in text if ch.strip()]
    if not relevant:
        return 0.0
    cjk = sum(1 for ch in relevant if "\u4e00" <= ch <= "\u9fff")
    return cjk / len(relevant)


def _english_warning(text: str, field: str) -> str | None:
    if _cjk_ratio(text) > 0.15:
        return f"{field} 含大量中文，可能未按要求用英文生成"
    return None


def _normalise_line(text: str) -> str:
    return _WORD_CHARS.sub(" ", (text or "").strip().lower())


def duplicates(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    repeated: list[str] = []
    for line in lines:
        key = _normalise_line(line)
        if not key:
            continue
        if key in seen:
            repeated.append(line)
        seen.add(key)
    return repeated


def _missing_fields(data: dict[str, Any], required: list[str]) -> list[str]:
    missing = []
    for name in required:
        value = data.get(name)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(name)
    return missing


def check_article(data: dict[str, Any], words: list[str]) -> QualityReport:
    errors: list[str] = []
    warnings: list[str] = []
    missing_fields = _missing_fields(data, ["title", "text", "translation"])
    if not str(data.get("text", "")).strip():
        errors.append("短文正文为空")
    if not str(data.get("translation", "")).strip():
        errors.append("缺少中文翻译")
    missing_words = coverage(words, [str(data.get("text", ""))])
    if missing_words:
        warnings.append("未覆盖目标单词: " + ", ".join(missing_words))
    english_warning = _english_warning(str(data.get("text", "")), "text")
    if english_warning:
        warnings.append(english_warning)
    if (
        str(data.get("translation", "")).strip()
        and _cjk_ratio(str(data.get("translation", ""))) < 0.2
    ):
        warnings.append("translation 不是中文")
    claimed = data.get("used_words")
    if isinstance(claimed, list):
        claimed_missing = [w for w in words if w not in claimed]
        if claimed_missing:
            warnings.append("模型声明的使用列表缺少: " + ", ".join(claimed_missing))
    explanations = data.get("explanations")
    if isinstance(explanations, dict):
        expected = {w.casefold() for w in words}
        extra = [key for key in explanations if key.casefold() not in expected]
        if extra:
            warnings.append("explanations 含非目标词键: " + ", ".join(extra))
    return QualityReport(
        ok=not errors and not missing_fields,
        missing_words=missing_words,
        missing_fields=missing_fields,
        warnings=warnings,
        errors=errors,
    )


def check_sentences(data: dict[str, Any], words: list[str]) -> QualityReport:
    errors: list[str] = []
    warnings: list[str] = []
    sentences = data.get("sentences")
    if not isinstance(sentences, list) or not sentences:
        return QualityReport(ok=False, errors=["例句列表为空"])
    english: list[str] = []
    missing_fields: list[str] = []
    for index, item in enumerate(sentences):
        if not isinstance(item, dict):
            errors.append(f"第 {index + 1} 条例句格式错误")
            continue
        for key in ("en", "zh"):
            if not str(item.get(key, "")).strip():
                missing_fields.append(f"sentences[{index}].{key}")
        english.append(str(item.get("en", "")))
    missing_words = coverage(words, english)
    if missing_words:
        warnings.append("未覆盖目标单词: " + ", ".join(missing_words))
    repeated = duplicates(english)
    if repeated:
        warnings.append(f"存在 {len(repeated)} 条重复例句")
    if any(
        not str(item.get("zh", "")).strip() or _cjk_ratio(str(item.get("zh", ""))) < 0.2
        for item in sentences
        if isinstance(item, dict)
    ):
        warnings.append("部分 zh 翻译不是中文")
    non_english = [line for line in english if _cjk_ratio(line) > 0.15]
    if non_english:
        warnings.append(f"有 {len(non_english)} 条例句不是英文")
    return QualityReport(
        ok=not errors and not missing_fields,
        missing_words=missing_words,
        missing_fields=missing_fields,
        duplicates=repeated,
        warnings=warnings,
        errors=errors,
    )


def check_dialogue(data: dict[str, Any], words: list[str]) -> QualityReport:
    errors: list[str] = []
    warnings: list[str] = []
    turns = data.get("turns")
    if not isinstance(turns, list) or len(turns) < 2:
        return QualityReport(ok=False, errors=["对话轮次不足"])
    english: list[str] = []
    missing_fields: list[str] = []
    for index, turn in enumerate(turns):
        if not isinstance(turn, dict):
            errors.append(f"第 {index + 1} 轮格式错误")
            continue
        for key in ("speaker", "en", "zh"):
            if not str(turn.get(key, "")).strip():
                missing_fields.append(f"turns[{index}].{key}")
        english.append(str(turn.get("en", "")))
    missing_words = coverage(words, english)
    if missing_words:
        warnings.append("未覆盖目标单词: " + ", ".join(missing_words))
    repeated = duplicates(english)
    if repeated:
        warnings.append(f"存在 {len(repeated)} 条重复台词")
    if any(
        not str(turn.get("zh", "")).strip() or _cjk_ratio(str(turn.get("zh", ""))) < 0.2
        for turn in turns
        if isinstance(turn, dict)
    ):
        warnings.append("部分 zh 翻译不是中文")
    non_english = [line for line in english if _cjk_ratio(line) > 0.15]
    if non_english:
        warnings.append(f"有 {len(non_english)} 条台词不是英文")
    return QualityReport(
        ok=not errors and not missing_fields,
        missing_words=missing_words,
        missing_fields=missing_fields,
        duplicates=repeated,
        warnings=warnings,
        errors=errors,
    )


def check_exercises(data: dict[str, Any], words: list[str]) -> QualityReport:
    errors: list[str] = []
    warnings: list[str] = []
    exercises = data.get("exercises")
    if not isinstance(exercises, list) or not exercises:
        return QualityReport(ok=False, errors=["练习题为空"])
    missing_fields: list[str] = []
    allowed_types = {"choice", "fill", "spelling"}
    for index, item in enumerate(exercises):
        if not isinstance(item, dict):
            errors.append(f"第 {index + 1} 题格式错误")
            continue
        exercise_type = str(item.get("type", "")).strip().lower()
        if exercise_type not in allowed_types:
            warnings.append(f"第 {index + 1} 题题型不规范: {exercise_type}")
        for key in ("type", "question", "answer"):
            if not str(item.get(key, "")).strip():
                missing_fields.append(f"exercises[{index}].{key}")
        if item.get("type") == "choice" and len(item.get("options") or []) < 2:
            errors.append(f"第 {index + 1} 题缺少选项")
    return QualityReport(
        ok=not errors and not missing_fields,
        missing_words=[],
        missing_fields=missing_fields,
        warnings=warnings,
        errors=errors,
    )


def check_explain(data: dict[str, Any], words: list[str]) -> QualityReport:
    errors: list[str] = []
    missing_fields = _missing_fields(data, ["word", "translation", "explanation"])
    if not str(data.get("translation", "")).strip():
        errors.append("缺少中文翻译")
    # Explanation/translation are Chinese, so English coverage is not meaningful
    # here; the word itself and its examples are validated elsewhere.
    missing_words: list[str] = []
    warnings: list[str] = []
    return QualityReport(
        ok=not errors and not missing_fields,
        missing_words=missing_words,
        missing_fields=missing_fields,
        warnings=warnings,
        errors=errors,
    )
