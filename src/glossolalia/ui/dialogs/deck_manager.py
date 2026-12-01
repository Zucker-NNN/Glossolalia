"""卡组管理对话框。

删除是危险操作，所以这里做三件事：

1. 树形展示（`::` 层级），并显示子卡组合计卡片数；
2. 删除给三档语义：只删空 / 移走卡片再删 / 连卡片一起删；
3. 破坏性操作要求输入卡组名确认，并可选先做一次备份。
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from glossolalia.config.i18n import tr

DEFAULT_DECK_ID = 1


def _subtree_cards(item: QTreeWidgetItem) -> int:
    total = int(item.data(1, Qt.ItemDataRole.UserRole) or 0)
    for index in range(item.childCount()):
        total += _subtree_cards(item.child(index))
    return total


def _subtree_decks(item: QTreeWidgetItem) -> int:
    total = 1
    for index in range(item.childCount()):
        total += _subtree_decks(item.child(index))
    return total


class DeleteDeckDialog(QDialog):
    def __init__(self, name: str, cards: int, decks: int, target: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("deck.delete_title"))
        self.setMinimumWidth(460)
        self._name = name

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)

        summary = QLabel(tr("deck.delete_summary", cards=cards, decks=decks))
        summary.setWordWrap(True)
        layout.addWidget(summary)

        self.radio_empty = QRadioButton(tr("deck.delete_empty"))
        self.radio_move = QRadioButton(tr("deck.delete_move", target=target))
        self.radio_cards = QRadioButton(tr("deck.delete_cards"))
        if cards == 0:
            self.radio_empty.setChecked(True)
            self.radio_move.setEnabled(False)
            self.radio_cards.setEnabled(False)
        else:
            self.radio_move.setChecked(True)
        for radio in (self.radio_empty, self.radio_move, self.radio_cards):
            layout.addWidget(radio)

        self.backup_check = QCheckBox(tr("deck.delete_backup"))
        self.backup_check.setChecked(True)
        layout.addWidget(self.backup_check)

        self.confirm_edit = QLineEdit()
        self.confirm_edit.setPlaceholderText(tr("deck.delete_confirm", name=name))
        self.confirm_edit.setEnabled(False)
        layout.addWidget(self.confirm_edit)

        self.hint = QLabel("")
        self.hint.setObjectName("Muted")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            tr("common.delete")
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setProperty(
            "role", "danger"
        )
        self.buttons.accepted.connect(self._on_accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

        self.radio_cards.toggled.connect(self._on_mode_changed)
        self.radio_move.toggled.connect(self._on_mode_changed)
        self.confirm_edit.textChanged.connect(self._update_ok)

    def _on_mode_changed(self) -> None:
        destructive = self.radio_cards.isChecked()
        self.confirm_edit.setEnabled(destructive)
        self.hint.setText(tr("deck.delete_destructive_hint") if destructive else "")
        self._update_ok()

    def _update_ok(self) -> None:
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if self.radio_cards.isChecked():
            ok.setEnabled(self.confirm_edit.text().strip() == self._name)
        else:
            ok.setEnabled(True)

    def _on_accept(self) -> None:
        if self.radio_cards.isChecked() and self.confirm_edit.text().strip() != self._name:
            return
        self.accept()

    @property
    def mode(self) -> str:
        if self.radio_empty.isChecked():
            return "empty"
        if self.radio_cards.isChecked():
            return "cards"
        return "move"

    @property
    def backup(self) -> bool:
        return self.backup_check.isChecked()


class DeckManagerDialog(QDialog):
    def __init__(self, context, parent=None) -> None:
        super().__init__(parent)
        self.context = context
        self.changed = False
        self.setWindowTitle(tr("deck.title"))
        self.resize(560, 520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels([tr("deck.name"), tr("deck.cards")])
        self.tree.setRootIsDecorated(True)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(1, 110)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.tree, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_new = QPushButton(tr("deck.new"))
        self.btn_new.clicked.connect(self._on_new)
        self.btn_rename = QPushButton(tr("deck.rename"))
        self.btn_rename.clicked.connect(self._on_rename)
        self.btn_merge = QPushButton(tr("deck.merge"))
        self.btn_merge.clicked.connect(self._on_merge)
        self.btn_clean = QPushButton(tr("deck.clean"))
        self.btn_clean.clicked.connect(self._on_clean)
        self.btn_delete = QPushButton(tr("common.delete"))
        self.btn_delete.setProperty("role", "danger")
        self.btn_delete.clicked.connect(self._on_delete)
        for button in (self.btn_new, self.btn_rename, self.btn_merge, self.btn_clean):
            row.addWidget(button)
        row.addStretch(1)
        row.addWidget(self.btn_delete)
        layout.addLayout(row)

        footer = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        footer.button(QDialogButtonBox.StandardButton.Close).setText(tr("common.close"))
        footer.rejected.connect(self.accept)
        layout.addWidget(footer)

        self.reload()

    # ------------------------------------------------------------------
    def reload(self) -> None:
        self.tree.clear()
        decks = self.context.collection.list_decks()
        counts = self.context.collection.deck_card_counts()
        nodes: dict[str, QTreeWidgetItem] = {}
        roots: list[QTreeWidgetItem] = []
        for did, name in decks:
            parts = name.split("::")
            item = QTreeWidgetItem([parts[-1], ""])
            item.setData(0, Qt.ItemDataRole.UserRole, did)
            item.setData(1, Qt.ItemDataRole.UserRole, counts.get(int(did), 0))
            parent_name = "::".join(parts[:-1])
            parent = nodes.get(parent_name)
            if parent is not None:
                parent.addChild(item)
            else:
                roots.append(item)
            nodes[name] = item
        self.tree.addTopLevelItems(roots)
        self.tree.expandAll()
        for root in roots:
            self._annotate(root)
        self._update_buttons()

    def _annotate(self, item: QTreeWidgetItem) -> None:
        for index in range(item.childCount()):
            self._annotate(item.child(index))
        total = _subtree_cards(item)
        item.setText(1, tr("deck.cards_count", count=total))
        empty = total == 0
        if empty:
            item.setForeground(0, Qt.GlobalColor.gray)
        item.setData(1, Qt.ItemDataRole.UserRole + 1, empty)

    def _selected(self) -> QTreeWidgetItem | None:
        items = self.tree.selectedItems()
        return items[0] if items else None

    def _selected_id(self) -> int | None:
        item = self._selected()
        if item is None:
            return None
        return int(item.data(0, Qt.ItemDataRole.UserRole) or 0)

    def _update_buttons(self) -> None:
        deck_id = self._selected_id()
        has = deck_id is not None
        self.btn_rename.setEnabled(has)
        self.btn_merge.setEnabled(has)
        self.btn_delete.setEnabled(has and deck_id != DEFAULT_DECK_ID)
        self.btn_clean.setEnabled(True)

    # ------------------------------------------------------------------
    def _deck_name(self, deck_id: int) -> str:
        return self.context.collection.deck_name(deck_id)

    def _deck_count(self) -> int:
        return len(self.context.collection.list_decks())

    def _on_new(self) -> None:
        name, ok = QInputDialog.getText(
            self, tr("deck.new"), tr("deck.new_prompt")
        )
        if not ok or not name.strip():
            return
        try:
            self.context.collection.create_deck(name)
        except Exception as error:  # noqa: BLE001 - 展示给用户
            QMessageBox.warning(self, tr("deck.title"), tr("deck.error", error=error))
            return
        self.changed = True
        self.reload()

    def _on_rename(self) -> None:
        deck_id = self._selected_id()
        if deck_id is None:
            return
        current = self._deck_name(deck_id).split("::")[-1]
        name, ok = QInputDialog.getText(
            self, tr("deck.rename"), tr("deck.rename_hint"), text=current
        )
        if not ok or not name.strip():
            return
        parent = "::".join(self._deck_name(deck_id).split("::")[:-1])
        full = f"{parent}::{name.strip()}" if parent else name.strip()
        try:
            self.context.collection.rename_deck(deck_id, full)
        except Exception as error:  # noqa: BLE001
            QMessageBox.warning(self, tr("deck.title"), tr("deck.error", error=error))
            return
        self.changed = True
        self.reload()

    def _on_merge(self) -> None:
        deck_id = self._selected_id()
        if deck_id is None or deck_id == DEFAULT_DECK_ID:
            return
        options = [
            (did, name)
            for did, name in self.context.collection.list_decks()
            if did not in (deck_id,)
        ]
        if not options:
            return
        labels = [name for _did, name in options]
        label, ok = QInputDialog.getItem(
            self, tr("deck.merge"), tr("deck.merge_prompt"), labels, 0, False
        )
        if not ok:
            return
        target_id = options[labels.index(label)][0]
        if target_id == deck_id:
            return
        answer = QMessageBox.question(
            self,
            tr("deck.merge"),
            tr(
                "deck.merge_confirm",
                name=self._deck_name(deck_id),
                target=label,
            ),
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.context.collection.delete_deck(deck_id, move_to=target_id)
        except Exception as error:  # noqa: BLE001
            QMessageBox.warning(self, tr("deck.title"), tr("deck.error", error=error))
            return
        self.changed = True
        self.reload()

    def _on_clean(self) -> None:
        empty: list[int] = []
        for did, name in self.context.collection.list_decks():
            if did == DEFAULT_DECK_ID:
                continue
            cards = self.context.collection.deck_cards(did)
            if not cards and "::" not in name:
                empty.append(did)
        if not empty:
            QMessageBox.information(
                self, tr("deck.clean"), tr("deck.clean_none")
            )
            return
        answer = QMessageBox.question(
            self, tr("deck.clean"), tr("deck.clean_confirm", count=len(empty))
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        removed = 0
        for deck_id in empty:
            try:
                self.context.collection.delete_deck(deck_id)
                removed += 1
            except Exception:  # pragma: no cover - defensive
                continue
        self.changed = True
        self.reload()
        QMessageBox.information(
            self, tr("deck.clean"), tr("deck.cleaned", count=removed)
        )

    def _on_delete(self) -> None:
        deck_id = self._selected_id()
        item = self._selected()
        if deck_id is None or item is None or deck_id == DEFAULT_DECK_ID:
            return
        cards = _subtree_cards(item)
        decks = _subtree_decks(item)
        target_name = self.context.collection.deck_name(
            self.context.collection.default_deck_id()
        )
        dialog = DeleteDeckDialog(
            self._deck_name(deck_id).split("::")[-1],
            cards,
            decks,
            target_name,
            self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if dialog.backup and cards:
            try:
                self.context.backup.backup_now("before-deck-delete")
            except Exception as error:  # noqa: BLE001
                QMessageBox.warning(
                    self, tr("deck.title"), tr("deck.error", error=error)
                )
                return
        try:
            if dialog.mode == "cards":
                self.context.collection.delete_deck(deck_id)
            elif dialog.mode == "move":
                self.context.collection.delete_deck(
                    deck_id, move_to=int(self.context.collection.default_deck_id())
                )
            else:
                self.context.collection.delete_deck(deck_id)
        except Exception as error:  # noqa: BLE001
            QMessageBox.warning(self, tr("deck.title"), tr("deck.error", error=error))
            return
        self.changed = True
        self.reload()
