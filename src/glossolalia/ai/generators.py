"""Prompt construction and parsing for every generation kind.

One generator = prompt rendering + JSON parsing + the matching quality check.
The service layer only orchestrates transport, cache and history.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from glossolalia.ai import prompts, quality
from glossolalia.services.language import native_name, target_name
from glossolalia.ai.schemas import (
    ChatMessage,
    GenerationKind,
    QualityReport,
    WordInfo,
)


@dataclass
class ParsedContent:
    content: dict[str, Any]
    quality: QualityReport


def _word_dicts(words: list[WordInfo]) -> list[dict[str, str]]:
    return [
        {
            "word": word.word,
            "meaning": word.meaning,
            "part_of_speech": word.part_of_speech,
        }
        for word in words
    ]


def _words_block(words: list[WordInfo]) -> str:
    return prompts.words_block(_word_dicts(words))


def _langs(params: dict[str, Any]) -> dict[str, str]:
    return {
        "TARGET_LANG": target_name(str(params.get("target_language", "en"))),
        "NATIVE_LANG": native_name(str(params.get("native_language", "zh"))),
    }


def build_messages(
    kind: GenerationKind, words: list[WordInfo], params: dict[str, Any]
) -> list[ChatMessage]:
    langs = _langs(params)
    target = langs["TARGET_LANG"]
    if kind == GenerationKind.ARTICLE:
        prompt = prompts.render(
            "article",
            WORDS=_words_block(words),
            DIFFICULTY=params.get("difficulty", "B1"),
            LENGTH=params.get("length", 120),
            TOPIC=params.get("topic", "日常生活"),
            **langs,
        )
        system = (
            f"You write learning materials for learners of {target}. "
            "Output only one valid JSON object."
        )
    elif kind == GenerationKind.SENTENCE:
        prompt = prompts.render(
            "sentence",
            WORDS=_words_block(words),
            DIFFICULTY=params.get("difficulty", "B1"),
            COUNT=params.get("count", 2),
            SCENES=params.get("scenes", "daily,work,academic"),
            EXTRA=params.get("extra", "无"),
            **langs,
        )
        system = (
            f"You write example sentences for learners of {target}. "
            "Output only one valid JSON object."
        )
    elif kind == GenerationKind.DIALOGUE:
        prompt = prompts.render(
            "dialogue",
            WORDS=_words_block(words),
            SCENE=params.get("scene", "日常对话"),
            DIFFICULTY=params.get("difficulty", "B1"),
            TURNS=params.get("turns", 6),
            ROLES=params.get("roles", "A/B"),
            **langs,
        )
        system = (
            f"You write dialogues for learners of {target}. "
            "Output only one valid JSON object."
        )
    elif kind == GenerationKind.EXERCISE:
        prompt = prompts.render(
            "exercise",
            WORDS=_words_block(words),
            DIFFICULTY=params.get("difficulty", "B1"),
            COUNT=params.get("count", 5),
            TYPES=params.get("types", "choice,fill"),
            EXTRA=params.get("extra", "无"),
            **langs,
        )
        system = (
            f"You design exercises for learners of {target}. "
            "Output only one valid JSON object."
        )
    elif kind == GenerationKind.EXPLAIN:
        prompt = prompts.render(
            "explain",
            WORDS=_words_block(words),
            MEANING="; ".join(word.meaning for word in words if word.meaning),
            DIFFICULTY=params.get("difficulty", "B1"),
            **langs,
        )
        system = (
            f"You write dictionary entries for learners of {target}. "
            "Output only one valid JSON object."
        )
    else:  # pragma: no cover - enum guard
        raise ValueError(f"unknown kind: {kind}")
    language_rules = (
        f" LANGUAGE RULES: fields that hold the target-language text (title, text, en, "
        f"question, options) MUST be written in {target}; fields that hold translations "
        f"or explanations (translation, zh, explanation, usage_notes) MUST be written in "
        f"{langs['NATIVE_LANG']}. Never mix two languages in one field. "
        "The JSON key names are fixed; do not rename them."
    )
    return [
        ChatMessage(
            role="system", content=system + language_rules + prompts.JSON_INSTRUCTION
        ),
        ChatMessage(role="user", content=prompt),
    ]


def parse(kind: GenerationKind, raw: str, words: list[WordInfo]) -> ParsedContent:
    data = quality.parse_json_object(raw)
    names = [word.word for word in words]
    if kind == GenerationKind.ARTICLE:
        report = quality.check_article(data, names)
    elif kind == GenerationKind.SENTENCE:
        report = quality.check_sentences(data, names)
    elif kind == GenerationKind.DIALOGUE:
        report = quality.check_dialogue(data, names)
    elif kind == GenerationKind.EXERCISE:
        report = quality.check_exercises(data, names)
    else:
        report = quality.check_explain(data, names)
    return ParsedContent(content=data, quality=report)
