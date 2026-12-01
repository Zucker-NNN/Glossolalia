"""首页：两个入口 + 一句语境。

设计目标只有一个——**点进来就知道今天该做什么**：

* 上面两张卡片：学习新词 / 复习，各自显示待办数量和入口按钮；
* 中间一行账本：今日学习、今日复习、待复习、连续天数；
* 下面一行：语境入口 + 最近学习。

原来的 14 天曲线和目标进度挪去「学习报告」，首页不做数据看板。
"""

from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from glossolalia.config.i18n import tr
from glossolalia.ui.pages.base import BasePage
from glossolalia.ui.theme import palette_for
from glossolalia.ui.widgets import (
    Meta,
    MetricCell,
    Overline,
    card_frame,
    hline,
    ledger_frame,
    vline,
)

_RATING_LABELS = ("review.again", "review.hard", "review.good", "review.easy")


class DashboardPage(BasePage):
    title_key = "dashboard.title"
    subtitle_key = ""

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._palette = palette_for(context.settings.theme)
        self.header.subtitle_label.setVisible(True)
        self._build()

    # UI ---------------------------------------------------------------
    def _build(self) -> None:
        self.btn_learn_top = QPushButton(tr("dashboard.learn_action"))
        self.btn_learn_top.setProperty("role", "primary")
        self.btn_learn_top.clicked.connect(lambda: self.navigate("learn"))
        self.header.action_layout.addWidget(self.btn_learn_top)

        actions = QHBoxLayout()
        actions.setSpacing(16)
        self.card_learn, self.value_learn = self._action_card(
            tr("dashboard.learn_title"),
            tr("dashboard.learn_hint"),
            tr("dashboard.learn_action"),
            "primary",
            lambda: self.navigate("learn"),
        )
        self.card_review, self.value_review = self._action_card(
            tr("dashboard.review_title"),
            tr("dashboard.review_hint"),
            tr("dashboard.quick_start"),
            "ghost",
            lambda: self.navigate("review"),
        )
        actions.addWidget(self.card_learn, 1)
        actions.addWidget(self.card_review, 1)
        self.content.addLayout(actions)

        ledger = ledger_frame()
        ledger_layout = QHBoxLayout(ledger)
        ledger_layout.setContentsMargins(0, 0, 0, 0)
        ledger_layout.setSpacing(0)
        self.cell_studied = MetricCell(tr("dashboard.today_studied"))
        self.cell_reviews = MetricCell(tr("dashboard.today_reviews"))
        self.cell_due = MetricCell(tr("dashboard.due"))
        self.cell_streak = MetricCell(tr("dashboard.streak"))
        for index, cell in enumerate(
            (self.cell_studied, self.cell_reviews, self.cell_due, self.cell_streak)
        ):
            ledger_layout.addWidget(cell, 1)
            if index < 3:
                ledger_layout.addWidget(vline())
        self.content.addWidget(ledger)

        bottom = QHBoxLayout()
        bottom.setSpacing(16)
        bottom.addWidget(self._build_context_card(), 2)
        bottom.addWidget(self._build_recent_card(), 3)
        self.content.addLayout(bottom)
        self.content.addStretch(1)

    def _action_card(
        self, title: str, hint: str, action: str, role: str, slot
    ) -> tuple[QFrame, QLabel]:
        card = card_frame()
        card.setMinimumHeight(140)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(4)
        layout.addWidget(Overline(title))

        value = QLabel("0")
        value.setObjectName("StatValue")
        layout.addWidget(value)

        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(Meta(hint))
        row.addStretch(1)
        button = QPushButton(action)
        button.setProperty("role", role)
        button.clicked.connect(slot)
        row.addWidget(button)
        layout.addLayout(row)
        layout.addStretch(1)
        return card, value

    def _build_context_card(self) -> QWidget:
        card = card_frame()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(8)
        layout.addWidget(Overline(tr("dashboard.context_card")))
        hint = QLabel(tr("dashboard.context_hint"))
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch(1)
        open_button = QPushButton(tr("context.title"))
        open_button.clicked.connect(lambda: self.navigate("context"))
        layout.addWidget(open_button)
        return card

    def _build_recent_card(self) -> QWidget:
        card = card_frame()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(26, 22, 26, 14)
        layout.setSpacing(0)
        layout.addWidget(Overline(tr("dashboard.recent")))
        layout.addSpacing(10)
        self._recent_box = QVBoxLayout()
        self._recent_box.setSpacing(0)
        layout.addLayout(self._recent_box)
        layout.addStretch(1)
        return card

    # Data --------------------------------------------------------------
    def refresh(self) -> None:
        today = self.context.analytics.today()
        new, learning, review = self.context.analytics.pending_global()
        streak = self.context.analytics.streak()

        self.header.set_texts(
            tr(self.title_key),
            tr(
                "dashboard.meta",
                date=datetime.now().strftime("%Y-%m-%d"),
                streak=streak,
            ),
        )

        self.value_learn.setText(str(new + learning))
        self.value_review.setText(str(review))

        self.cell_studied.set_value(str(today.studied), tr("common.today"))
        self.cell_reviews.set_value(str(today.reviews), f"{today.seconds // 60} min")
        self.cell_due.set_value(str(review), tr("dashboard.review_hint"))
        self.cell_streak.set_value(str(streak), tr("common.days"))

        self._render_recent()

    def _render_recent(self) -> None:
        while self._recent_box.count():
            item = self._recent_box.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        activities = self.context.analytics.recent_activity(6)
        if not activities:
            empty = Meta(tr("dashboard.recent_empty"))
            empty.setAlignment(Qt.AlignmentFlag.AlignLeft)
            self._recent_box.addWidget(empty)
            return

        for index, activity in enumerate(activities):
            if index:
                self._recent_box.addWidget(hline())
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 8, 0, 8)
            row_layout.setSpacing(12)
            word = QLabel(activity.word)
            row_layout.addWidget(word, 1)
            rating = _RATING_LABELS[min(max(activity.rating, 1), 4) - 1]
            row_layout.addWidget(Meta(tr(rating)))
            when = datetime.fromtimestamp(activity.timestamp_ms / 1000).strftime(
                "%m-%d %H:%M"
            )
            row_layout.addWidget(Meta(when))
            self._recent_box.addWidget(row)

    def on_theme_changed(self, theme: str) -> None:
        self._palette = palette_for(theme)
