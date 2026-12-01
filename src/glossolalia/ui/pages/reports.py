"""Learning reports built entirely from real revlog/cards data."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
)

from glossolalia.config.i18n import tr
from glossolalia.ui.ai.worker import AiCallTask
from glossolalia.ui.charts import AccuracyLineChart, Series, StackedBarChart
from glossolalia.ui.pages.base import BasePage
from glossolalia.ui.theme import palette_for
from glossolalia.ui.widgets import (
    Badge,
    GoalBar,
    MetricCell,
    card_frame,
    vline,
)

STAGE_LABELS = {
    "new": "新学",
    "learning": "学习中",
    "review": "待复习",
    "familiar": "相对熟悉",
    "mastered": "高掌握度",
}


class ReportsPage(BasePage):
    title_key = "reports.title"
    subtitle_key = "reports.subtitle"

    def __init__(self, context, navigate=None, parent=None) -> None:
        super().__init__(context, navigate, parent)
        self._call_task: AiCallTask | None = None
        self._palette = palette_for(context.settings.theme)
        self._build()

    def _build(self) -> None:
        body = self.content
        self.header.action_layout.addWidget(Badge(tr("reports.real_data"), "success"))
        refresh = QPushButton(tr("common.refresh"))
        refresh.clicked.connect(self.refresh)
        self.header.action_layout.addWidget(refresh)

        kpi = QHBoxLayout()
        kpi.setSpacing(0)
        self.card_words = MetricCell(tr("reports.today_words"))
        self.card_reviews = MetricCell(tr("reports.today_reviews"))
        self.card_accuracy = MetricCell(tr("reports.accuracy"))
        self.card_streak = MetricCell(tr("reports.streak"))
        for index, cell in enumerate(
            (self.card_words, self.card_reviews, self.card_accuracy, self.card_streak)
        ):
            cell.layout().setContentsMargins(0, 4, 24, 8)
            kpi.addWidget(cell, 1)
            if index < 3:
                kpi.addWidget(vline())
        body.addLayout(kpi)

        goals_card = card_frame()
        goals_layout = QVBoxLayout(goals_card)
        goals_layout.setContentsMargins(18, 14, 18, 14)
        goals_layout.setSpacing(8)
        goals_title = QLabel(tr("reports.goals"))
        goals_title.setObjectName("SectionTitle")
        goals_layout.addWidget(goals_title)
        bars = QHBoxLayout()
        bars.setSpacing(18)
        self.goal_new = GoalBar()
        self.goal_review = GoalBar()
        self.goal_minutes = GoalBar()
        self.goal_week = GoalBar()
        for bar, label in (
            (self.goal_new, tr("dashboard.goal_new")),
            (self.goal_review, tr("dashboard.goal_review")),
            (self.goal_minutes, tr("dashboard.goal_minutes")),
            (self.goal_week, tr("dashboard.goal_week")),
        ):
            box = QVBoxLayout()
            caption = QLabel(label)
            caption.setObjectName("Muted")
            box.addWidget(caption)
            box.addWidget(bar)
            bars.addLayout(box, 1)
        goals_layout.addLayout(bars)
        body.addWidget(goals_card)

        summary_card = card_frame()
        summary_layout = QVBoxLayout(summary_card)
        summary_layout.setContentsMargins(18, 14, 18, 14)
        summary_layout.setSpacing(8)
        summary_header = QHBoxLayout()
        summary_title = QLabel(tr("reports.ai_summary"))
        summary_title.setObjectName("SectionTitle")
        self.btn_ai_summary = QPushButton(tr("reports.ai_generate"))
        self.btn_ai_summary.clicked.connect(self._generate_ai_summary)
        summary_header.addWidget(summary_title)
        summary_header.addStretch(1)
        summary_header.addWidget(self.btn_ai_summary)
        summary_hint = QLabel(tr("reports.ai_summary_hint"))
        summary_hint.setObjectName("Muted")
        summary_hint.setWordWrap(True)
        self.ai_summary_view = QTextBrowser()
        self.ai_summary_view.setMinimumHeight(90)
        self.ai_summary_view.setVisible(False)
        summary_layout.addLayout(summary_header)
        summary_layout.addWidget(summary_hint)
        summary_layout.addWidget(self.ai_summary_view)
        body.addWidget(summary_card)

        self.empty_label = QLabel(tr("reports.empty"))
        self.empty_label.setObjectName("EmptyState")
        self.empty_label.setVisible(False)
        body.addWidget(self.empty_label)

        daily_card = card_frame()
        daily_layout = QVBoxLayout(daily_card)
        daily_layout.setContentsMargins(18, 14, 18, 10)
        daily_title = QLabel(tr("reports.daily"))
        daily_title.setObjectName("SectionTitle")
        self.daily_chart = StackedBarChart()
        self.daily_chart.set_empty_text(tr("reports.empty"))
        daily_layout.addWidget(daily_title)
        daily_layout.addWidget(self.daily_chart, 1)
        body.addWidget(daily_card, 1)

        trends = QHBoxLayout()
        trends.setSpacing(14)
        weekly_card = card_frame()
        weekly_layout = QVBoxLayout(weekly_card)
        weekly_layout.setContentsMargins(18, 14, 18, 10)
        weekly_title = QLabel(tr("reports.weekly"))
        weekly_title.setObjectName("SectionTitle")
        self.weekly_chart = StackedBarChart()
        self.weekly_chart.set_empty_text(tr("reports.empty"))
        weekly_layout.addWidget(weekly_title)
        weekly_layout.addWidget(self.weekly_chart, 1)
        trends.addWidget(weekly_card, 1)

        monthly_card = card_frame()
        monthly_layout = QVBoxLayout(monthly_card)
        monthly_layout.setContentsMargins(18, 14, 18, 10)
        monthly_title = QLabel(tr("reports.monthly"))
        monthly_title.setObjectName("SectionTitle")
        self.monthly_chart = StackedBarChart()
        self.monthly_chart.set_empty_text(tr("reports.empty"))
        monthly_layout.addWidget(monthly_title)
        monthly_layout.addWidget(self.monthly_chart, 1)
        trends.addWidget(monthly_card, 1)
        body.addLayout(trends)

        accuracy_card = card_frame()
        accuracy_layout = QVBoxLayout(accuracy_card)
        accuracy_layout.setContentsMargins(18, 14, 18, 10)
        accuracy_title = QLabel(tr("reports.accuracy_trend"))
        accuracy_title.setObjectName("SectionTitle")
        self.accuracy_chart = AccuracyLineChart()
        self.accuracy_chart.set_empty_text(tr("reports.empty"))
        accuracy_layout.addWidget(accuracy_title)
        accuracy_layout.addWidget(self.accuracy_chart, 1)
        body.addWidget(accuracy_card)

        deck_card = card_frame()
        deck_layout = QVBoxLayout(deck_card)
        deck_layout.setContentsMargins(18, 14, 18, 10)
        deck_title = QLabel(tr("reports.deck_table"))
        deck_title.setObjectName("SectionTitle")
        self.deck_table = QTableWidget(0, 7)
        self.deck_table.setHorizontalHeaderLabels(
            [
                tr("reports.deck"),
                tr("reports.cards"),
                tr("reports.new"),
                tr("reports.learning"),
                tr("reports.review"),
                tr("reports.due"),
                tr("reports.accuracy"),
            ]
        )
        header = self.deck_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for index in range(1, 7):
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.ResizeToContents)
        self.deck_table.verticalHeader().setVisible(False)
        self.deck_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.deck_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.deck_table.setMinimumHeight(170)
        deck_layout.addWidget(deck_title)
        deck_layout.addWidget(self.deck_table)
        body.addWidget(deck_card)

        mastery_card = card_frame()
        mastery_layout = QVBoxLayout(mastery_card)
        mastery_layout.setContentsMargins(18, 14, 18, 14)
        mastery_title = QLabel(tr("reports.mastery"))
        mastery_title.setObjectName("SectionTitle")
        self.mastery_row = QHBoxLayout()
        self.mastery_labels: dict[str, QLabel] = {}
        for key, label in STAGE_LABELS.items():
            box = QVBoxLayout()
            value = QLabel("0")
            value.setObjectName("StatValue")
            caption = QLabel(label)
            caption.setObjectName("Muted")
            box.addWidget(value)
            box.addWidget(caption)
            self.mastery_labels[key] = value
            self.mastery_row.addLayout(box, 1)
        mastery_layout.addWidget(mastery_title)
        mastery_layout.addLayout(self.mastery_row)
        body.addWidget(mastery_card)
        body.addStretch(1)

    # Data --------------------------------------------------------------
    def refresh(self) -> None:
        analytics = self.context.analytics
        today = analytics.today_stats()
        series = analytics.series(14)
        accuracy_series = analytics.series(30)
        weekly = analytics.weekly(12)
        monthly = analytics.monthly(12)
        goals = analytics.goals_progress()
        decks = analytics.deck_stats()
        mastery = analytics.mastery_distribution()

        self.card_words.set_value(str(today.words), f"新 {today.new_words}")
        self.card_reviews.set_value(str(today.review_words), f"{today.answers} 次作答")
        self.card_accuracy.set_value(
            f"{int(today.accuracy * 100)}%" if today.accuracy is not None else "—",
            f"{today.correct}/{today.answers}",
        )
        self.card_streak.set_value(str(analytics.streak()), tr("common.days"))

        self.goal_new.set_progress(
            int(goals["new_words"]["done"]), int(goals["new_words"]["goal"])
        )
        self.goal_review.set_progress(
            int(goals["review_words"]["done"]), int(goals["review_words"]["goal"])
        )
        self.goal_minutes.set_progress(
            int(goals["minutes"]["done"]), int(goals["minutes"]["goal"])
        )
        self.goal_week.set_progress(
            int(goals["week_words"]["done"]), int(goals["week_words"]["goal"])
        )

        totals = analytics.totals()
        self.empty_label.setVisible(totals["reviews"] == 0)

        for chart in (
            self.daily_chart,
            self.weekly_chart,
            self.monthly_chart,
            self.accuracy_chart,
        ):
            chart.set_theme(self.context.settings.theme)

        self.daily_chart.set_data(
            [day.date.strftime("%m-%d") for day in series.days],
            [
                Series(
                    tr("reports.new"),
                    [float(day.new_words) for day in series.days],
                    self._palette.clay,
                ),
                Series(
                    tr("reports.review"),
                    [float(day.review_words) for day in series.days],
                    self._palette.kraft,
                ),
            ],
        )
        self.weekly_chart.set_data(
            [str(item["week_start"])[5:] for item in weekly],
            [
                Series(
                    tr("reports.new"),
                    [float(item["new_words"]) for item in weekly],
                    self._palette.clay,
                ),
                Series(
                    tr("reports.review"),
                    [float(item["review_words"]) for item in weekly],
                    self._palette.kraft,
                ),
            ],
        )
        self.monthly_chart.set_data(
            [f"{int(item['year'])}-{int(item['month']):02d}" for item in monthly],
            [
                Series(
                    tr("reports.new"),
                    [float(item["new_words"]) for item in monthly],
                    self._palette.clay,
                ),
                Series(
                    tr("reports.review"),
                    [float(item["review_words"]) for item in monthly],
                    self._palette.kraft,
                ),
            ],
        )
        self.accuracy_chart.set_data(
            [day.date.strftime("%m-%d") for day in accuracy_series.days],
            [day.accuracy for day in accuracy_series.days],
        )

        self._fill_decks(decks)
        for key, label in self.mastery_labels.items():
            label.setText(str(mastery.get(key, 0)))

    def on_theme_changed(self, theme: str) -> None:
        self._palette = palette_for(theme)
        for chart in (
            self.daily_chart,
            self.weekly_chart,
            self.monthly_chart,
            self.accuracy_chart,
        ):
            chart.set_theme(theme)
        self.refresh()

    def _stats_text(self) -> str:
        analytics = self.context.analytics
        today = analytics.today_stats()
        week = analytics.week_totals()
        mastery = analytics.mastery_distribution()
        weak = self.context.training.weak_words(limit=5)
        accuracy = (
            f"{int(today.accuracy * 100)}%" if today.accuracy is not None else "无作答"
        )
        week_accuracy = (
            f"{int(week['correct'] / week['answers'] * 100)}%"
            if week["answers"]
            else "无作答"
        )
        weak_text = "、".join(f"{item.word}({item.score})" for item in weak) or "无"
        return (
            f"今日：学习 {today.words} 个单词（新词 {today.new_words}，复习 {today.review_words}），"
            f"作答 {today.answers} 次，正确率 {accuracy}，用时 {today.seconds // 60} 分钟。\n"
            f"连续学习 {analytics.streak()} 天。近 7 天：学习 {week['words']} 个单词"
            f"（新词 {week['new_words']}，复习 {week['review_words']}），正确率 {week_accuracy}。\n"
            f"掌握分布：新学 {mastery.get('new', 0)}，学习中 {mastery.get('learning', 0)}，"
            f"待复习 {mastery.get('review', 0)}，相对熟悉 {mastery.get('familiar', 0)}，"
            f"高掌握度 {mastery.get('mastered', 0)}。\n"
            f"薄弱词前 5：{weak_text}。"
        )

    def _generate_ai_summary(self) -> None:
        if self._call_task is not None and self._call_task.isRunning():
            return
        self.btn_ai_summary.setEnabled(False)
        self.btn_ai_summary.setText(tr("reports.ai_generating"))
        text = self._stats_text()
        self._call_task = AiCallTask(
            lambda: self.context.ai.summarize_learning(text), parent=self
        )
        self._call_task.succeeded.connect(self._on_ai_summary)
        self._call_task.failed.connect(self._on_ai_summary_failed)
        self._call_task.finished.connect(self._reset_ai_button)
        self._call_task.start()

    def _reset_ai_button(self) -> None:
        self.btn_ai_summary.setEnabled(True)
        self.btn_ai_summary.setText("生成 AI 总结")

    def _on_ai_summary(self, text: str) -> None:
        self.ai_summary_view.setPlainText(text)
        self.ai_summary_view.setVisible(True)

    def _on_ai_summary_failed(self, error) -> None:
        self.ai_summary_view.setPlainText(getattr(error, "user_message", str(error)))
        self.ai_summary_view.setVisible(True)

    def _fill_decks(self, decks: list[dict]) -> None:
        if not decks:
            self.deck_table.setRowCount(1)
            self.deck_table.setItem(0, 0, QTableWidgetItem(tr("reports.no_decks")))
            return
        self.deck_table.setRowCount(len(decks))
        for row, deck in enumerate(decks):
            accuracy = deck["accuracy"]
            values = [
                str(deck["name"]),
                str(deck["cards"]),
                str(deck["new"]),
                str(deck["learning"]),
                str(deck["review"]),
                str(deck["due"]),
                f"{int(accuracy * 100)}%" if accuracy is not None else "—",
            ]
            for column, value in enumerate(values):
                self.deck_table.setItem(row, column, QTableWidgetItem(value))
