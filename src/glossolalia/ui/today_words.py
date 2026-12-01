"""「今天接触的单词」选择面板。

训练页和 AI 学习页共用：列出今天（按内核日切）在**学习或复习**里碰过的
单词，勾选后可以只对这几个词出题 / 生成内容。
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from glossolalia.ai.schemas import WordInfo
from glossolalia.config.i18n import tr
from glossolalia.services.vocabulary_service import WordEntry
from glossolalia.ui.widgets import Meta, Overline, card_frame

_MAX_WORDS = 200


def to_word_info(entry: WordEntry) -> WordInfo:
    return WordInfo(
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


class TodayWordsPanel(QWidget):
    """勾选今天接触过的词。没有记录时显示空状态，不报错。"""

    selectionChanged = pyqtSignal(int)

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self._entries: dict[int, WordEntry] = {}

        card = card_frame()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(card)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(Overline(tr("today.title")))
        self.count_label = Meta("")
        header.addWidget(self.count_label)
        header.addStretch(1)
        self.btn_all = QPushButton(tr("today.select_all"))
        self.btn_all.setProperty("role", "quiet")
        self.btn_all.clicked.connect(lambda: self._set_all(True))
        self.btn_none = QPushButton(tr("today.clear"))
        self.btn_none.setProperty("role", "quiet")
        self.btn_none.clicked.connect(lambda: self._set_all(False))
        header.addWidget(self.btn_all)
        header.addWidget(self.btn_none)
        layout.addLayout(header)

        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.list.setMinimumHeight(132)
        self.list.setMaximumHeight(196)
        self.list.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.list)

        self.empty = QLabel(tr("today.empty"))
        self.empty.setObjectName("Muted")
        self.empty.setVisible(False)
        layout.addWidget(self.empty)

        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        previous = set(self.selected_note_ids())
        self.list.blockSignals(True)
        self.list.clear()
        self._entries = {}

        note_ids = self.context.analytics.today_note_ids(limit=_MAX_WORDS)
        for note_id in note_ids:
            try:
                entry = self.context.vocabulary.get_entry(note_id)
            except Exception:  # pragma: no cover - stale note
                continue
            if entry is None or not entry.word:
                continue
            self._entries[note_id] = entry
            label = entry.word
            if entry.meaning:
                meaning = entry.meaning[:28] + ("…" if len(entry.meaning) > 28 else "")
                label = f"{entry.word}　·　{meaning}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, note_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked
                if previous and note_id in previous
                else Qt.CheckState.Unchecked
            )
            self.list.addItem(item)

        has = bool(self._entries)
        self.list.setVisible(has)
        self.empty.setVisible(not has)
        self.btn_all.setEnabled(has)
        self.btn_none.setEnabled(has)
        self.count_label.setText(
            tr("today.count", count=len(self._entries)) if has else ""
        )
        self.list.blockSignals(False)
        self._emit_count()

    def selected_entries(self) -> list[WordEntry]:
        selected: list[WordEntry] = []
        for index in range(self.list.count()):
            item = self.list.item(index)
            if item.checkState() == Qt.CheckState.Checked:
                note_id = int(item.data(Qt.ItemDataRole.UserRole) or 0)
                entry = self._entries.get(note_id)
                if entry is not None:
                    selected.append(entry)
        return selected

    def selected_note_ids(self) -> list[int]:
        return [entry.note_id for entry in self.selected_entries()]

    # ------------------------------------------------------------------
    def _set_all(self, checked: bool) -> None:
        self.list.blockSignals(True)
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for index in range(self.list.count()):
            self.list.item(index).setCheckState(state)
        self.list.blockSignals(False)
        self._emit_count()

    def _on_item_changed(self, _item: QListWidgetItem) -> None:
        self._emit_count()

    def _emit_count(self) -> None:
        self.selectionChanged.emit(len(self.selected_entries()))
