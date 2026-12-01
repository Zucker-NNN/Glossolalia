"""Training domain models."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class ExerciseType(str, Enum):
    CHOICE = "choice"
    FILL = "fill"
    TRANSLATION = "translation"
    MATCHING = "matching"
    CONTEXT = "context"
    DIALOGUE = "dialogue"


ALL_TYPES = tuple(ExerciseType)
TYPE_LABELS_ZH = {
    ExerciseType.CHOICE: "单词选择",
    ExerciseType.FILL: "英文填空",
    ExerciseType.TRANSLATION: "中译英",
    ExerciseType.MATCHING: "词义匹配",
    ExerciseType.CONTEXT: "例句理解",
    ExerciseType.DIALOGUE: "对话补全",
}


@dataclass
class Exercise:
    type: ExerciseType
    word: str
    prompt: str
    answers: list[str] = field(default_factory=list)
    options: list[str] = field(default_factory=list)
    explanation: str = ""
    passage: str = ""
    pairs: list[tuple[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "type": self.type.value,
            "word": self.word,
            "prompt": self.prompt,
            "answers": list(self.answers),
            "options": list(self.options),
            "explanation": self.explanation,
            "passage": self.passage,
            "pairs": [list(pair) for pair in self.pairs],
        }


@dataclass
class ExerciseSet:
    exercises: list[Exercise]
    source: str = "local"
    provider: str = ""
    model: str = ""
    warning: str = ""
    words: list[str] = field(default_factory=list)


@dataclass
class Attempt:
    exercise: Exercise
    user_answer: str | list[str]
    correct: bool
    score: float
    feedback: str


@dataclass
class Session:
    source: str
    types: list[str]
    words: list[str]
    total: int
    correct: int = 0
    score: float = 0.0
    duration_ms: int = 0
    provider: str = ""
    model: str = ""
    created_at: str = ""
    id: int = 0
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def percent(self) -> int:
        return int(round(self.score * 100)) if self.total else 0

    def finish(self, duration_ms: int) -> None:
        self.duration_ms = max(0, int(duration_ms))
        self.correct = sum(1 for attempt in self.attempts if attempt.correct)
        total = max(1, self.total)
        self.score = sum(attempt.score for attempt in self.attempts) / total
        self.created_at = datetime.now().isoformat(timespec="seconds")
