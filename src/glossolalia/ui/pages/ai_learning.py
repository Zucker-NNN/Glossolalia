"""AI Learning page: generation workspace + history.

All network/AI work runs in :class:`AiGenerationTask` (QThread); the UI thread
only renders signals.  Providers never leak into this module.
"""

from __future__ import annotations

import html
import re

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication, QTextCursor
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from glossolalia.ai.errors import AiError, AiErrorKind
from glossolalia.ai.schemas import (
    GenerationKind,
    GenerationRecord,
    GenerationResult,
    QualityReport,
    WordInfo,
)
from glossolalia.ai.service import DIFFICULTIES, SCENES, AiLearningService
from glossolalia.ui.ai.worker import AiCallTask, AiGenerationTask
from glossolalia.config.i18n import tr
from glossolalia.ui.pages.base import BasePage
from glossolalia.ui.today_words import TodayWordsPanel, to_word_info
from glossolalia.ui.theme import SANS_STACK, palette_for
from glossolalia.ui.widgets import Badge, card_frame

SCOPES = (
    ("due", "待复习"),
    ("new", "新单词"),
    ("all", "全部"),
    ("custom", "自定义搜索"),
)
SENTENCE_SCENES = (
    ("daily,work,academic", "日常 + 工作 + 学术"),
    ("daily", "日常"),
    ("work", "工作"),
    ("academic", "学术"),
)

def _target_style(palette) -> str:
    """AI 输出的 HTML 样式：跟随主题，避免深色模式出现白底深字。"""
    return f"""
<style>
 body {{ font-family: {SANS_STACK}; color: {palette.ink}; }}
 .title {{ font-size: 19px; font-weight: 700; margin-bottom: 8px; }}
 .en {{ font-size: 15px; line-height: 1.75; }}
 .zh {{ color: {palette.ink_soft}; margin-top: 8px; line-height: 1.7; }}
 .muted {{ color: {palette.muted}; font-size: 12px; }}
 .turn {{ margin: 8px 0; }}
 .speaker {{ color: {palette.clay_deep}; font-weight: 600; }}
 .item {{ margin: 10px 0; margin-left: 10px; background-color: {palette.sheet_alt}; }}
 .warn {{ color: {palette.ochre}; }}
 mark {{ background-color: {palette.clay_soft}; color: {palette.ink}; font-weight: 600; }}
</style>
"""


