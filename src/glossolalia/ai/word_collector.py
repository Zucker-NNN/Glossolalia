"""Collect target words from core notes/cards.

Supports deck/scope selection, exclusions, de-duplication and heterogeneous
note types (fields are matched by name, then by position).  Only read APIs of
``anki.Collection`` are used.
"""

from __future__ import annotations

import logging

from anki.collection import Collection
from glossolalia.ai.schemas import WordInfo
from glossolalia.services.collection_service import CollectionService
from glossolalia.services.vocabulary_service import WordEntry, _build_entry

log = logging.getLogger("glossolalia.ai.words")

SCOPES = ("due", "new", "all", "custom")
MASTERED_INTERVAL_DAYS = 21


class WordCollector:
    def __init__(self, collection: CollectionService) -> None:
        self._collection = collection

    @property
    def col(self) -> Collection:
        return self._collection.col

    def collect(
        self,
        *,
        deck_id: int | None = None,
        scope: str = "due",
        query: str = "",
        limit: int = 20,
        exclude_mastered: bool = True,
        dedupe: bool = True,
    ) -> list[WordInfo]:
        search = self._build_search(deck_id, scope, query)
        try:
            card_ids = list(self.col.find_cards(search))
        except Exception:
            log.warning("invalid search %r, falling back to all cards", search)
            card_ids = list(self.col.find_cards(""))
        words: list[WordInfo] = []
        seen: set[str] = set()
        for card_id in card_ids:
            if len(words) >= max(1, limit):
                break
            try:
                card = self.col.get_card(card_id)
                note = card.note()
                entry = _build_entry(self.col, note)
            except Exception:  # pragma: no cover - stale/malformed data
                continue
            if entry is None or not entry.word:
                continue
            if exclude_mastered and self._is_mastered(entry, card):
                continue
            key = entry.word.casefold().strip()
            if dedupe and key in seen:
                continue
            seen.add(key)
            words.append(self._to_word_info(entry, note.id))
        log.info("collected %s words (scope=%s deck=%s)", len(words), scope, deck_id)
        return words

    # Helpers -----------------------------------------------------------
    @staticmethod
    def _build_search(deck_id: int | None, scope: str, query: str) -> str:
        parts: list[str] = []
        if deck_id:
            try:
                # deck ids are stable; use the numeric form to avoid quoting issues
                parts.append(f"deck:{int(deck_id)}")
            except (TypeError, ValueError):
                pass
        scope_query = {"due": "is:due", "new": "is:new", "all": "", "custom": ""}.get(
            scope, ""
        )
        if scope_query:
            parts.append(scope_query)
        if query.strip():
            parts.append(query.strip())
        return " ".join(parts).strip()

    @staticmethod
    def _is_mastered(entry: WordEntry, card) -> bool:  # noqa: ANN001 - anki Card
        if int(card.type) == 2 and int(card.ivl or 0) >= MASTERED_INTERVAL_DAYS:
            return True
        return entry.status_key == "mastered"

    @staticmethod
    def _to_word_info(entry: WordEntry, note_id: int) -> WordInfo:
        return WordInfo(
            word=entry.word,
            meaning=entry.meaning,
            phonetic=entry.phonetic,
            part_of_speech=entry.pos,
            examples=[entry.example] if entry.example else [],
            note_id=int(note_id),
            card_id=entry.card_id,
            deck_id=entry.deck_id,
            deck_name=entry.deck_name,
            status=entry.status_key,
        )
