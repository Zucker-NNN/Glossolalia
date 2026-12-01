"""Owns the Glossolalia collection and its schema additions.

Only supported ``anki`` APIs are used here: opening a collection, reading and
creating a note type, creating decks.  No direct SQL writes.
"""

from __future__ import annotations

import logging
from pathlib import Path

from anki.collection import Collection
from anki.decks import DeckId
from anki.models import NotetypeId
from glossolalia.data.paths import GlossolaliaPaths

log = logging.getLogger("glossolalia.services.collection")

NOTETYPE_NAME = "Glossolalia 单词"
DEFAULT_DECK_NAME = "我的单词"
WORD_FIELDS = ("Word", "Phonetic", "POS", "Meaning", "Example")

_NOTETYPE_CSS = """
.card {
  font-family: "Noto Sans SC", "Segoe UI", sans-serif;
  font-size: 20px;
  color: #1f2433;
  background: #ffffff;
  padding: 18px 22px;
}
.word { font-size: 30px; font-weight: 700; color: #4f46e5; }
.phonetic { color: #6b7280; margin-top: 6px; }
.pos { color: #0ea5e9; font-style: italic; margin-top: 4px; }
.meaning { margin-top: 12px; }
.example { margin-top: 10px; color: #4b5563; font-size: 17px; }
"""


class CollectionService:
    """Lifecycle wrapper around ``anki.Collection`` for Glossolalia."""

    def __init__(self, paths: GlossolaliaPaths) -> None:
        self._paths = paths
        self._col: Collection | None = None
        self._closed = False

    @property
    def paths(self) -> GlossolaliaPaths:
        return self._paths

    @property
    def col(self) -> Collection:
        if self._col is None:
            raise RuntimeError("Glossolalia collection is not open")
        return self._col

    @property
    def is_open(self) -> bool:
        return self._col is not None

    # Lifecycle ---------------------------------------------------------
    def open(self) -> Collection:
        if self._col is not None:
            return self._col
        self._paths.ensure()
        log.info("opening Glossolalia collection: %s", self._paths.collection_path)
        self._col = Collection(str(self._paths.collection_path))
        self.ensure_schema()
        self._closed = False
        return self._col

    def close(self) -> None:
        if self._col is not None:
            log.info("closing Glossolalia collection")
            self._col.close()
            self._col = None
        self._closed = True

    def reopen(self) -> Collection:
        self.close()
        return self.open()

    # Schema ------------------------------------------------------------
    def ensure_schema(self) -> NotetypeId:
        """Create the Glossolalia note type and default deck if missing."""
        col = self.col
        notetype = col.models.by_name(NOTETYPE_NAME)
        if notetype is None:
            log.info("creating note type %s", NOTETYPE_NAME)
            notetype = col.models.new(NOTETYPE_NAME)
            for name in WORD_FIELDS:
                col.models.add_field(notetype, col.models.new_field(name))
            col.models.set_sort_index(notetype, 0)
            template = col.models.new_template("Glossolalia Card")
            template["qfmt"] = '<div class="word">{{Word}}</div>'
            template["afmt"] = (
                '{{FrontSide}}<hr id="answer">'
                '<div class="phonetic">{{Phonetic}}</div>'
                '<div class="pos">{{POS}}</div>'
                '<div class="meaning">{{Meaning}}</div>'
                '<div class="example">{{Example}}</div>'
            )
            col.models.add_template(notetype, template)
            notetype["css"] = _NOTETYPE_CSS
            col.models.add(notetype)
            notetype = col.models.by_name(NOTETYPE_NAME)
        assert notetype is not None
        self.default_deck_id()  # ensure deck exists
        return NotetypeId(notetype["id"])

    def word_notetype(self) -> dict:
        notetype = self.col.models.by_name(NOTETYPE_NAME)
        if notetype is None:
            self.ensure_schema()
            notetype = self.col.models.by_name(NOTETYPE_NAME)
        assert notetype is not None
        return notetype

    # Decks -------------------------------------------------------------
    def default_deck_id(self) -> DeckId:
        for entry in self.col.decks.all_names_and_ids():
            if entry.name == DEFAULT_DECK_NAME:
                return DeckId(entry.id)
        created = self.col.decks.add_normal_deck_with_name(DEFAULT_DECK_NAME)
        return DeckId(created.id)

    def list_decks(self) -> list[tuple[int, str]]:
        decks = [(int(d.id), d.name) for d in self.col.decks.all_names_and_ids()]
        decks.sort(key=lambda item: item[1].lower())
        return decks

    # 卡组管理 ---------------------------------------------------------
    def deck_card_counts(self) -> dict[int, int]:
        """每个卡组「直接」拥有的卡片数（不含子卡组）。"""
        rows = self.col.db.all("select did, count(*) from cards group by did")
        return {int(did): int(count) for did, count in rows}

    def create_deck(self, name: str) -> int:
        cleaned = name.strip()
        if not cleaned:
            raise ValueError("deck name is empty")
        deck = self.col.decks.add_normal_deck_with_name(cleaned)
        return int(deck.id)

    def rename_deck(self, deck_id: int, name: str) -> None:
        cleaned = name.strip()
        if not cleaned:
            raise ValueError("deck name is empty")
        self.col.decks.rename(DeckId(deck_id), cleaned)

    def deck_cards(self, deck_id: int) -> list[int]:
        name = self.deck_name(deck_id)
        if not name:
            return []
        try:
            return [int(cid) for cid in self.col.find_cards(f'deck:"{name}"')]
        except Exception:  # pragma: no cover - invalid name quoting
            return []

    def delete_deck(self, deck_id: int, move_to: int | None = None) -> int:
        """删除卡组（Anki 语义：连同卡片一起删）。

        ``move_to`` 不为空时，先把该卡组（含子卡组）的卡片移到目标卡组，
        这样复习记录得以保留。返回被删除的卡片数。
        """
        if int(deck_id) == 1:
            raise ValueError("default deck cannot be removed")
        if move_to is not None and int(move_to) == int(deck_id):
            raise ValueError("cannot move into itself")
        cards = self.deck_cards(deck_id)
        if move_to is not None and cards:
            self.col.set_deck(cards, int(move_to))
            cards = []
        changes = self.col.decks.remove([DeckId(deck_id)])
        return int(getattr(changes, "count", 0))

    def deck_name(self, deck_id: int) -> str:
        try:
            return self.col.decks.name(DeckId(deck_id)) or ""
        except Exception:  # pragma: no cover - defensive
            return ""

    # Convenience -------------------------------------------------------
    def collection_file(self) -> Path:
        return self._paths.collection_path

    def media_dir(self) -> Path:
        return self._paths.media_dir

    def backup_folder(self) -> Path:
        return self._paths.backups_dir