class AiLearningPage(BasePage):
    title_key = "ai.title"
    subtitle_key = "ai.subtitle"

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._words: list[WordInfo] = []
        self._task: AiGenerationTask | None = None
        self._call_task: AiCallTask | None = None
        self._result: GenerationResult | None = None
        self._history: dict[int, GenerationRecord] = {}
        self._history_limit = 20
        self._palette = palette_for(context.settings.theme)
        self._build()
        self.refresh()

    @property
    def ai(self) -> AiLearningService:
        return self.context.ai

    # UI ---------------------------------------------------------------
    def _build(self) -> None:
        self.status_badge = Badge("就绪", "success")
        self.header.action_layout.addWidget(self.status_badge)
        self.btn_test = QPushButton("测试连接")
        self.btn_test.clicked.connect(self._test_connection)
        self.header.action_layout.addWidget(self.btn_test)
        btn_settings = QPushButton("AI 设置")
        btn_settings.clicked.connect(lambda: self.navigate("settings"))
        self.header.action_layout.addWidget(btn_settings)

        scope_card = card_frame()
        scope_layout = QVBoxLayout(scope_card)
        scope_layout.setContentsMargins(18, 14, 18, 14)
        scope_layout.setSpacing(8)
        self.provider_label = QLabel("")
        self.provider_label.setObjectName("Muted")
        scope_layout.addWidget(self.provider_label)

        # Responsive grid: at narrow widths the loading controls wrap to a
        # second row instead of forcing a horizontal scrollbar.
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.deck_combo = QComboBox()
        self.deck_combo.setMinimumWidth(130)
        self.scope_combo = QComboBox()
        for value, label in SCOPES:
            self.scope_combo.addItem(label, value)
        self.scope_combo.currentIndexChanged.connect(self._on_scope_changed)
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 12)
        self.count_spin.setValue(3)
        self.count_spin.setFixedWidth(64)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("自定义搜索，如 deck:雅思 tag:高频")
        self.search_edit.setVisible(False)
        self.btn_load = QPushButton("加载目标单词")
        self.btn_load.clicked.connect(lambda: self._load_words(notify=True))
        grid.addWidget(QLabel("卡组"), 0, 0)
        grid.addWidget(self.deck_combo, 0, 1)
        grid.addWidget(QLabel("范围"), 0, 2)
        grid.addWidget(self.scope_combo, 0, 3)
        grid.addWidget(QLabel("目标词数"), 1, 0)
        grid.addWidget(self.count_spin, 1, 1)
        grid.addWidget(self.btn_load, 1, 2, 1, 2)
        grid.addWidget(self.search_edit, 2, 0, 1, 4)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        scope_layout.addLayout(grid)

        self.words_label = QLabel("尚未加载目标单词")
        self.words_label.setObjectName("Muted")
        self.words_label.setWordWrap(True)
        scope_layout.addWidget(self.words_label)
        self.content.addWidget(scope_card)

        self.today_panel = TodayWordsPanel(self.context)
        self.today_panel.selectionChanged.connect(self._on_today_selection)
        self.content.addWidget(self.today_panel)
        self.today_hint = QLabel("")
        self.today_hint.setObjectName("Meta")
        self.content.addWidget(self.today_hint)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_generate_tab(), "生成")
        self.tabs.addTab(self._build_history_tab(), "历史")
        self.content.addWidget(self.tabs, 1)

    def _build_generate_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        layout.setSpacing(8)
        self.subject_tabs = QTabWidget()
        self.subject_tabs.addTab(self._build_article_panel(), "短文")
        self.subject_tabs.addTab(self._build_sentence_panel(), "例句")
        self.subject_tabs.addTab(self._build_dialogue_panel(), "对话")
        self.subject_tabs.addTab(self._build_exercise_panel(), "练习")
        self.subject_tabs.addTab(self._build_explain_panel(), "解释/翻译")
        self.subject_tabs.currentChanged.connect(self._on_subject_changed)
        layout.addWidget(self.subject_tabs)

        toolbar = QHBoxLayout()
        self.btn_generate = QPushButton("生成")
        self.btn_generate.setProperty("role", "primary")
        self.btn_generate.clicked.connect(
            lambda: self._start_generation(force_refresh=False)
        )
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._cancel)
        self.btn_regen = QPushButton("重新生成")
        self.btn_regen.setEnabled(False)
        self.btn_regen.clicked.connect(
            lambda: self._start_generation(force_refresh=True)
        )
        self.btn_copy = QPushButton("复制结果")
        self.btn_copy.setEnabled(False)
        self.btn_copy.clicked.connect(self._copy_result)
        for button in (
            self.btn_generate,
            self.btn_cancel,
            self.btn_regen,
            self.btn_copy,
        ):
            toolbar.addWidget(button)
        toolbar.addStretch(1)
        self.task_label = QLabel("")
        self.task_label.setObjectName("Muted")
        toolbar.addWidget(self.task_label)
        layout.addLayout(toolbar)

        self.quality_label = QLabel("")
        self.quality_label.setWordWrap(True)
        self.quality_label.setVisible(False)
        layout.addWidget(self.quality_label)

        self.output = QTextBrowser()
        self.output.setMinimumHeight(240)
        self.output.setOpenExternalLinks(False)
        layout.addWidget(self.output, 1)
        return page

    def _build_article_panel(self) -> QWidget:
        panel = QWidget()
        form = QFormLayout(panel)
        self.article_length = QSpinBox()
        self.article_length.setRange(60, 300)
        self.article_length.setValue(120)
        self.article_length.setSingleStep(20)
        form.addRow("短文长度（词）", self.article_length)
        self.article_difficulty = self._difficulty_combo()
        form.addRow("难度", self.article_difficulty)
        self.article_topic = QLineEdit("日常生活")
        form.addRow("主题", self.article_topic)
        return panel

    def _build_sentence_panel(self) -> QWidget:
        panel = QWidget()
        form = QFormLayout(panel)
        self.sentence_count = QSpinBox()
        self.sentence_count.setRange(1, 4)
        self.sentence_count.setValue(2)
        form.addRow("每个单词例句数", self.sentence_count)
        self.sentence_scene = QComboBox()
        for value, label in SENTENCE_SCENES:
            self.sentence_scene.addItem(label, value)
        form.addRow("场景", self.sentence_scene)
        self.sentence_difficulty = self._difficulty_combo()
        form.addRow("难度", self.sentence_difficulty)
        return panel

    def _build_dialogue_panel(self) -> QWidget:
        panel = QWidget()
        form = QFormLayout(panel)
        self.dialogue_scene = QComboBox()
        for scene in SCENES:
            self.dialogue_scene.addItem(scene, scene)
        form.addRow("场景", self.dialogue_scene)
        self.dialogue_turns = QSpinBox()
        self.dialogue_turns.setRange(4, 16)
        self.dialogue_turns.setValue(6)
        form.addRow("轮数", self.dialogue_turns)
        self.dialogue_roles = QLineEdit("A/B")
        form.addRow("角色", self.dialogue_roles)
        self.dialogue_difficulty = self._difficulty_combo()
        form.addRow("难度", self.dialogue_difficulty)
        return panel

    def _build_exercise_panel(self) -> QWidget:
        panel = QWidget()
        form = QFormLayout(panel)
        self.exercise_count = QSpinBox()
        self.exercise_count.setRange(1, 10)
        self.exercise_count.setValue(5)
        form.addRow("题目数量", self.exercise_count)
        self.exercise_types = QComboBox()
        self.exercise_types.addItem("选择 + 填空", "choice,fill")
        self.exercise_types.addItem("仅选择", "choice")
        self.exercise_types.addItem("仅填空", "fill")
        self.exercise_types.addItem("选择 + 填空 + 拼写", "choice,fill,spelling")
        form.addRow("题型", self.exercise_types)
        self.exercise_difficulty = self._difficulty_combo()
        form.addRow("难度", self.exercise_difficulty)
        return panel

    def _build_explain_panel(self) -> QWidget:
        panel = QWidget()
        form = QFormLayout(panel)
        self.explain_difficulty = self._difficulty_combo()
        form.addRow("难度", self.explain_difficulty)
        hint = QLabel("使用第一个目标单词生成中文解释、翻译与例句。")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        form.addRow("", hint)
        return panel

    @staticmethod
    def _difficulty_combo() -> QComboBox:
        combo = QComboBox()
        for value in DIFFICULTIES:
            combo.addItem(value, value)
        combo.setCurrentIndex(1)
        return combo

    def _build_history_tab(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(8, 10, 8, 8)
        left = QVBoxLayout()
        self.history_list = QListWidget()
        self.history_list.setMinimumWidth(300)
        self.history_list.itemSelectionChanged.connect(self._on_history_selected)
        left.addWidget(self.history_list, 1)
        buttons = QHBoxLayout()
        for text, slot in (
            ("刷新", self._refresh_history),
            ("删除", self._delete_history),
            ("清空历史", self._clear_history),
        ):
            button = QPushButton(text)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        self.btn_more_history = QPushButton("加载更多")
        self.btn_more_history.clicked.connect(self._load_more_history)
        buttons.addWidget(self.btn_more_history)
        left.addLayout(buttons)
        layout.addLayout(left)
        self.history_view = QTextBrowser()
        layout.addWidget(self.history_view, 1)
        return page

    # Scope / words -----------------------------------------------------
    def reload_decks(self) -> None:
        current = self.deck_combo.currentData()
        self.deck_combo.blockSignals(True)
        self.deck_combo.clear()
        self.deck_combo.addItem("全部卡组", None)
        for did, name in self.context.collection.list_decks():
            self.deck_combo.addItem(name, did)
        if current is not None:
            index = self.deck_combo.findData(current)
            if index >= 0:
                self.deck_combo.setCurrentIndex(index)
        self.deck_combo.blockSignals(False)

    def _on_scope_changed(self) -> None:
        self.search_edit.setVisible(self.scope_combo.currentData() == "custom")

    def _on_today_selection(self, count: int) -> None:
        self.today_hint.setText(tr("today.note_ai", count=count) if count else "")

    def _load_words(self, notify: bool = False) -> bool:
        selected = self.today_panel.selected_entries()
        if selected:
            self._words = [to_word_info(entry) for entry in selected]
            chips = " · ".join(word.word for word in self._words[:12])
            self.words_label.setText(
                f"{tr('today.note_ai', count=len(self._words))}：{chips}"
            )
            return True
        scope = self.scope_combo.currentData() or "due"
        query = self.search_edit.text().strip() if scope == "custom" else ""
        try:
            words = self.ai.collect_words(
                deck_id=self.deck_combo.currentData(),
                scope=scope,
                query=query,
                limit=self.count_spin.value(),
            )
        except Exception as error:  # noqa: BLE001
            QMessageBox.critical(self, "加载单词失败", str(error))
            return False
        self._words = words
        if not words:
            self.words_label.setText("该范围内没有可用单词（可能都已掌握）")
            if notify:
                QMessageBox.information(self, "加载目标单词", "该范围内没有可用单词")
            return False
        chips = " · ".join(word.word for word in words)
        self.words_label.setText(f"已加载 {len(words)} 个目标词：{chips}")
        return True

    # Generation ---------------------------------------------------------
    def _current_kind(self) -> GenerationKind:
        return (
            GenerationKind.ARTICLE,
            GenerationKind.SENTENCE,
            GenerationKind.DIALOGUE,
            GenerationKind.EXERCISE,
            GenerationKind.EXPLAIN,
        )[self.subject_tabs.currentIndex()]

    def _on_subject_changed(self, _index: int) -> None:
        self._result = None
        self.quality_label.setVisible(False)
        self.btn_regen.setEnabled(False)
        self.btn_copy.setEnabled(False)

    def _params(self, kind: GenerationKind) -> dict:
        if kind == GenerationKind.ARTICLE:
            return {
                "length": self.article_length.value(),
                "difficulty": self.article_difficulty.currentData(),
                "topic": self.article_topic.text().strip() or "日常生活",
            }
        if kind == GenerationKind.SENTENCE:
            return {
                "count": self.sentence_count.value(),
                "scenes": self.sentence_scene.currentData(),
                "difficulty": self.sentence_difficulty.currentData(),
            }
        if kind == GenerationKind.DIALOGUE:
            return {
                "scene": self.dialogue_scene.currentData(),
                "turns": self.dialogue_turns.value(),
                "roles": self.dialogue_roles.text().strip() or "A/B",
                "difficulty": self.dialogue_difficulty.currentData(),
            }
        if kind == GenerationKind.EXERCISE:
            return {
                "count": self.exercise_count.value(),
                "types": self.exercise_types.currentData(),
                "difficulty": self.exercise_difficulty.currentData(),
            }
        return {"difficulty": self.explain_difficulty.currentData()}

    def _start_generation(self, *, force_refresh: bool) -> None:
        if self._task is not None and self._task.isRunning():
            return
        if not self._words and not self._load_words(notify=False):
            QMessageBox.information(self, "AI 学习", "请先加载目标单词")
            return
        kind = self._current_kind()
        words = self._words[:1] if kind == GenerationKind.EXPLAIN else self._words
        self._result = None
        self.quality_label.setVisible(False)
        self.output.clear()
        self._set_busy(True, "生成中…")
        self._task = AiGenerationTask(
            self.ai,
            kind,
            words,
            self._params(kind),
            force_refresh=force_refresh,
            parent=self,
        )
        self._task.chunk.connect(self._on_chunk)
        self._task.succeeded.connect(self._on_success)
        self._task.failed.connect(self._on_failure)
        self._task.finished.connect(self._on_task_finished)
        self._task.start()

    def _on_task_finished(self) -> None:
        self.btn_generate.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def _on_chunk(self, text: str) -> None:
        cursor = self.output.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        self.output.setTextCursor(cursor)

    def _on_success(self, result: GenerationResult) -> None:
        self._result = result
        self.output.setHtml(render_result(result, self._palette))
        self._show_quality(result)
        self.btn_regen.setEnabled(True)
        self.btn_copy.setEnabled(True)
        cached = "（缓存）" if result.cached else ""
        self._set_busy(
            False,
            f"完成{cached} · {result.provider}/{result.model} · {result.duration_ms} ms",
        )
        self._refresh_history()

    def _on_failure(self, error: AiError) -> None:
        self.btn_regen.setEnabled(True)
        self.btn_copy.setEnabled(False)
        if error.kind == AiErrorKind.CANCELLED:
            self.output.setHtml(
                f"<p class='warn'>{html.escape(error.user_message)}</p>"
            )
            self._set_busy(False, "已取消")
            return
        self.output.setHtml(f"<p class='warn'>{html.escape(error.user_message)}</p>")
        self.quality_label.setStyleSheet("color: #b45309;")
        self.quality_label.setText(error.user_message)
        self.quality_label.setVisible(True)
        self._set_busy(False, "生成失败")

    def _show_quality(self, result: GenerationResult) -> None:
        report = result.quality
        problems = (
            list(report.errors) + list(report.missing_fields) + list(report.warnings)
        )
        if not problems:
            self.quality_label.setStyleSheet("color: #15803d;")
            self.quality_label.setText("内容校验通过")
        else:
            self.quality_label.setStyleSheet("color: #b45309;")
            self.quality_label.setText("注意：" + "；".join(problems))
        self.quality_label.setVisible(True)

    def _set_busy(self, busy: bool, message: str) -> None:
        self.btn_generate.setEnabled(not busy)
        self.btn_cancel.setEnabled(busy)
        if message:
            self.task_label.setText(message)

    def _cancel(self) -> None:
        if self._task is not None and self._task.isRunning():
            self._task.cancel()
            self.task_label.setText("正在取消…")

    def _copy_result(self) -> None:
        if self._result is None:
            return
        QGuiApplication.clipboard().setText(render_plain(self._result))
        self.task_label.setText("已复制")

    # Connection ---------------------------------------------------------
    def _test_connection(self) -> None:
        if self._call_task is not None and self._call_task.isRunning():
            return
        self.btn_test.setEnabled(False)
        self.status_badge.setText("测试中…")
        self._call_task = AiCallTask(self.ai.test_connection, parent=self)
        self._call_task.succeeded.connect(self._on_connection_ok)
        self._call_task.failed.connect(self._on_connection_failed)
        self._call_task.finished.connect(lambda: self.btn_test.setEnabled(True))
        self._call_task.start()

    def _on_connection_ok(self, result) -> None:
        if result.ok:
            self.status_badge.setText("已连接")
            self.status_badge.setObjectName("BadgeSuccess")
            self.status_badge.style().unpolish(self.status_badge)
            self.status_badge.style().polish(self.status_badge)
            QMessageBox.information(self, "AI 连接", result.detail)
        else:
            self.status_badge.setText("未连接")
            QMessageBox.warning(self, "AI 连接", result.detail)

    def _on_connection_failed(self, error: AiError) -> None:
        self.status_badge.setText("未连接")
        QMessageBox.warning(self, "AI 连接", error.user_message)

    # History ------------------------------------------------------------
    def _refresh_history(self) -> None:
        self.history_list.clear()
        self._history.clear()
        for record in self.ai.history(limit=self._history_limit):
            self._history[record.id] = record
            item = QListWidgetItem(
                f"[{record.kind}] {record.created_at} · {record.provider}/{record.model}"
            )
            item.setData(Qt.ItemDataRole.UserRole, record.id)
            self.history_list.addItem(item)

    def _load_more_history(self) -> None:
        self._history_limit += 20
        self._refresh_history()

    def _on_history_selected(self) -> None:
        items = self.history_list.selectedItems()
        if not items:
            return
        record = self._history.get(int(items[0].data(Qt.ItemDataRole.UserRole)))
        if record is None:
            return
        result = GenerationResult(
            generation_id=record.id,
            kind=GenerationKind(record.kind)
            if record.kind in {k.value for k in GenerationKind}
            else GenerationKind.ARTICLE,
            provider=record.provider,
            model=record.model,
            words=record.words,
            content=record.content,
            quality=_report_from_dict(record.quality),
            cached=record.cached,
            duration_ms=record.duration_ms,
            created_at=record.created_at,
        )
        self.history_view.setHtml(render_result(result, self._palette))

    def _delete_history(self) -> None:
        items = self.history_list.selectedItems()
        if not items:
            return
        self.ai.delete_history(int(items[0].data(Qt.ItemDataRole.UserRole)))
        self._refresh_history()
        self.history_view.clear()

    def _clear_history(self) -> None:
        answer = QMessageBox.question(
            self,
            "清空历史",
            "确定清空全部 AI 生成历史吗？缓存也会一并清除。该操作不可撤销。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.ai.clear_history()
        self.ai.clear_cache()
        self._refresh_history()
        self.history_view.clear()

    # Page refresh -------------------------------------------------------
    def on_theme_changed(self, theme: str) -> None:
        self._palette = palette_for(theme)
        if self._result is not None:
            self.output.setHtml(render_result(self._result, self._palette))

    def refresh(self) -> None:
        self.reload_decks()
        if hasattr(self, "today_panel"):
            self.today_panel.refresh()
        status = self.ai.status()
        model = status.model or (
            "自动选择" if status.provider == "ollama" else "未设置"
        )
        if status.provider == "deepseek":
            key_state = "已保存 Key" if status.key_configured else "未配置 Key"
            self.provider_label.setText(
                f"服务商：DeepSeek · 模型：{model} · {key_state} · {status.secret_warning}"
            )
        else:
            self.provider_label.setText(
                f"服务商：Ollama（{status.base_url}）· 模型：{model}"
            )
        ready = status.provider == "ollama" or status.key_configured
        self.status_badge.setText("就绪" if ready else "未配置")
        self._refresh_history()

    def handle_nav(self, action: str) -> None:
        if action == "history":
            self.tabs.setCurrentIndex(1)
            self._refresh_history()


# Rendering helpers ------------------------------------------------------
def _highlight(text: str, words: list[str]) -> str:
    escaped = html.escape(text)
    for word in sorted({w for w in words if w}, key=len, reverse=True):
        pattern = re.compile(re.escape(word), re.IGNORECASE)
        escaped = pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", escaped)
    return escaped


def _paragraphs(text: str, words: list[str]) -> str:
    parts = [part.strip() for part in (text or "").split("\n\n") if part.strip()]
    return "".join(f"<p class='en'>{_highlight(part, words)}</p>" for part in parts)


def _report_from_dict(data: dict) -> QualityReport:
    return QualityReport(
        ok=bool(data.get("ok", False)),
        missing_words=list(data.get("missing_words", [])),
        missing_fields=list(data.get("missing_fields", [])),
        duplicates=list(data.get("duplicates", [])),
        warnings=list(data.get("warnings", [])),
        errors=list(data.get("errors", [])),
    )


def render_result(result: GenerationResult, palette=None) -> str:
    palette = palette or palette_for("light")
    content = result.content or {}
    words = result.words
    kind = result.kind
    body: list[str] = []
    if kind == GenerationKind.ARTICLE:
        body.append(
            f"<div class='title'>{html.escape(str(content.get('title', 'AI 短文')))}</div>"
        )
        body.append(_paragraphs(str(content.get("text", "")), words))
        if content.get("translation"):
            body.append(
                f"<div class='zh'>{html.escape(str(content['translation']))}</div>"
            )
        explanations = content.get("explanations") or {}
        if isinstance(explanations, dict) and explanations:
            body.append("<p class='muted'>目标词解释</p><ul>")
            for word, note in explanations.items():
                body.append(
                    f"<li><b>{html.escape(str(word))}</b>：{html.escape(str(note))}</li>"
                )
            body.append("</ul>")
    elif kind == GenerationKind.SENTENCE:
        for index, item in enumerate(content.get("sentences") or [], start=1):
            scene = html.escape(str(item.get("scene", "")))
            body.append(
                "<div class='item'>"
                f"<div class='en'>{_highlight(str(item.get('en', '')), words)}</div>"
                f"<div class='zh'>{html.escape(str(item.get('zh', '')))}</div>"
                f"<div class='muted'>#{index} {scene}</div></div>"
            )
    elif kind == GenerationKind.DIALOGUE:
        body.append(
            f"<div class='title'>{html.escape(str(content.get('scene', 'AI 对话')))}</div>"
        )
        for turn in content.get("turns") or []:
            body.append(
                "<div class='turn'>"
                f"<span class='speaker'>{html.escape(str(turn.get('speaker', 'A')))}</span> "
                f"<span class='en'>{_highlight(str(turn.get('en', '')), words)}</span>"
                f"<div class='zh'>{html.escape(str(turn.get('zh', '')))}</div></div>"
            )
    elif kind == GenerationKind.EXERCISE:
        for index, item in enumerate(content.get("exercises") or [], start=1):
            options = "".join(
                f"<li>{html.escape(str(option))}</li>"
                for option in (item.get("options") or [])
            )
            body.append(
                "<div class='item'>"
                f"<b>#{index} [{html.escape(str(item.get('type', '')))}]</b> "
                f"{html.escape(str(item.get('question', '')))}"
                f"<ul>{options}</ul>"
                f"<div class='zh'>答案：{html.escape(str(item.get('answer', '')))}</div>"
                f"<div class='muted'>{html.escape(str(item.get('explanation', '')))}</div></div>"
            )
    else:
        body.append(
            f"<div class='title'>{html.escape(str(content.get('word', '')))}</div>"
        )
        body.append(
            f"<div class='en'>{html.escape(str(content.get('translation', '')))}</div>"
        )
        body.append(
            f"<div class='zh'>{html.escape(str(content.get('explanation', '')))}</div>"
        )
        if content.get("usage_notes"):
            body.append(
                f"<p class='muted'>用法：{html.escape(str(content['usage_notes']))}</p>"
            )
        examples = content.get("examples") or []
        if examples:
            body.append("<p class='muted'>例句</p><ul>")
            for example in examples:
                body.append(f"<li>{html.escape(str(example))}</li>")
            body.append("</ul>")
    meta = (
        f"<p class='muted'>{html.escape(result.provider)}/{html.escape(result.model)}"
    )
    if result.cached:
        meta += " · 缓存"
    meta += "</p>"
    body.append(meta)
    return _target_style(palette) + "".join(body)


def render_plain(result: GenerationResult) -> str:
    content = result.content or {}
    if result.kind == GenerationKind.ARTICLE:
        return f"{content.get('title', '')}\n\n{content.get('text', '')}\n\n{content.get('translation', '')}"
    if result.kind == GenerationKind.SENTENCE:
        return "\n\n".join(
            f"{item.get('en', '')}\n{item.get('zh', '')}"
            for item in content.get("sentences") or []
        )
    if result.kind == GenerationKind.DIALOGUE:
        return "\n\n".join(
            f"{turn.get('speaker', 'A')}: {turn.get('en', '')}\n{turn.get('zh', '')}"
            for turn in content.get("turns") or []
        )
    if result.kind == GenerationKind.EXERCISE:
        return "\n\n".join(
            f"{item.get('question', '')}\n答案: {item.get('answer', '')}"
            for item in content.get("exercises") or []
        )
    return (
        str(content.get("translation", "")) + "\n" + str(content.get("explanation", ""))
    )
