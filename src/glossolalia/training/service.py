"""Training orchestration: word selection, generation, grading, persistence."""

from __future__ import annotations

import logging
from typing import Any

from glossolalia.ai.errors import AiError
from glossolalia.ai.schemas import GenerationKind, WordInfo
from glossolalia.ai.word_collector import WordCollector
from glossolalia.analytics.weak import WeakWord
from glossolalia.services.analytics_service import AnalyticsService
from glossolalia.services.collection_service import CollectionService
from glossolalia.services.vocabulary_service import VocabularyService
from glossolalia.training import generator
from glossolalia.training.grading import grade
from glossolalia.training.models import (
    Attempt,
    Exercise,
    ExerciseSet,
    ExerciseType,
    Session,
)
from glossolalia.training.storage import TrainingRepository

log = logging.getLogger("glossolalia.training")


class TrainingService:
    def __init__(
        self,
        db_path,
        collection: CollectionService,
        analytics: AnalyticsService,
        *,
        ai=None,
        vocabulary: VocabularyService | None = None,
    ) -> None:
        self._repo = TrainingRepository(db_path)
        self._collection = collection
        self._analytics = analytics
        self._ai = ai
        self._vocabulary = vocabulary or VocabularyService(collection)
        self._collector = WordCollector(collection)

    # Sources ------------------------------------------------------------
    def weak_words(self, limit: int = 20) -> list[WeakWord]:
        return self._analytics.weak_words(
            limit=limit, practice_stats=self.practice_stats()
        )

    def practice_stats(self, days: int = 30) -> dict[str, tuple[int, int]]:
        return self._repo.practice_stats(days)

    def _words_for(
        self, source: str, deck_id: int | None, count: int
    ) -> list[WordInfo]:
        if source == "weak":
            weak = self.weak_words(limit=max(8, count))
            words: list[WordInfo] = []
            for item in weak:
                entry = self._vocabulary.get_entry(item.note_id)
                if entry is None:
                    continue
                words.append(
                    WordInfo(
                        word=entry.word,
                        meaning=entry.meaning,
                        phonetic=entry.phonetic,
                        part_of_speech=entry.pos,
                        examples=[entry.example] if entry.example else [],
                        note_id=entry.note_id,
                        card_id=entry.card_id,
                        deck_id=entry.deck_id,
                        deck_name=entry.deck_name,
                        status=entry.status_key,
                    )
                )
            return words
        return self._collector.collect(
            deck_id=deck_id,
            scope="all",
            limit=max(8, count),
            exclude_mastered=False,
        )

    # Generation ---------------------------------------------------------
    def start(
        self,
        *,
        source: str = "deck",
        deck_id: int | None = None,
        types: list[ExerciseType] | None = None,
        count: int = 6,
        use_ai: bool = False,
        words: list[WordInfo] | None = None,
    ) -> ExerciseSet:
        types = types or [
            ExerciseType.CHOICE,
            ExerciseType.FILL,
            ExerciseType.TRANSLATION,
        ]
        if words:
            # 用户在「今天接触的单词」面板里手选过，就只对这些词出题
            words = list(words)[: max(1, count)]
        else:
            words = self._words_for(source, deck_id, count)
        if not words:
            return ExerciseSet(
                exercises=[],
                source=source,
                warning="没有可用单词（请先添加单词或选择薄弱词）",
            )
        if use_ai and self._ai is not None:
            try:
                result = self._ai.generate(
                    GenerationKind.EXERCISE,
                    words,
                    {
                        "types": ",".join(kind.value for kind in types),
                        "count": count,
                        "difficulty": "B1",
                    },
                )
                ai_set = generator.from_ai_content(
                    result.content,
                    words,
                    types,
                    provider=result.provider,
                    model=result.model,
                )
                if ai_set.exercises:
                    return ai_set
                log.info("AI exercise set empty, fallback to local")
            except AiError as error:
                log.warning("AI exercise generation failed: %s", error.kind.value)
                ai_set = generator.generate_local(words, types, count)
                ai_set.warning = f"AI 生成失败（{error.user_message}），已改用本地生成"
                return ai_set
        return generator.generate_local(words, types, count)

    # Grading / persistence ---------------------------------------------
    @staticmethod
    def grade(exercise: Exercise, answer: str | list[str]) -> Attempt:
        return grade(exercise, answer)

    def new_session(
        self, exercise_set: ExerciseSet, source: str, types: list[ExerciseType]
    ) -> Session:
        return Session(
            source=source,
            types=[kind.value for kind in types],
            words=exercise_set.words,
            total=len(exercise_set.exercises),
            provider=exercise_set.provider,
            model=exercise_set.model,
        )

    def save(self, session: Session) -> int:
        return self._repo.save_session(session)

    def history(self, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
        return self._repo.history(limit, offset)

    def history_count(self) -> int:
        return self._repo.history_count()

    def clear_history(self) -> None:
        self._repo.clear()

    def close(self) -> None:
        self._repo.close()
