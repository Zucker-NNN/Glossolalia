"""Review page.

The scheduler is the core's: this page only renders the card, shows the four
answer buttons with the intervals core computed, and forwards the chosen
rating.  Ratings are sent through ``ReviewService`` which calls
``col.sched.answerCard`` — no scheduling logic lives in the UI.

布局要点（v2）：

* 卡片放在一张"纸面"里，宽度随窗口自适应、上限 876px；
* ``CardView`` 的高度等于文档高度，滚动条只有页面这一层；
* 评分区固定在页面底部，长卡片滚动时不会跟着滚走。
"""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from glossolalia.config.i18n import tr
from glossolalia.services.review_service import ReviewItem
from glossolalia.ui.card_render import CardRenderer, CardTheme
from glossolalia.ui.card_view import CardView
from glossolalia.ui.pages.base import BasePage
from glossolalia.ui.theme import PAGE_MARGIN_X, palette_for
from glossolalia.ui.widgets import EmptyState, card_frame

_RATING_KEYS = ("review.again", "review.hard", "review.good", "review.easy")
_CARD_MAX_WIDTH = 876
_REFLOW_THRESHOLD = 40


class ReviewPage(BasePage):
    title_key = "review.title"
    subtitle_key = "review.subtitle"

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._item: ReviewItem | None = None
        self._showing_answer = False
        self._palette = palette_for(context.settings.theme)
        self._renderer: CardRenderer | None = None
        self._rendered_width = 0
        self._started_at = 0.0
        self._build()
        self._install_shortcuts()
        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._tick)
        self._reflow = QTimer(self)
        self._reflow.setSingleShot(True)
        self._reflow.setInterval(180)
        self._reflow.timeout.connect(self._rerender_if_needed)
        self.reload_decks()

    # UI ---------------------------------------------------------------
    def _build(self) -> None:
        top = QHBoxLayout()
        top.setSpacing(12)
        deck_label = QLabel(tr("review.deck"))
        deck_label.setObjectName("Overline")
        top.addWidget(deck_label)

        self.deck_combo = QComboBox()
        self.deck_combo.setMinimumWidth(200)
        self.deck_combo.setMaximumWidth(320)
        self.deck_combo.currentIndexChanged.connect(self._on_deck_changed)
        top.addWidget(self.deck_combo)
        top.addStretch(1)

        self.btn_audio = QPushButton(tr("review.play_audio"))
        self.btn_audio.setProperty("role", "quiet")
        self.btn_audio.clicked.connect(self._play_audio)
        self.btn_audio.setVisible(False)
        top.addWidget(self.btn_audio)

        self.counts_label = QLabel("")
        self.counts_label.setObjectName("Meta")
        top.addWidget(self.counts_label)
        self.content.addLayout(top)

        card = card_frame()
        card.setMaximumWidth(_CARD_MAX_WIDTH)
        # 纸面贴合内容高度：正面卡片短的时候不要拉出一片空白
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(40, 34, 40, 34)
        card_layout.setSpacing(0)
        self.browser = CardView()
        card_layout.addWidget(self.browser)
        self.empty_label = EmptyState(tr("review.none"))
        self.empty_label.setVisible(False)
        card_layout.addWidget(self.empty_label)
        self._card = card

        center = QHBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.addStretch(1)
        center.addWidget(card, 12, Qt.AlignmentFlag.AlignTop)
        center.addStretch(1)
        self.content.addLayout(center, 1)

        # 固定底部操作区（不在滚动区内）
        footer = QWidget()
        footer.setObjectName("PageBody")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(0, 8, 0, 20)
        footer_layout.setSpacing(10)

        hint_row = QHBoxLayout()
        hint_row.setContentsMargins(PAGE_MARGIN_X, 0, PAGE_MARGIN_X, 0)
        hint_row.setSpacing(12)
        self.hint_label = QLabel(tr("review.hint"))
        self.hint_label.setObjectName("Meta")
        self.status_label = QLabel("")
        self.status_label.setObjectName("Meta")
        self.status_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        hint_row.addWidget(self.hint_label)
        hint_row.addStretch(1)
        hint_row.addWidget(self.status_label)
        footer_layout.addLayout(hint_row)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(PAGE_MARGIN_X, 0, PAGE_MARGIN_X, 0)
        buttons.setSpacing(10)

        self.btn_show = QPushButton(tr("review.show_answer"))
        self.btn_show.setProperty("role", "primary")
        self.btn_show.setMinimumHeight(52)
        self.btn_show.clicked.connect(self.show_answer)
        buttons.addWidget(self.btn_show)

        self.rating_row = QHBoxLayout()
        self.rating_row.setSpacing(10)
        self.rating_buttons: list[QPushButton] = []
        for index in range(4):
            button = QPushButton(tr(_RATING_KEYS[index]))
            button.setMinimumHeight(62)
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
            button.setProperty("role", "rate")
            if index == 2:
                button.setProperty("emphasis", "good")
            button.clicked.connect(
                lambda _checked=False, ease=index + 1: self.answer(ease)
            )
            self.rating_row.addWidget(button, 1)
            self.rating_buttons.append(button)
        self._rating_container = QWidget()
        self._rating_container.setLayout(self.rating_row)
        self._rating_container.setVisible(False)
        buttons.addWidget(self._rating_container, 1)

        footer_layout.addLayout(buttons)
        self._outer.addWidget(footer)

    def _install_shortcuts(self) -> None:
        for key in ("Space", "Return"):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self._on_space)
        for number in ("1", "2", "3", "4"):
            shortcut = QShortcut(QKeySequence(number), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda n=int(number): self._on_number(n))

    def _on_space(self) -> None:
        if self._item is not None and not self._showing_answer:
            self.show_answer()

    def _on_number(self, number: int) -> None:
        if self._item is not None and self._showing_answer:
            self.answer(number)

    # Decks ------------------------------------------------------------
    def _choose_deck(self, decks: list[tuple[int, str]]) -> int | None:
        ids = [did for did, _name in decks]
        saved = self.context.settings.review_deck_id
        if saved in ids:
            return saved
        for did, _name in decks:
            try:
                if self.context.review.counts(did).total_pending > 0:
                    return did
            except Exception:  # pragma: no cover - defensive
                continue
        try:
            return int(self.context.collection.default_deck_id())
        except Exception:  # pragma: no cover
            return ids[0] if ids else None

    def reload_decks(self) -> None:
        decks = self.context.collection.list_decks()
        current = self._choose_deck(decks)
        self.deck_combo.blockSignals(True)
        self.deck_combo.clear()
        for did, name in decks:
            self.deck_combo.addItem(name, did)
        if current:
            index = self.deck_combo.findData(current)
            if index >= 0:
                self.deck_combo.setCurrentIndex(index)
        self.deck_combo.blockSignals(False)

    def _deck_id(self) -> int | None:
        data = self.deck_combo.currentData()
        return int(data) if data else None

    def _on_deck_changed(self) -> None:
        deck = self._deck_id()
        if deck:
            self.context.update_settings(
                replace(self.context.settings, review_deck_id=deck)
            )
        self._item = None
        self.load_next()

    # Flow -------------------------------------------------------------
    def refresh(self) -> None:
        self.reload_decks()
        self.load_next()

    def load_next(self) -> None:
        deck = self._deck_id()
        counts = self.context.review.counts(deck)
        self.counts_label.setText(tr("review.due_only", review=counts.review))
        item = self.context.review.next_item(deck, mode="review")
        self._item = item
        self._showing_answer = False
        self._rating_container.setVisible(False)
        self.btn_show.setVisible(item is not None)
        self.empty_label.setVisible(item is None)
        self.browser.setVisible(item is not None)
        self.btn_audio.setVisible(bool(item and item.audio_files))

        if item is None:
            self.browser.set_card("")
            self.status_label.setText(tr("review.done"))
            self._clock.stop()
            return

        self._started_at = time.time()
        self._clock.start()
        self._tick()
        self._render(item.question_html)
        if self.context.settings.audio_autoplay_review:
            self._play_audio()

    def show_answer(self) -> None:
        if self._item is None:
            return
        self._showing_answer = True
        self._render(self._item.answer_html)
        self.btn_show.setVisible(False)
        self._rating_container.setVisible(True)
        for index, button in enumerate(self.rating_buttons):
            label = tr(_RATING_KEYS[index])
            interval = (
                self._item.labels[index] if index < len(self._item.labels) else ""
            )
            button.setText(f"{label}\n{interval}" if interval else label)

    def answer(self, ease: int) -> None:
        if self._item is None or not self._showing_answer:
            return
        self.context.review.answer(ease)
        self.load_next()

    # Rendering --------------------------------------------------------
    @property
    def renderer(self) -> CardRenderer:
        if self._renderer is None:
            media_dir = Path(str(self.context.collection.media_dir()))
            media_dir.mkdir(parents=True, exist_ok=True)
            self._renderer = CardRenderer(media_dir)
        return self._renderer

    def _render(self, html: str) -> None:
        width = self.browser.content_width()
        self._rendered_width = width
        theme = CardTheme.from_palette(self._palette)
        self.browser.set_card(self.renderer.render(html, width=width, theme=theme))

    def _rerender_if_needed(self) -> None:
        if self._item is None:
            return
        width = self.browser.content_width()
        if abs(width - self._rendered_width) < _REFLOW_THRESHOLD:
            return
        self._render(
            self._item.answer_html if self._showing_answer else self._item.question_html
        )

    def on_theme_changed(self, theme: str) -> None:
        self._palette = palette_for(theme)
        if self._item is not None:
            self._render(
                self._item.answer_html
                if self._showing_answer
                else self._item.question_html
            )

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._reflow.start()

    def _tick(self) -> None:
        if not self._started_at:
            return
        elapsed = int(time.time() - self._started_at)
        self.status_label.setText(
            tr("review.time", time=f"{elapsed // 60:02d}:{elapsed % 60:02d}")
        )

    # Helpers ----------------------------------------------------------
    def _play_audio(self) -> None:
        if not self._item:
            return
        for name in self._item.audio_files:
            if self.context.audio.play_file(name):
                return
