"""Vocabulary page: search, filter, paginate, add/edit/delete words."""

from __future__ import annotations

import math

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from glossolalia.config.i18n import tr
from glossolalia.services.vocabulary_service import WordEntry
from glossolalia.ui.pages.base import BasePage

STATUS_LABELS = {
    "new": "vocab.new",
    "learning": "vocab.learning",
    "known": "vocab.known",
    "mastered": "vocab.mastered",
}


class WordDialog(QDialog):
    """Add/edit dialog for the Glossolalia note type fields."""

    def __init__(
        self,
        title: str,
        decks: list[tuple[int, str]],
        values: dict[str, str] | None = None,
        deck_id: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self._fields: dict[str, QWidget] = {}
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)
        values = values or {}
        for name, label_key, multiline in (
            ("Word", "vocab.word", False),
            ("Phonetic", "vocab.phonetic", False),
            ("POS", "vocab.pos", False),
            ("Meaning", "vocab.meaning", True),
            ("Example", "vocab.example", True),
        ):
            widget: QWidget
            if multiline:
                widget = QPlainTextEdit()
                widget.setPlainText(values.get(name, ""))
                widget.setFixedHeight(64)
            else:
                widget = QLineEdit(values.get(name, ""))
            self._fields[name] = widget
            form.addRow(tr(label_key), widget)
        self.deck_combo = QComboBox()
        for did, name in decks:
            self.deck_combo.addItem(name, did)
        if deck_id is not None:
            index = self.deck_combo.findData(deck_id)
            if index >= 0:
                self.deck_combo.setCurrentIndex(index)
        form.addRow(tr("vocab.deck"), self.deck_combo)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Save
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setProperty(
            "role", "primary"
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        if not self.value("Word").strip():
            QMessageBox.warning(
                self,
                tr("vocab.add_title"),
                "请填写单词" if tr("vocab.word") != "Word" else "Please enter a word",
            )
            return
        self.accept()

    def value(self, name: str) -> str:
        widget = self._fields[name]
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText().strip()
        if isinstance(widget, QLineEdit):
            return widget.text().strip()
        return ""

    def payload(self) -> dict[str, str]:
        return {name: self.value(name) for name in self._fields}

    def deck_id(self) -> int:
        return int(self.deck_combo.currentData())


class VocabularyPage(BasePage):
    title_key = "vocab.title"
    subtitle_key = "vocab.subtitle"

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._page = 1
        self._page_size = max(5, context.settings.page_size)
        self._total = 0
        self._entries: list[WordEntry] = []
        self._build()
        self.reload_decks()

    # UI ---------------------------------------------------------------
    def _build(self) -> None:
        self.btn_add = QPushButton(tr("vocab.add_title"))
        self.btn_add.setProperty("role", "primary")
        self.btn_add.clicked.connect(self.open_add_dialog)
        self.btn_new_deck = QPushButton(tr("vocab.deck_manager"))
        self.btn_new_deck.clicked.connect(self.open_deck_manager)
        self.btn_import = QPushButton(tr("vocab.import"))
        self.btn_import.clicked.connect(self._import_apkg)
        self.btn_export = QPushButton(tr("vocab.export"))
        self.btn_export.clicked.connect(self._export_apkg)
        for button in (
            self.btn_new_deck,
            self.btn_add,
            self.btn_import,
            self.btn_export,
        ):
            self.header.action_layout.addWidget(button)

        filters = QHBoxLayout()
        filters.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("common.search") + "…")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self._on_filter_changed)
        self.search.textChanged.connect(self._on_search_debounced)
        filters.addWidget(self.search, 2)

        self.deck_filter = QComboBox()
        self.deck_filter.currentIndexChanged.connect(self._on_filter_changed)
        filters.addWidget(self.deck_filter, 1)

        self.status_filter = QComboBox()
        self.status_filter.addItem(tr("vocab.all_status"), "")
        for key in ("new", "learning", "known", "mastered"):
            self.status_filter.addItem(tr(STATUS_LABELS[key]), key)
        self.status_filter.currentIndexChanged.connect(self._on_filter_changed)
        filters.addWidget(self.status_filter, 1)

        self.sort_filter = QComboBox()
        self.sort_filter.addItem("排序：最新", "newest")
        self.sort_filter.addItem("排序：字母", "word")
        self.sort_filter.addItem("排序：掌握度", "mastery")
        self.sort_filter.currentIndexChanged.connect(self._on_filter_changed)
        filters.addWidget(self.sort_filter, 1)
        self.content.addLayout(filters)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            [
                tr("vocab.word"),
                tr("vocab.phonetic"),
                tr("vocab.pos"),
                tr("vocab.meaning"),
                tr("vocab.deck"),
                tr("vocab.mastery"),
                tr("vocab.status"),
                tr("vocab.audio"),
            ]
        )
        header = self.table.horizontalHeader()
        # 固定列宽 + 释义列伸缩：避免 ResizeToContents 把表格撑出视口
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setStretchLastSection(False)
        for column, width in (
            (0, 150), (1, 140), (2, 64), (4, 158), (5, 96), (6, 72), (7, 44),
        ):
            header.resizeSection(column, width)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(lambda _index: self.open_edit_dialog())
        self.table.cellClicked.connect(self._on_cell_clicked)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.content.addWidget(self.table, 1)

        footer = QHBoxLayout()
        self.count_label = QLabel("")
        self.count_label.setObjectName("Muted")
        footer.addWidget(self.count_label)
        footer.addStretch(1)
        self.btn_edit = QPushButton(tr("common.edit"))
        self.btn_edit.setEnabled(False)
        self.btn_edit.clicked.connect(self.open_edit_dialog)
        self.btn_delete = QPushButton(tr("common.delete"))
        self.btn_delete.setProperty("role", "danger")
        self.btn_delete.setEnabled(False)
        self.btn_delete.clicked.connect(self._delete_selected)
        self.btn_prev = QPushButton("‹")
        self.btn_prev.clicked.connect(lambda: self._change_page(-1))
        self.btn_next = QPushButton("›")
        self.btn_next.clicked.connect(lambda: self._change_page(1))
        self.page_label = QLabel("")
        self.page_label.setObjectName("Muted")
        for widget in (self.btn_edit, self.btn_delete):
            footer.addWidget(widget)
        footer.addSpacing(12)
        footer.addWidget(self.btn_prev)
        footer.addWidget(self.page_label)
        footer.addWidget(self.btn_next)
        self.content.addLayout(footer)

    # Data -------------------------------------------------------------
    def reload_decks(self) -> None:
        current = self.deck_filter.currentData()
        self.deck_filter.blockSignals(True)
        self.deck_filter.clear()
        self.deck_filter.addItem(tr("vocab.all_decks"), None)
        for did, name in self.context.collection.list_decks():
            self.deck_filter.addItem(name, did)
        if current is not None:
            index = self.deck_filter.findData(current)
            if index >= 0:
                self.deck_filter.setCurrentIndex(index)
        self.deck_filter.blockSignals(False)

    def _deck_id(self) -> int | None:
        data = self.deck_filter.currentData()
        return int(data) if data else None

    def refresh(self) -> None:
        deck_id = self._deck_id()
        status = self.status_filter.currentData() or None
        entries, total = self.context.vocabulary.list_entries(
            search=self.search.text().strip(),
            deck_id=deck_id,
            status=status,
            sort=self.sort_filter.currentData(),
            page=self._page,
            page_size=self._page_size,
        )
        self._entries = entries
        self._total = total
        self._fill_table(entries)
        pages = max(1, math.ceil(total / self._page_size))
        self.page_label.setText(
            tr("vocab.page", page=min(self._page, pages), pages=pages)
        )
        self.count_label.setText(f"{total} {tr('common.words')}")
        self.btn_prev.setEnabled(self._page > 1)
        self.btn_next.setEnabled(self._page < pages)
        self._on_selection_changed()

    def _fill_table(self, entries: list[WordEntry]) -> None:
        self._entries = entries
        self.table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            values = (
                entry.word,
                entry.phonetic,
                entry.pos,
                entry.meaning,
                entry.deck_name,
                f"{entry.mastery}%",
                tr(STATUS_LABELS.get(entry.status_key, "vocab.new")),
                "▶" if entry.audio else "",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value or "—")
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, entry.note_id)
                    item.setToolTip(entry.example or entry.meaning)
                if column == 6:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if column == 5:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if column == 7:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    if entry.audio:
                        item.setToolTip(tr("vocab.play"))
                self.table.setItem(row, column, item)

    def _on_cell_clicked(self, row: int, column: int) -> None:
        if column != 7:
            return
        entries = getattr(self, "_entries", [])
        if 0 <= row < len(entries) and entries[row].audio:
            self.context.audio.play_file(entries[row].audio)

    def _on_selection_changed(self) -> None:
        count = (
            len(self.table.selectionModel().selectedRows())
            if self.table.selectionModel()
            else 0
        )
        self.btn_edit.setEnabled(count == 1)
        self.btn_delete.setEnabled(count >= 1)

    def _on_search_debounced(self) -> None:
        # Simple debounce avoided: the list is capped and filtering is local.
        self._page = 1
        self.refresh()

    def _on_filter_changed(self) -> None:
        self._page = 1
        self.refresh()

    def _change_page(self, delta: int) -> None:
        pages = max(1, math.ceil(self._total / self._page_size))
        target = min(max(1, self._page + delta), pages)
        if target != self._page:
            self._page = target
            self.refresh()

    # Actions ----------------------------------------------------------
    def selected_note_ids(self) -> list[int]:
        ids: list[int] = []
        if not self.table.selectionModel():
            return ids
        for index in self.table.selectionModel().selectedRows():
            item = self.table.item(index.row(), 0)
            if item is not None:
                value = item.data(Qt.ItemDataRole.UserRole)
                if value is not None:
                    ids.append(int(value))
        return ids

    def open_add_dialog(self) -> None:
        dialog = WordDialog(
            tr("vocab.add_title"),
            self.context.collection.list_decks(),
            deck_id=self._deck_id() or self.context.collection.default_deck_id(),
            parent=self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.context.vocabulary.add_word(dialog.payload(), dialog.deck_id())
            self._page = 1
            self.refresh()

    def open_edit_dialog(self) -> None:
        ids = self.selected_note_ids()
        if len(ids) != 1:
            return
        entry = self.context.vocabulary.get_entry(ids[0])
        if entry is None:
            return
        values = {
            "Word": entry.word,
            "Phonetic": entry.phonetic,
            "POS": entry.pos,
            "Meaning": entry.meaning,
            "Example": entry.example,
        }
        dialog = WordDialog(
            tr("vocab.edit_title"),
            self.context.collection.list_decks(),
            values=values,
            deck_id=entry.deck_id,
            parent=self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.context.vocabulary.update_word(entry.note_id, dialog.payload())
            self.refresh()

    def _delete_selected(self) -> None:
        ids = self.selected_note_ids()
        if not ids:
            return
        answer = QMessageBox.question(
            self,
            tr("dialog.delete_title"),
            tr("vocab.delete_confirm"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.context.vocabulary.delete_notes(ids)
        self.refresh()

    def open_deck_manager(self) -> None:
        from glossolalia.ui.dialogs.deck_manager import DeckManagerDialog

        dialog = DeckManagerDialog(self.context, self)
        dialog.exec()
        if dialog.changed:
            # 重新导航会顺带刷新页面与侧栏计数
            self.navigate("vocabulary")

    def create_deck(self) -> None:
        name, ok = QInputDialog.getText(
            self, tr("vocab.new_deck"), tr("vocab.deck_name")
        )
        name = name.strip()
        if not ok or not name:
            return
        try:
            self.context.collection.col.decks.add_normal_deck_with_name(name)
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, tr("vocab.new_deck"), str(error))
            return
        self.reload_decks()
        index = self.deck_filter.findText(name)
        if index >= 0:
            self.deck_filter.setCurrentIndex(index)
        self.refresh()

    def _import_apkg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog.import_title"), "", "卡片包 (*.apkg *.colpkg)"
        )
        if not path:
            return
        try:
            new, updated = self.context.transfer.import_apkg(path)
        except Exception as error:  # noqa: BLE001 - surface to user
            QMessageBox.critical(self, tr("dialog.import_title"), str(error))
            return
        QMessageBox.information(
            self, tr("dialog.import_title"), f"{new} new, {updated} updated"
        )
        self.reload_decks()
        self.refresh()

    def _export_apkg(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("dialog.export_title"),
            "glossolalia-export.apkg",
            "卡片包 (*.apkg)",
        )
        if not path:
            return
        if not path.endswith(".apkg"):
            path += ".apkg"
        try:
            count = self.context.transfer.export_apkg(path, self._deck_id())
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, tr("dialog.export_title"), str(error))
            return
        QMessageBox.information(
            self, tr("dialog.export_title"), f"{count} cards exported"
        )

    # Navigation hook ---------------------------------------------------
    def handle_nav(self, action: str) -> None:
        if action == "add":
            self.open_add_dialog()
