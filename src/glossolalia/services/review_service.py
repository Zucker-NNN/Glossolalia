"""Review flow on top of the core's scheduler.

This module deliberately delegates *all* scheduling decisions to
``col.sched`` (the same v3 scheduler the core reviewer uses).  It never
recomputes intervals, and it never writes card state itself.
"""

from __future__ import annotations

import html as html_lib
import logging
import re
from dataclasses import dataclass, field
from typing import Any, cast

from anki.cards import Card, CardId
from anki.collection import Collection
from anki.decks import DeckId
from glossolalia.services.audio_service import sound_names
from glossolalia.services.collection_service import CollectionService

log = logging.getLogger("glossolalia.services.review")

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _plain(value: str) -> str:
    text = _TAG_RE.sub(" ", value or "")
    return _WS_RE.sub(" ", html_lib.unescape(text)).strip()


@dataclass
class ReviewItem:
    card_id: int
    note_id: int
    deck_id: int
    deck_name: str
    question_html: str
    answer_html: str
    labels: list[str] = field(default_factory=list)
    audio_files: list[str] = field(default_factory=list)
    fields: list[str] = field(default_factory=list)
    word: str = ""


@dataclass(frozen=True)
class ReviewCounts:
    new: int
    learning: int
    review: int

    @property
    def total_pending(self) -> int:
        return self.new + self.learning + self.review


class ReviewService:
    def __init__(self, collection: CollectionService) -> None:
        self._collection = collection
        self._current_card: Card | None = None

    @property
    def col(self) -> Collection:
        return self._collection.col

    def _select(self, deck_id: int | None) -> None:
        if deck_id:
            try:
                self.col.decks.select(DeckId(deck_id))
            except Exception:  # pragma: no cover - stale deck id
                log.warning("could not select deck %s", deck_id)

    def counts(self, deck_id: int | None = None) -> ReviewCounts:
        self._select(deck_id)
        queued = cast(Any, self.col.sched).get_queued_cards(fetch_limit=0)
        return ReviewCounts(
            new=int(queued.new_count),
            learning=int(queued.learning_count),
            review=int(queued.review_count),
        )

    #: 学习 = 新卡 + 学习中；复习 = 复习 + 重学
    MODE_TYPES = {"learn": (0, 1), "review": (2, 3), "mixed": ()}

    def next_item(
        self, deck_id: int | None = None, mode: str = "mixed"
    ) -> ReviewItem | None:
        self._select(deck_id)
        wanted = self.MODE_TYPES.get(mode, ())
        # 队列里同时有新卡/学习中/复习，按 ctype 挑出当前模式要的那张
        queued = cast(Any, self.col.sched).get_queued_cards(fetch_limit=64)
        queued_card = None
        for candidate in queued.cards:
            if not wanted or int(candidate.card.ctype) in wanted:
                queued_card = candidate
                break
        if queued_card is None:
            self._current_card = None
            return None
        # QueuedCards carries protobuf cards; resolve to the pylib Card so the
        # rest of the code (and answerCard) works with the normal wrapper.
        card = self.col.get_card(CardId(queued_card.card.id))
        try:
            labels = list(
                cast(Any, self.col.sched).describe_next_states(queued_card.states)
            )
        except Exception:  # pragma: no cover - defensive
            labels = []
        audio: list[str] = []
        try:
            for tag in card.question_av_tags():
                filename = getattr(tag, "filename", None)
                if filename and str(filename) not in audio:
                    audio.append(str(filename))
        except Exception:  # pragma: no cover - defensive
            pass
        fields: list[str] = []
        try:
            fields = list(card.note().values())
        except Exception:  # pragma: no cover - defensive
            fields = []
        # 有些模板把发音放在不参与渲染的字段里，提出来备用
        for name in sound_names(*fields):
            if name not in audio:
                audio.append(name)
        self._current_card = card
        deck_id = int(card.did)
        try:
            deck_name = self.col.decks.name(DeckId(deck_id)) or ""
        except Exception:  # pragma: no cover
            deck_name = ""
        return ReviewItem(
            card_id=int(card.id),
            note_id=int(card.nid),
            deck_id=deck_id,
            deck_name=deck_name,
            question_html=card.question(),
            answer_html=card.answer(),
            labels=labels,
            audio_files=audio,
            fields=fields,
            word=_plain(fields[0]) if fields else "",
        )

    def answer(self, rating: int) -> None:
        """Record an answer. ``rating`` follows core: 1 Again .. 4 Easy."""
        if rating not in (1, 2, 3, 4):
            raise ValueError(f"invalid rating: {rating}")
        card = self._current_card
        if card is None:
            raise RuntimeError("no current card to answer")
        card.start_timer()
        self.col.sched.answerCard(card, rating)  # type: ignore[arg-type]
        log.info("answered card %s with ease %s", card.id, rating)
        self._current_card = None
