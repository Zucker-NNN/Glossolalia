"""Data contracts between providers, generators, storage and UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class GenerationKind(str, Enum):
    ARTICLE = "article"
    SENTENCE = "sentence"
    DIALOGUE = "dialogue"
    EXERCISE = "exercise"
    EXPLAIN = "explain"


KIND_LABELS = {
    GenerationKind.ARTICLE: "短文",
    GenerationKind.SENTENCE: "例句",
    GenerationKind.DIALOGUE: "对话",
    GenerationKind.EXERCISE: "练习",
    GenerationKind.EXPLAIN: "解释/翻译",
}


@dataclass
class ProviderConfig:
    name: str
    base_url: str
    api_key: str
    model: str
    timeout: float = 60.0
    max_retries: int = 1
    temperature: float = 0.7
    max_tokens: int = 0

    def validate(self) -> list[str]:
        problems: list[str] = []
        if not self.base_url.strip():
            problems.append("服务地址不能为空")
        if not self.model.strip():
            problems.append("模型不能为空")
        if self.name == "deepseek" and not self.api_key.strip():
            problems.append("DeepSeek API Key 不能为空")
        if self.timeout <= 0:
            problems.append("超时时间必须大于 0")
        return problems


@dataclass
class ChatMessage:
    role: str
    content: str


@dataclass
class ChatRequest:
    messages: list[ChatMessage]
    model: str
    temperature: float = 0.7
    max_tokens: int = 0
    json_mode: bool = False


@dataclass(frozen=True)
class ConnectionResult:
    ok: bool
    provider: str
    detail: str
    models: list[str] = field(default_factory=list)


@dataclass
class WordInfo:
    word: str
    meaning: str = ""
    phonetic: str = ""
    part_of_speech: str = ""
    examples: list[str] = field(default_factory=list)
    note_id: int = 0
    card_id: int = 0
    deck_id: int = 0
    deck_name: str = ""
    status: str = "new"

    def to_dict(self) -> dict[str, Any]:
        return {
            "word": self.word,
            "meaning": self.meaning,
            "phonetic": self.phonetic,
            "part_of_speech": self.part_of_speech,
            "examples": list(self.examples),
            "note_id": self.note_id,
            "card_id": self.card_id,
            "deck_id": self.deck_id,
            "deck_name": self.deck_name,
            "status": self.status,
        }


@dataclass
class QualityReport:
    ok: bool
    missing_words: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "missing_words": self.missing_words,
            "missing_fields": self.missing_fields,
            "duplicates": self.duplicates,
            "warnings": self.warnings,
            "errors": self.errors,
        }


@dataclass
class GenerationResult:
    generation_id: int
    kind: GenerationKind
    provider: str
    model: str
    words: list[str]
    content: dict[str, Any]
    quality: QualityReport
    cached: bool = False
    duration_ms: int = 0
    raw: str = ""
    created_at: str = ""


@dataclass
class GenerationRecord:
    id: int
    created_at: str
    provider: str
    model: str
    kind: str
    words: list[str]
    content: dict[str, Any]
    quality: dict[str, Any]
    status: str
    error: str = ""
    cached: bool = False
    duration_ms: int = 0
    params: dict[str, Any] = field(default_factory=dict)


# Lightweight schemas used by the quality checker.  They are plain dicts so no
# external schema dependency is required.
ARTICLE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["title", "text", "translation", "used_words"],
    "properties": {
        "title": {"type": "string"},
        "text": {"type": "string"},
        "translation": {"type": "string"},
        "used_words": {"type": "array", "items": {"type": "string"}},
        "explanations": {"type": "object"},
    },
}

SENTENCE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["word", "sentences"],
    "properties": {
        "word": {"type": "string"},
        "sentences": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["en", "zh", "scene"],
                "properties": {
                    "en": {"type": "string"},
                    "zh": {"type": "string"},
                    "scene": {"type": "string"},
                    "note": {"type": "string"},
                },
            },
        },
    },
}

DIALOGUE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["scene", "turns"],
    "properties": {
        "scene": {"type": "string"},
        "turns": {
            "type": "array",
            "minItems": 2,
            "items": {
                "type": "object",
                "required": ["speaker", "en", "zh"],
                "properties": {
                    "speaker": {"type": "string"},
                    "en": {"type": "string"},
                    "zh": {"type": "string"},
                    "words": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
}

EXERCISE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["exercises"],
    "properties": {
        "exercises": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["type", "question", "answer"],
                "properties": {
                    "type": {"type": "string"},
                    "question": {"type": "string"},
                    "options": {"type": "array", "items": {"type": "string"}},
                    "answer": {"type": "string"},
                    "explanation": {"type": "string"},
                    "word": {"type": "string"},
                },
            },
        }
    },
}

EXPLAIN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["word", "translation", "explanation"],
    "properties": {
        "word": {"type": "string"},
        "translation": {"type": "string"},
        "explanation": {"type": "string"},
        "usage_notes": {"type": "string"},
        "examples": {"type": "array", "items": {"type": "string"}},
    },
}
