"""语境页：把最近学过的词放回句子里。

数据完全离线：从 revlog 里取出最近学过的卡片，回到笔记字段里找包含
目标词的例句。没有例句时给出明确出口（AI 学习 / 换卡组），不假装有内容。
"""

from __future__ import annotations

from anki.notes import NoteId
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from glossolalia.config.i18n import tr
from glossolalia.services.note_fields import highlight, summarize
from glossolalia.ui.pages.base import BasePage
from glossolalia.ui.theme import palette_for
from glossolalia.ui.widgets import EmptyState, card_frame, hline

_MAX_ROWS = 12
_SCAN = 60


class ContextPage(BasePage):
    title_key = "context.title"
    subtitle_key = "context.subtitle"

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._palette = palette_for(context.settings.theme)
        self._build()

    def _build(self) -> None:
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("Overline")
        self.content.addWidget(self.summary_label)

        self._rows = QVBoxLayout()
        self._rows.setSpacing(0)
        self.content.addLayout(self._rows)

        self.empty = EmptyState(tr("context.empty"))
        self.empty.setVisible(False)
        self.content.addWidget(self.empty)

        hint_card = card_frame()
        hint_layout = QHBoxLayout(hint_card)
        hint_layout.setContentsMargins(24, 18, 24, 18)
        hint_layout.setSpacing(16)
        hint = QLabel(tr("context.empty_hint"))
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        hint_layout.addWidget(hint, 1)
        self.btn_ai = QPushButton(tr("nav.ai"))
        self.btn_ai.clicked.connect(lambda: self.navigate("ai"))
        hint_layout.addWidget(self.btn_ai)
        self._hint_card = hint_card
        self.content.addWidget(hint_card)

        self.content.addStretch(1)

    # Data --------------------------------------------------------------
    def refresh(self) -> None:
        while self._rows.count():
            item = self._rows.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

        activities = self.context.analytics.recent_activity(limit=_SCAN)
        seen: set[int] = set()
        entries: list[dict[str, object]] = []
        for activity in activities:
            if not activity.note_id or activity.note_id in seen:
                continue
            seen.add(activity.note_id)
            try:
                note = self.context.collection.col.get_note(NoteId(activity.note_id))
            except Exception:  # pragma: no cover - stale note
                continue
            summary = summarize(list(note.values()))
            if not summary["examples"]:
                continue
            entries.append(summary)
            if len(entries) >= _MAX_ROWS:
                break

        self.summary_label.setText(
            tr("context.source", count=len(activities))
            + ("　·　" + tr("context.words", count=len(entries)) if entries else "")
        )
        has_any = bool(entries)
        self.empty.setVisible(not has_any)
        self._hint_card.setVisible(not has_any)
        for index, entry in enumerate(entries):
            self._rows.addWidget(self._build_row(entry, index))

    def _clear_layout(self, layout) -> None:  # pragma: no cover - defensive
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _build_row(self, entry: dict[str, object], index: int) -> QWidget:
        card = card_frame()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(10)
        word = QLabel(str(entry["word"]))
        word.setObjectName("Headword")
        head.addWidget(word)
        phonetic = str(entry["phonetic"])
        if phonetic:
            label = QLabel(phonetic)
            label.setObjectName("Phonetic")
            head.addWidget(label)
        head.addStretch(1)
        play = QPushButton("▶")
        play.setProperty("role", "quiet")
        play.setToolTip(tr("vocab.play"))
        play.clicked.connect(lambda _checked=False, data=entry: self._play(data))
        head.addWidget(play)
        layout.addLayout(head)

        meaning = str(entry["meaning"])
        if meaning:
            meaning_label = QLabel(meaning)
            meaning_label.setObjectName("Muted")
            meaning_label.setWordWrap(True)
            layout.addWidget(meaning_label)

        color = self._palette.clay_deep
        for sentence in list(entry["examples"])[:2]:  # type: ignore[arg-type]
            line = QLabel(highlight(str(sentence), str(entry["word"]), color))
            line.setObjectName("Example")
            line.setWordWrap(True)
            line.setTextFormat(Qt.TextFormat.RichText)
            layout.addWidget(line)

        if index:
            self._rows.addWidget(hline())
        return card

    def _play(self, entry: dict[str, object]) -> None:
        self.context.audio.play_for_word(
            str(entry["word"]),
            fields=list(entry["fields"]),  # type: ignore[arg-type]
            allow_tts=self.context.settings.audio_tts_fallback,
        )

    def on_theme_changed(self, theme: str) -> None:
        self._palette = palette_for(theme)
        self.refresh()
