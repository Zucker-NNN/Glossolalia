"""Vocabulary queries and edits built on the bundled core's supported note/card API.

The UI never touches SQLite directly.  Each entry is derived from a Note plus
its first Card (state, interval, deck), so imported notes are visible too.
"""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass
from typing import Iterable

from anki.collection import Collection
from anki.decks import DeckId
from anki.notes import Note, NoteId
from glossolalia.services.audio_service import sound_names
from glossolalia.services.collection_service import WORD_FIELDS, CollectionService

log = logging.getLogger("glossolalia.services.vocabulary")

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
MAX_SCAN = 3000


@dataclass(frozen=True)
class WordEntry:
    note_id: int
    card_id: int
    word: str
    phonetic: str
    pos: str
    meaning: str
    example: str
    deck_id: int
    deck_name: str
    status_key: str
    mastery: int
    audio: str = ""


def _plain(value: str) -> str:
    text = _TAG_RE.sub(" ", value or "")
    return _WS_RE.sub(" ", html.unescape(text)).strip()


def _field_values(note: Note) -> dict[str, str]:
    names = [field["name"] for field in note.note_type()["flds"]]
    values = note.values()
    mapping = {
        name: values[idx] if idx < len(values) else "" for idx, name in enumerate(names)
    }
    return mapping


def _lookup(mapping: dict[str, str], name: str, fallback: str = "") -> str:
    for key, value in mapping.items():
        if key.casefold() == name.casefold():
            return _plain(value)
    return fallback


def _build_entry(col: Collection, note: Note) -> WordEntry | None:
    cards = note.cards()
    if not cards:
        return None
    card = cards[0]
    mapping = _field_values(note)
    ordered = [_plain(v) for v in note.values()]
    word = _lookup(mapping, "Word") or (ordered[0] if ordered else "")
    meaning = _lookup(mapping, "Meaning") or (ordered[1] if len(ordered) > 1 else "")
    phonetic = _lookup(mapping, "Phonetic")
    pos = _lookup(mapping, "POS")
    example = _lookup(mapping, "Example")
    deck_id = int(card.did)
    try:
        deck_name = col.decks.name(DeckId(deck_id)) or ""
    except Exception:  # pragma: no cover - defensive
        deck_name = ""
    status_key, mastery = _mastery(card)
    sounds = sound_names(*note.values())
    return WordEntry(
        note_id=int(note.id),
        card_id=int(card.id),
        word=word,
        phonetic=phonetic,
        pos=pos,
        meaning=meaning,
        example=example,
        deck_id=deck_id,
        deck_name=deck_name,
        status_key=status_key,
        mastery=mastery,
        audio=sounds[0] if sounds else "",
    )


def _mastery(card) -> tuple[str, int]:
    ctype = int(card.type)
    if ctype == 0:
        return "new", 5
    if ctype in (1, 3):
        return "learning", 30
    interval = int(card.ivl or 0)
    if interval >= 21:
        return "mastered", min(100, 80 + interval // 10)
    return "known", min(79, 40 + interval * 2)


class VocabularyService:
    def __init__(self, collection: CollectionService) -> None:
        self._collection = collection

    @property
    def col(self) -> Collection:
        return self._collection.col

    # Queries -----------------------------------------------------------
    def list_entries(
        self,
        *,
        search: str = "",
        deck_id: int | None = None,
        status: str | None = None,
        sort: str = "newest",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[WordEntry], int]:
        query = search.strip()
        try:
            note_ids: Iterable[int] = self.col.find_notes(query)
        except Exception:
            # Invalid search syntax should not blow up the UI.
            note_ids = self.col.find_notes("")
        ids = list(note_ids)[:MAX_SCAN]
        entries: list[WordEntry] = []
        for nid in ids:
            try:
                note = self.col.get_note(NoteId(nid))
            except Exception:  # pragma: no cover - stale ids
                continue
            entry = _build_entry(self.col, note)
            if entry is None:
                continue
            if deck_id is not None and entry.deck_id != deck_id:
                continue
            if status and entry.status_key != status:
                continue
            entries.append(entry)

        if sort == "word":
            entries.sort(key=lambda e: e.word.casefold())
        elif sort == "mastery":
            entries.sort(key=lambda e: e.mastery, reverse=True)
        else:
            entries.sort(key=lambda e: e.note_id, reverse=True)

        total = len(entries)
        page = max(1, page)
        start = (page - 1) * page_size
        return entries[start : start + page_size], total

    def get_entry(self, note_id: int) -> WordEntry | None:
        note = self.col.get_note(NoteId(note_id))
        return _build_entry(self.col, note)

    # Edits -------------------------------------------------------------
    def add_word(self, fields: dict[str, str], deck_id: int | None = None) -> int:
        col = self.col
        notetype = self._collection.word_notetype()
        note = col.new_note(notetype)
        for name in WORD_FIELDS:
            if name in note:
                note[name] = fields.get(name, "")
        note.tags = list({*note.tags, "glossolalia"})
        target = DeckId(deck_id or self._collection.default_deck_id())
        col.add_note(note, target)
        log.info("added word note %s to deck %s", note.id, target)
        return int(note.id)

    def update_word(self, note_id: int, fields: dict[str, str]) -> None:
        note = self.col.get_note(NoteId(note_id))
        for name in WORD_FIELDS:
            if name in note and name in fields:
                note[name] = fields[name]
        self.col.update_note(note)
        log.info("updated word note %s", note_id)

    def delete_notes(self, note_ids: Iterable[int]) -> int:
        ids = [NoteId(nid) for nid in note_ids]
        if not ids:
            return 0
        changes = self.col.remove_notes(ids)
        log.info("deleted %s word notes", len(ids))
        return int(getattr(changes, "count", len(ids)))

    def field_names(self) -> list[str]:
        return list(WORD_FIELDS)
