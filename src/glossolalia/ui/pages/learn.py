"""学习页：新词的三档呈现。

流程（v3）：

1. 先只给**词 + 音标 + 发音**，不显示释义；
2. 三个按钮：**不认识 / 模糊 / 认识**；
3. 点"模糊"才展示提示（释义 + 例句 / 完整卡片），然后重新在"认识 / 不认识"里选；
4. 评分映射：不认识 → Again(1)；认识 → Good(3)；**用过提示后点认识 → Hard(2)**，
   因为借助提示想起来的记忆强度本来就弱一些。

复习仍然走「先提问 → 显示答案 → 四档自评」。
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import Qt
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
from glossolalia.services.note_fields import highlight, summarize
from glossolalia.services.review_service import ReviewItem
from glossolalia.ui.card_render import CardRenderer, CardTheme
from glossolalia.ui.card_view import CardView
from glossolalia.ui.pages.base import BasePage
from glossolalia.ui.theme import PAGE_MARGIN_X, palette_for
from glossolalia.ui.widgets import EmptyState, card_frame

_CARD_MAX_WIDTH = 876


def rating_for(*, known: bool, hint_used: bool) -> int:
    """学习页的三档 → 内核评分。

    * 不认识 → Again(1)
    * 认识（没看提示） → Good(3)
    * 认识（看过提示） → Hard(2)：借助提示想起来的记忆强度更弱
    """
    if not known:
        return 1
    return 2 if hint_used else 3


class LearnPage(BasePage):
    title_key = "learn.title"
    subtitle_key = "learn.subtitle"

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._item: ReviewItem | None = None
        self._learned = 0
        self._hint_used = False
        self._has_hint = False
        self._fallback = False
        self._palette = palette_for(context.settings.theme)
        self._renderer: CardRenderer | None = None
        self._build()
        self._install_shortcuts()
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

        self.btn_full = QPushButton(tr("learn.full_card"))
        self.btn_full.setProperty("role", "quiet")
        self.btn_full.setCheckable(True)
        self.btn_full.toggled.connect(self._toggle_full_card)
        top.addWidget(self.btn_full)

        self.btn_audio = QPushButton("▶")
        self.btn_audio.setProperty("role", "quiet")
        self.btn_audio.setToolTip(tr("vocab.play"))
        self.btn_audio.clicked.connect(self._play_audio)
        top.addWidget(self.btn_audio)

        self.counts_label = QLabel("")
        self.counts_label.setObjectName("Meta")
        top.addWidget(self.counts_label)
        self.content.addLayout(top)

        card = card_frame()
        card.setMaximumWidth(_CARD_MAX_WIDTH)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(40, 34, 40, 34)
        card_layout.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.word_label = QLabel("")
        self.word_label.setObjectName("Headword")
        self.word_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.phonetic_label = QLabel("")
        self.phonetic_label.setObjectName("Phonetic")
        texts.addWidget(self.word_label)
        texts.addWidget(self.phonetic_label)
        head.addLayout(texts, 1)
        card_layout.addLayout(head)

        # 提示区：默认隐藏，点「模糊」才出现
        self.hint_box = QWidget()
        hint_layout = QVBoxLayout(self.hint_box)
        hint_layout.setContentsMargins(0, 8, 0, 0)
        hint_layout.setSpacing(8)
        hint_title = QLabel(tr("learn.hint_label"))
        hint_title.setObjectName("Overline")
        hint_layout.addWidget(hint_title)
        self.meaning_label = QLabel("")
        self.meaning_label.setObjectName("Meaning")
        self.meaning_label.setWordWrap(True)
        self.example_label = QLabel("")
        self.example_label.setObjectName("Example")
        self.example_label.setWordWrap(True)
        self.example_label.setTextFormat(Qt.TextFormat.RichText)
        self.browser = CardView()
        self.browser.setVisible(False)
        hint_layout.addWidget(self.meaning_label)
        hint_layout.addWidget(self.example_label)
        hint_layout.addWidget(self.browser)
        self.hint_box.setVisible(False)
        card_layout.addWidget(self.hint_box)

        self.empty_label = EmptyState(tr("learn.empty"))
        self.empty_label.setVisible(False)
        card_layout.addWidget(self.empty_label)
        self._card = card

        center = QHBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.addStretch(1)
        center.addWidget(card, 12, Qt.AlignmentFlag.AlignTop)
        center.addStretch(1)
        self.content.addLayout(center, 1)

        footer = QWidget()
        footer.setObjectName("PageBody")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(0, 8, 0, 20)
        footer_layout.setSpacing(10)

        hint_row = QHBoxLayout()
        hint_row.setContentsMargins(PAGE_MARGIN_X, 0, PAGE_MARGIN_X, 0)
        self.hint_label = QLabel(tr("learn.hint"))
        self.hint_label.setObjectName("Meta")
        self.progress_label = QLabel("")
        self.progress_label.setObjectName("Meta")
        hint_row.addWidget(self.hint_label)
        hint_row.addStretch(1)
        hint_row.addWidget(self.progress_label)
        footer_layout.addLayout(hint_row)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(PAGE_MARGIN_X, 0, PAGE_MARGIN_X, 0)
        buttons.setSpacing(10)
        self.btn_unknown = QPushButton(tr("learn.unknown"))
        self.btn_unknown.setMinimumHeight(56)
        self.btn_unknown.setProperty("role", "rate")
        self.btn_unknown.clicked.connect(lambda: self.answer(known=False))
        self.btn_fuzzy = QPushButton(tr("learn.fuzzy"))
        self.btn_fuzzy.setMinimumHeight(56)
        self.btn_fuzzy.setProperty("role", "rate")
        self.btn_fuzzy.clicked.connect(self.show_hint)
        self.btn_known = QPushButton(tr("learn.known"))
        self.btn_known.setMinimumHeight(56)
        self.btn_known.setProperty("role", "rate")
        self.btn_known.setProperty("emphasis", "good")
        self.btn_known.clicked.connect(lambda: self.answer(known=True))
        for button in (self.btn_unknown, self.btn_fuzzy, self.btn_known):
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
            buttons.addWidget(button, 1)
        footer_layout.addLayout(buttons)
        self._outer.addWidget(footer)

    def _install_shortcuts(self) -> None:
        mappings = (("1", "unknown"), ("2", "hint"), ("3", "known"))
        for key, action in mappings:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda name=action: self._on_key(name))
        play = QShortcut(QKeySequence("Space"), self)
        play.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        play.activated.connect(self._play_audio)

    def _on_key(self, action: str) -> None:
        if self._item is None:
            return
        if action == "unknown":
            self.answer(known=False)
        elif action == "known":
            self.answer(known=True)
        else:
            self.show_hint()

    # Decks ------------------------------------------------------------
    def _choose_deck(self, decks: list[tuple[int, str]]) -> int | None:
        ids = [did for did, _name in decks]
        saved = self.context.settings.review_deck_id
        if saved in ids:
            try:
                counts = self.context.review.counts(saved)
                if counts.new + counts.learning > 0:
                    return saved
            except Exception:  # pragma: no cover - defensive
                pass
        for did, _name in decks:
            try:
                counts = self.context.review.counts(did)
                if counts.new + counts.learning > 0:
                    return did
            except Exception:  # pragma: no cover - defensive
                continue
        return saved if saved in ids else (ids[0] if ids else None)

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
        self._learned = 0
        self.load_next()

    # Flow -------------------------------------------------------------
    def refresh(self) -> None:
        self.reload_decks()
        self.load_next()

    def load_next(self) -> None:
        deck = self._deck_id()
        counts = self.context.review.counts(deck)
        self.counts_label.setText(
            tr("learn.counts", new=counts.new, learning=counts.learning)
        )
        self.progress_label.setText(tr("learn.progress", count=self._learned))

        item = self.context.review.next_item(deck, mode="learn")
        self._item = item
        has_item = item is not None
        self._card.setVisible(True)
        self.empty_label.setVisible(not has_item)
        for button in (self.btn_known, self.btn_unknown, self.btn_fuzzy, self.btn_audio):
            button.setEnabled(has_item)
        self.btn_fuzzy.setVisible(has_item)
        if item is None:
            self._show_placeholder()
            return
        self._render_item(item)

    def _show_placeholder(self) -> None:
        self.word_label.setText("")
        self.phonetic_label.setText("")
        self.hint_box.setVisible(False)
        self.browser.setVisible(False)

    def show_hint(self) -> None:
        """点「模糊」：展开提示，并把按钮收成"认识 / 不认识"。"""
        if self._item is None or not self._has_hint:
            return
        self._hint_used = True
        self.hint_box.setVisible(True)
        self.btn_fuzzy.setVisible(False)
        self._sync_browser()

    def answer(self, *, known: bool) -> None:
        if self._item is None:
            return
        rating = rating_for(known=known, hint_used=self._hint_used)
        if known:
            self._learned += 1
        self.context.review.answer(rating)
        self.load_next()

    # Rendering --------------------------------------------------------
    @property
    def renderer(self) -> CardRenderer:
        if self._renderer is None:
            media_dir = Path(str(self.context.collection.media_dir()))
            media_dir.mkdir(parents=True, exist_ok=True)
            self._renderer = CardRenderer(media_dir)
        return self._renderer

    def _render_item(self, item: ReviewItem) -> None:
        summary = summarize(item.fields)
        word = str(summary["word"] or item.word or "")
        phonetic = str(summary["phonetic"])
        meaning = str(summary["meaning"])
        examples = list(summary["examples"])  # type: ignore[arg-type]

        self.word_label.setText(word or "—")
        self.phonetic_label.setText(phonetic)

        # 每次换卡都回到"只有词"的状态
        self._hint_used = False
        self._has_hint = False
        self._fallback = False
        self.hint_box.setVisible(False)
        self.btn_fuzzy.setVisible(True)
        self.btn_full.blockSignals(True)
        self.btn_full.setChecked(False)
        self.btn_full.blockSignals(False)
        self.browser.setVisible(False)

        if meaning:
            self.meaning_label.setText(meaning)
            self.meaning_label.setVisible(True)
            self._has_hint = True
        else:
            self.meaning_label.setVisible(False)

        if examples:
            color = self._palette.clay_deep
            lines = [
                f'<div style="margin-bottom:6px;">{highlight(text, word, color)}</div>'
                for text in examples
            ]
            self.example_label.setText("\n".join(lines))
            self.example_label.setVisible(True)
            self._has_hint = True
        else:
            self.example_label.setVisible(False)

        if not meaning:
            # 字段结构不常见的卡组（Cloze、驾照）：提示就是答案面
            self._has_hint = True
            self._fallback = True
            self._render_html(item.answer_html)
        self._sync_browser()

        self.btn_fuzzy.setEnabled(self._has_hint)
        self.btn_audio.setVisible(bool(item.audio_files) or self._tts_ok())
        if self.context.settings.audio_autoplay_learn:
            self._play_audio()

    def _render_html(self, html: str) -> None:
        width = max(320, self.browser.content_width())
        theme = CardTheme.from_palette(self._palette)
        self.browser.set_card(self.renderer.render(html, width=width, theme=theme))

    def _sync_browser(self) -> None:
        """答案面只在"点了提示/展开完整卡片"时出现，不能一上来就露答案。"""
        show = self.btn_full.isChecked() or (
            self._fallback and self.hint_box.isVisible()
        )
        self.browser.setVisible(show)

    def _toggle_full_card(self, checked: bool) -> None:
        if self._item is None:
            return
        if checked:
            self._hint_used = True
            self.hint_box.setVisible(True)
            if self.browser.document().isEmpty():
                self._render_html(self._item.answer_html)
        self._sync_browser()

    def _tts_ok(self) -> bool:
        if not self.context.settings.audio_tts_fallback:
            return False
        return self.context.audio.tts_available()

    def _play_audio(self) -> None:
        item = self._item
        if item is None:
            return
        result = self.context.audio.play_for_word(
            item.word,
            fields=item.fields,
            allow_tts=self._tts_ok(),
        )
        if result == "none":
            self.btn_audio.setToolTip(tr("learn.audio_unavailable"))

    def on_theme_changed(self, theme: str) -> None:
        self._palette = palette_for(theme)
        if self._item is not None:
            self._render_item(self._item)
