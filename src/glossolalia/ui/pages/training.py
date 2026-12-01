"""Smart training page: six exercise types, grading, weak words, history."""

from __future__ import annotations

import time

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from glossolalia.config.i18n import tr
from glossolalia.ui.theme import palette_for
from glossolalia.training.models import (
    Attempt,
    ExerciseSet,
    ExerciseType,
    Session,
)
from glossolalia.ui.ai.worker import AiCallTask
from glossolalia.ui.pages.base import BasePage
from glossolalia.ui.today_words import TodayWordsPanel, to_word_info
from glossolalia.ui.widgets import card_frame

REASON_LABELS = {
    "marked": "手动标记",
    "low_reps": "复习次数少",
    "schedule": "调度间隔短",
}


class TrainingPage(BasePage):
    title_key = "training.title"
    subtitle_key = "training.subtitle"

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._exercise_set: ExerciseSet | None = None
        self._session: Session | None = None
        self._current = 0
        self._started_at = 0.0
        self._call_task: AiCallTask | None = None
        self._answer_group: QButtonGroup | None = None
        self._matching_combos: list[QComboBox] = []
        self._answer_edit: QLineEdit | None = None
        self._palette = palette_for(context.settings.theme)
        self._build()
        self._install_shortcuts()
        self.refresh()

    # UI ---------------------------------------------------------------
    def _build(self) -> None:
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_practice_tab(), "练习")
        self.tabs.addTab(self._build_weak_tab(), "薄弱词")
        self.tabs.addTab(self._build_history_tab(), "历史")
        self.content.addWidget(self.tabs, 1)
        self.tabs.currentChanged.connect(self._on_tab_changed)

    def _build_practice_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        layout.setSpacing(10)

        config_card = card_frame()
        config_layout = QVBoxLayout(config_card)
        config_layout.setContentsMargins(18, 14, 18, 14)
        config_layout.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel(tr("training.source")))
        self.source_combo = QComboBox()
        self.source_combo.addItem(tr("training.source.weak"), "weak")
        self.source_combo.addItem(tr("training.source.deck"), "deck")
        self.source_combo.addItem(tr("training.source.all"), "all")
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        row.addWidget(self.source_combo)
        self.deck_combo = QComboBox()
        self.deck_combo.setMinimumWidth(120)
        self.deck_combo.setEnabled(False)
        row.addWidget(self.deck_combo)
        row.addWidget(QLabel(tr("training.count")))
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 24)
        self.count_spin.setValue(6)
        self.count_spin.setFixedWidth(80)
        row.addWidget(self.count_spin)
        row.addStretch(1)
        config_layout.addLayout(row)

        self.btn_start = QPushButton(tr("training.start"))
        self.btn_start.setProperty("role", "primary")
        self.btn_start.clicked.connect(
            lambda: self.start_training(use_ai=self.ai_check.isChecked())
        )

        # Six types do not fit in one row on a small window; use a 3-column
        # grid and place the AI toggle underneath.
        types_grid = QGridLayout()
        types_grid.setHorizontalSpacing(12)
        types_grid.setVerticalSpacing(8)
        types_grid.addWidget(QLabel(tr("training.types")), 0, 0)
        self.type_checks: dict[ExerciseType, QCheckBox] = {}
        for index, kind in enumerate(ExerciseType):
            check = QCheckBox(tr(f"training.type.{kind.value}"))
            check.setChecked(
                kind
                in (ExerciseType.CHOICE, ExerciseType.FILL, ExerciseType.TRANSLATION)
            )
            self.type_checks[kind] = check
            types_grid.addWidget(check, 1 + index // 3, index % 3)
        self.ai_check = QCheckBox(tr("training.ai"))
        types_grid.addWidget(self.ai_check, 1 + (len(ExerciseType) + 2) // 3, 0, 1, 3)
        config_layout.addLayout(types_grid)
        action_row = QHBoxLayout()
        action_row.addStretch(1)
        action_row.addWidget(self.btn_start)
        config_layout.addLayout(action_row)
        index = self.source_combo.findData("deck")
        if index >= 0:
            self.source_combo.setCurrentIndex(index)
        self._on_source_changed()
        self.status_label = QLabel("")
        self.status_label.setObjectName("Muted")
        config_layout.addWidget(self.status_label)
        layout.addWidget(config_card)

        self.stack = QStackedWidget()
        self.intro_view = self._build_intro()
        self.question_view = self._build_question()
        self.summary_view = self._build_summary()
        self.stack.addWidget(self.intro_view)
        self.stack.addWidget(self.question_view)
        self.stack.addWidget(self.summary_view)
        self.stack.setCurrentWidget(self.intro_view)
        layout.addWidget(self.stack, 1)
        return page

    def _build_intro(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 14, 20, 16)
        layout.setSpacing(10)
        label = QLabel(tr("training.intro"))
        label.setObjectName("EmptyState")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setWordWrap(True)
        layout.addWidget(label)

        self.today_panel = TodayWordsPanel(self.context)
        self.today_panel.selectionChanged.connect(self._on_today_selection)
        layout.addWidget(self.today_panel)
        self.today_hint = QLabel("")
        self.today_hint.setObjectName("Meta")
        layout.addWidget(self.today_hint)
        layout.addStretch(1)
        return page

    def _on_today_selection(self, count: int) -> None:
        self.today_hint.setText(
            tr("today.note_training", count=count) if count else ""
        )

    def _build_question(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(12)
        self.progress_label = QLabel("")
        self.progress_label.setObjectName("Muted")
        top.addWidget(self.progress_label)
        top.addStretch(1)
        self.btn_export = QPushButton(tr("pdf.export"))
        self.btn_export.setProperty("role", "quiet")
        self.btn_export.clicked.connect(self.export_worksheet)
        top.addWidget(self.btn_export)
        layout.addLayout(top)

        card = card_frame()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 16, 20, 16)
        card_layout.setSpacing(10)
        self.prompt_label = QLabel("")
        self.prompt_label.setObjectName("SectionTitle")
        self.prompt_label.setWordWrap(True)
        self.passage_label = QLabel("")
        self.passage_label.setWordWrap(True)
        self.answer_area = QVBoxLayout()
        self.answer_area.setSpacing(6)
        card_layout.addWidget(self.prompt_label)
        card_layout.addWidget(self.passage_label)
        card_layout.addLayout(self.answer_area)
        layout.addWidget(card)

        self.feedback_label = QLabel("")
        self.feedback_label.setWordWrap(True)
        layout.addWidget(self.feedback_label)

        buttons = QHBoxLayout()
        self.btn_submit = QPushButton(tr("training.submit"))
        self.btn_submit.setProperty("role", "primary")
        self.btn_submit.clicked.connect(self.submit_answer)
        self.btn_skip = QPushButton(tr("training.skip"))
        self.btn_skip.clicked.connect(self.skip_question)
        self.btn_next = QPushButton(tr("training.next"))
        self.btn_next.clicked.connect(self.next_question)
        self.btn_next.setVisible(False)
        for button in (self.btn_submit, self.btn_skip, self.btn_next):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return page

    def _build_summary(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("SectionTitle")
        layout.addWidget(self.summary_label)
        self.summary_view_text = QTextBrowser()
        self.summary_view_text.setMinimumHeight(200)
        layout.addWidget(self.summary_view_text, 1)
        buttons = QHBoxLayout()
        again = QPushButton(tr("training.again"))
        again.setProperty("role", "primary")
        again.clicked.connect(self.start_again)
        back = QPushButton(tr("common.close"))
        back.clicked.connect(lambda: self.stack.setCurrentWidget(self.intro_view))
        export = QPushButton(tr("pdf.export"))
        export.clicked.connect(self.export_worksheet)
        for button in (again, export, back):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return page

    def _build_weak_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        layout.setSpacing(8)
        toolbar = QHBoxLayout()
        self.weak_hint = QLabel("")
        self.weak_hint.setObjectName("Muted")
        self.weak_hint.setWordWrap(True)
        self.weak_hint.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        toolbar.addWidget(self.weak_hint, 1)
        toolbar.addStretch(1)
        refresh = QPushButton(tr("training.refresh"))
        refresh.clicked.connect(self.refresh_weak)
        train = QPushButton(tr("training.use_weak"))
        train.setProperty("role", "primary")
        train.clicked.connect(self.train_weak)
        toolbar.addWidget(refresh)
        toolbar.addWidget(train)
        layout.addLayout(toolbar)
        self.weak_table = QTableWidget(0, 5)
        self.weak_table.setHorizontalHeaderLabels(
            ["单词", "薄弱分", "遗忘次数", "原因", "卡组"]
        )
        self.weak_table.verticalHeader().setVisible(False)
        self.weak_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.weak_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.weak_table.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding
        )
        self.weak_table.setMinimumWidth(0)
        header = self.weak_table.horizontalHeader()
        header.setStretchLastSection(False)
        for column in range(4):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.weak_table, 1)
        return page

    def _build_history_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        toolbar = QHBoxLayout()
        refresh = QPushButton(tr("common.refresh"))
        refresh.clicked.connect(self.refresh_history)
        clear = QPushButton(tr("training.clear"))
        clear.clicked.connect(self.clear_history)
        toolbar.addWidget(refresh)
        toolbar.addWidget(clear)
        toolbar.addStretch(1)
        layout.addLayout(toolbar)
        self.history_list = QListWidget()
        self.history_list.setMinimumWidth(320)
        layout.addWidget(self.history_list, 1)
        return page

    def _install_shortcuts(self) -> None:
        for key in ("Return", "Enter"):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self._on_enter)

    def _on_enter(self) -> None:
        if self.stack.currentWidget() is self.question_view:
            if self.btn_next.isVisible():
                self.next_question()
            elif self.btn_submit.isEnabled():
                self.submit_answer()

    # Config -----------------------------------------------------------
    def reload_decks(self) -> None:
        self.deck_combo.clear()
        for did, name in self.context.collection.list_decks():
            self.deck_combo.addItem(name, did)
        saved = self.context.settings.review_deck_id
        index = self.deck_combo.findData(saved) if saved else -1
        if index >= 0:
            self.deck_combo.setCurrentIndex(index)

    def _on_source_changed(self) -> None:
        self.deck_combo.setEnabled(self.source_combo.currentData() == "deck")

    def _selected_types(self) -> list[ExerciseType]:
        return [kind for kind, check in self.type_checks.items() if check.isChecked()]

    def refresh(self) -> None:
        self.reload_decks()
        if hasattr(self, "today_panel"):
            self.today_panel.refresh()
        self.refresh_weak()
        self.refresh_history()

    def _on_tab_changed(self, index: int) -> None:
        if index == 1:
            self.refresh_weak()
        elif index == 2:
            self.refresh_history()

    # Start -------------------------------------------------------------
    def start_training(self, *, use_ai: bool) -> None:
        types = self._selected_types()
        if not types:
            QMessageBox.information(self, tr("training.title"), "请至少选择一种题型")
            return
        source = str(self.source_combo.currentData())
        deck_id = self.deck_combo.currentData() if source == "deck" else None
        if source == "deck" and not deck_id:
            QMessageBox.information(self, tr("training.title"), "请选择卡组")
            return
        selected = self.today_panel.selected_entries()
        chosen = [to_word_info(entry) for entry in selected] if selected else None
        self.btn_start.setEnabled(False)
        self.status_label.setText("生成中…")
        self._call_task = AiCallTask(
            lambda: self.context.training.start(
                source=source,
                deck_id=int(deck_id) if deck_id else None,
                types=types,
                count=self.count_spin.value(),
                use_ai=use_ai,
                words=chosen,
            ),
            parent=self,
        )
        self._call_task.succeeded.connect(
            lambda ex: self._on_set_ready(ex, source, types)
        )
        self._call_task.failed.connect(self._on_start_failed)
        self._call_task.finished.connect(lambda: self.btn_start.setEnabled(True))
        self._call_task.start()

    def train_weak(self) -> None:
        self.tabs.setCurrentIndex(0)
        index = self.source_combo.findData("weak")
        if index >= 0:
            self.source_combo.setCurrentIndex(index)
        self.start_training(use_ai=self.ai_check.isChecked())

    def _on_start_failed(self, error) -> None:
        self.status_label.setText("")
        QMessageBox.warning(
            self, tr("training.title"), getattr(error, "user_message", str(error))
        )

    def _on_set_ready(
        self, exercise_set: ExerciseSet, source: str, types: list[ExerciseType]
    ) -> None:
        self.status_label.setText("")
        if not exercise_set.exercises:
            QMessageBox.information(
                self, tr("training.title"), exercise_set.warning or "没有可用练习"
            )
            return
        self._exercise_set = exercise_set
        self._session = self.context.training.new_session(exercise_set, source, types)
        self._current = 0
        self._started_at = time.monotonic()
        if exercise_set.warning:
            self.status_label.setText(exercise_set.warning)
        self.stack.setCurrentWidget(self.question_view)
        self._show_question()

    def export_worksheet(self) -> None:
        from PyQt6.QtWidgets import QFileDialog, QMessageBox

        from glossolalia.ui.dialogs.worksheet_export import WorksheetOptionsDialog
        from glossolalia.ui.pdf_export import export_pdf

        if self._exercise_set is None or not self._exercise_set.exercises:
            QMessageBox.information(self, tr("pdf.export"), tr("pdf.empty"))
            return
        dialog = WorksheetOptionsDialog(self._exercise_set, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        default = f"glossolalia-worksheet-{time.strftime('%Y%m%d')}.pdf"
        path, _ = QFileDialog.getSaveFileName(
            self, tr("pdf.export"), default, "PDF (*.pdf)"
        )
        if not path:
            return
        deck_id = self.deck_combo.currentData()
        deck_name = ""
        if deck_id:
            try:
                deck_name = self.context.collection.deck_name(int(deck_id))
            except Exception:  # pragma: no cover - defensive
                deck_name = ""
        try:
            saved = export_pdf(path, self._exercise_set, dialog.options(), deck_name=deck_name)
        except Exception as error:  # noqa: BLE001 - 展示给用户
            QMessageBox.warning(self, tr("pdf.export"), tr("pdf.failed", error=error))
            return
        QMessageBox.information(
            self, tr("pdf.export"), tr("pdf.saved", path=str(saved))
        )

    def start_again(self) -> None:
        self.start_training(use_ai=self.ai_check.isChecked())

    # Question flow ------------------------------------------------------
    def _show_question(self) -> None:
        assert self._exercise_set is not None
        exercise = self._exercise_set.exercises[self._current]
        total = len(self._exercise_set.exercises)
        self.progress_label.setText(
            tr("training.progress", current=self._current + 1, total=total)
        )
        self.prompt_label.setText(exercise.prompt)
        self.passage_label.setText(exercise.passage)
        self.passage_label.setVisible(bool(exercise.passage))
        self.feedback_label.setText("")
        self.feedback_label.setStyleSheet("")
        self.btn_next.setVisible(False)
        self.btn_submit.setVisible(True)
        self.btn_submit.setEnabled(True)
        self.btn_skip.setVisible(True)
        self._clear_answer_area()
        if exercise.type in (ExerciseType.CHOICE, ExerciseType.CONTEXT):
            self._answer_group = QButtonGroup(self)
            for index, option in enumerate(exercise.options):
                label = f"{chr(ord('A') + index)}. {option}"
                radio = QRadioButton(label)
                radio.setProperty("option_text", option)
                self._answer_group.addButton(radio, index)
                self.answer_area.addWidget(radio)
        elif exercise.type == ExerciseType.MATCHING:
            form = QFormLayout()
            form.setSpacing(8)
            self._matching_combos = []
            meanings = [meaning for _, meaning in exercise.pairs]
            for word, _meaning in exercise.pairs:
                combo = QComboBox()
                combo.addItem("—", "")
                for meaning in sorted(meanings):
                    combo.addItem(meaning, meaning)
                self._matching_combos.append(combo)
                form.addRow(word, combo)
            self.answer_area.addLayout(form)
        else:
            self._answer_edit = QLineEdit()
            self._answer_edit.setPlaceholderText("输入答案后按 Enter 提交")
            self.answer_area.addWidget(self._answer_edit)
            self._answer_edit.setFocus()

    def _clear_answer_area(self) -> None:
        while self.answer_area.count():
            item = self.answer_area.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            layout = item.layout()
            if layout is not None:
                while layout.count():
                    child = layout.takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()
        self._answer_group = None
        self._matching_combos = []
        self._answer_edit = None

    def _collect_answer(self) -> str | list[str]:
        exercise = self._exercise_set.exercises[self._current]  # type: ignore[union-attr]
        if exercise.type == ExerciseType.MATCHING:
            return [combo.currentData() or "" for combo in self._matching_combos]
        if (
            exercise.type in (ExerciseType.CHOICE, ExerciseType.CONTEXT)
            and self._answer_group is not None
        ):
            button = self._answer_group.checkedButton()
            if button is None:
                return ""
            return str(button.property("option_text"))
        return self._answer_edit.text() if self._answer_edit else ""

    def submit_answer(self) -> None:
        if self._session is None or self._exercise_set is None:
            return
        exercise = self._exercise_set.exercises[self._current]
        answer = self._collect_answer()
        if isinstance(answer, str) and not answer.strip():
            QMessageBox.information(self, tr("training.title"), "请先作答")
            return
        attempt = self.context.training.grade(exercise, answer)
        self._session.attempts.append(attempt)
        self._show_feedback(attempt)

    def skip_question(self) -> None:
        if self._session is None or self._exercise_set is None:
            return
        exercise = self._exercise_set.exercises[self._current]
        attempt = self.context.training.grade(exercise, "")
        self._session.attempts.append(attempt)
        self._show_feedback(attempt)

    def _show_feedback(self, attempt: Attempt) -> None:
        exercise = attempt.exercise
        correct_answer = exercise.answers[0] if exercise.answers else ""
        if attempt.correct:
            self.feedback_label.setStyleSheet(f"color: {self._palette.moss};")
            self.feedback_label.setText(f"✓ 回答正确。{exercise.explanation}")
        else:
            self.feedback_label.setStyleSheet(f"color: {self._palette.ochre};")
            self.feedback_label.setText(
                f"✗ {attempt.feedback}；{tr('training.correct_answer')}：{correct_answer}。{exercise.explanation}"
            )
        self.btn_submit.setEnabled(False)
        self.btn_skip.setVisible(False)
        self.btn_next.setVisible(True)
        self.btn_next.setFocus()
        self.btn_next.setText(
            tr("training.finish")
            if self._current + 1 >= len(self._exercise_set.exercises)  # type: ignore[union-attr]
            else tr("training.next")
        )

    def next_question(self) -> None:
        assert self._exercise_set is not None
        self._current += 1
        if self._current < len(self._exercise_set.exercises):
            self._show_question()
            return
        self._finish()

    def _finish(self) -> None:
        assert self._session is not None
        duration = int((time.monotonic() - self._started_at) * 1000)
        self._session.finish(duration)
        self.context.training.save(self._session)
        wrong = [
            attempt.exercise.answers[0]
            for attempt in self._session.attempts
            if not attempt.correct and attempt.exercise.answers
        ]
        self.summary_label.setText(
            f"{tr('training.score')}：{self._session.percent}% · "
            + tr(
                "training.correct",
                correct=self._session.correct,
                total=self._session.total,
            )
        )
        lines = [f"<p>{tr('training.time', seconds=duration // 1000)}</p>"]
        if wrong:
            lines.append("<p><b>" + tr("training.wrong") + "</b></p><ul>")
            for item in wrong:
                lines.append(f"<li>{item}</li>")
            lines.append("</ul>")
        self.summary_view_text.setHtml("".join(lines))
        self.stack.setCurrentWidget(self.summary_view)
        self.refresh_history()

    # Weak / history -----------------------------------------------------
    def refresh_weak(self) -> None:
        words = self.context.training.weak_words(limit=50)
        self.weak_hint.setText(
            f"{len(words)} 个薄弱词（依据遗忘、近 30 天 Again、逾期、练习错误与手动标记）"
        )
        self.weak_table.setRowCount(len(words))
        for row, word in enumerate(words):
            reasons = []
            for reason in word.reasons:
                if reason in REASON_LABELS:
                    reasons.append(REASON_LABELS[reason])
                elif reason.startswith("lapses:"):
                    reasons.append(f"遗忘 {reason.split(':')[1]} 次")
                elif reason.startswith("again_30d:"):
                    reasons.append(f"30 天内 Again {reason.split(':')[1]} 次")
                elif reason.startswith("overdue:"):
                    reasons.append(f"逾期 {reason.split(':')[1]} 天")
                elif reason.startswith("practice:"):
                    reasons.append(f"练习错误 {reason.split(':')[1]}")
            values = [
                word.word,
                str(word.score),
                str(word.lapses),
                "；".join(reasons),
                word.deck_name,
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 3:
                    item.setToolTip(value)
                self.weak_table.setItem(row, column, item)

    def refresh_history(self) -> None:
        self.history_list.clear()
        for session in self.context.training.history(limit=50):
            label = (
                f"{session['created_at'][:16]} · {session['source']} · "
                f"{session['correct']}/{session['total']} · {int(session['score'] * 100)}%"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, int(session["id"]))
            self.history_list.addItem(item)
        if not self.history_list.count():
            self.history_list.addItem(tr("training.empty"))

    def clear_history(self) -> None:
        answer = QMessageBox.question(
            self,
            tr("training.clear"),
            "确定清空全部训练历史吗？该操作不可撤销。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.context.training.clear_history()
            self.refresh_history()
