"""Reusable widgets implementing the Glossolalia design system (v2).

设计语言：纸面（``Card``）、发丝线（``HLine`` / ``VRule``）、
等宽元信息（``Meta`` / ``Overline``）、衬线数字（``StatValue``）。
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from glossolalia.ui.theme import MONO_STACK, Palette, font_from_stack, palette_for


def card_frame(parent: QWidget | None = None) -> QFrame:
    frame = QFrame(parent)
    frame.setObjectName("Card")
    frame.setFrameShape(QFrame.Shape.NoFrame)
    return frame


def ledger_frame(parent: QWidget | None = None) -> QFrame:
    frame = QFrame(parent)
    frame.setObjectName("Ledger")
    frame.setFrameShape(QFrame.Shape.NoFrame)
    return frame


def hline() -> QFrame:
    line = QFrame()
    line.setObjectName("HLine")
    line.setFrameShape(QFrame.Shape.HLine)
    return line


def vline() -> QFrame:
    line = QFrame()
    line.setObjectName("VRule")
    line.setFrameShape(QFrame.Shape.VLine)
    return line


def label(text: str, role: str) -> QLabel:
    item = QLabel(text)
    item.setObjectName(role)
    return item


class Overline(QLabel):
    """等宽小标签：分组名、字段名。"""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("Overline")


class Meta(QLabel):
    """等宽元信息：计数、时间、快捷键。"""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("Meta")


class PageHeader(QWidget):
    """页面标题（衬线）+ 元信息（等宽）+ 通栏发丝线。"""

    def __init__(
        self, title: str, subtitle: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(16)

        text_box = QVBoxLayout()
        text_box.setSpacing(3)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("PageTitle")
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("PageSubtitle")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.subtitle_label.setVisible(bool(subtitle))
        text_box.addWidget(self.title_label)
        text_box.addWidget(self.subtitle_label)
        top.addLayout(text_box, 1)

        self.action_layout = QHBoxLayout()
        self.action_layout.setSpacing(8)
        self.action_layout.setContentsMargins(0, 0, 0, 4)
        top.addLayout(self.action_layout, 0)
        layout.addLayout(top)
        layout.addSpacing(12)
        layout.addWidget(hline())

    def set_texts(self, title: str, subtitle: str = "") -> None:
        self.title_label.setText(title)
        self.subtitle_label.setText(subtitle)
        self.subtitle_label.setVisible(bool(subtitle))


class MetricCell(QWidget):
    """账本单元格：等宽标签 + 衬线数字 + 等宽说明。"""

    def __init__(
        self,
        title: str,
        value: str = "0",
        hint: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.setSpacing(3)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("StatTitle")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("StatValue")
        self.hint_label = QLabel(hint)
        self.hint_label.setObjectName("StatHint")
        self.hint_label.setVisible(bool(hint))
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.hint_label)
        layout.addStretch(1)

    def set_value(self, value: str, hint: str = "") -> None:
        self.value_label.setText(value)
        self.hint_label.setText(hint)
        self.hint_label.setVisible(bool(hint))


class StatCard(QFrame):
    """Compact KPI tile used on the reports page."""

    def __init__(
        self,
        title: str,
        value: str = "0",
        hint: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(96)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(3)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("StatTitle")
        self.value_label = QLabel(value)
        self.value_label.setObjectName("StatValue")
        self.hint_label = QLabel(hint)
        self.hint_label.setObjectName("StatHint")
        self.hint_label.setVisible(bool(hint))
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.hint_label)
        layout.addStretch(1)

    def set_value(self, value: str, hint: str = "") -> None:
        self.value_label.setText(value)
        self.hint_label.setText(hint)
        self.hint_label.setVisible(bool(hint))


class Badge(QLabel):
    def __init__(
        self, text: str, tone: str = "default", parent: QWidget | None = None
    ) -> None:
        super().__init__(text, parent)
        self.setObjectName(
            {"success": "BadgeSuccess", "warning": "BadgeWarning"}.get(tone, "Badge")
        )
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


class EmptyState(QWidget):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 48, 0, 48)
        label = QLabel(text)
        label.setObjectName("EmptyState")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)


class GoalBar(QWidget):
    """Daily goal progress with a caption row."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.caption = QLabel("")
        self.caption.setObjectName("Muted")
        self.percent = QLabel("0%")
        self.percent.setObjectName("Meta")
        row.addWidget(self.caption)
        row.addStretch(1)
        row.addWidget(self.percent)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setMaximum(100)
        self.bar.setFixedHeight(4)
        layout.addLayout(row)
        layout.addWidget(self.bar)

    def set_progress(self, done: int, goal: int) -> None:
        if goal <= 0:
            self.bar.setValue(0)
            self.percent.setText("—")
            self.caption.setText(f"{done} / —")
            return
        pct = min(100, int(done * 100 / goal))
        self.bar.setValue(pct)
        self.percent.setText(f"{pct}%")
        self.caption.setText(f"{done} / {goal}")


class DailyChart(QWidget):
    """近 N 天学习量：新卡（clay）+ 复习（kraft）堆叠柱。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._labels: list[str] = []
        self._new: list[int] = []
        self._review: list[int] = []
        self._palette: Palette = palette_for("light")
        self.setMinimumHeight(190)

    def set_theme(self, theme: str) -> None:
        self._palette = palette_for(theme)
        self.update()

    def set_series(
        self, labels: list[str], new: list[int], review: list[int]
    ) -> None:
        self._labels = labels
        self._new = new
        self._review = review
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        p = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(0, 14, 0, -22)
        count = len(self._labels)
        if not count:
            painter.end()
            return
        peak = max(1, max((a + b) for a, b in zip(self._new, self._review)))
        gap = 9
        bar_width = max(6.0, (rect.width() - gap * (count - 1)) / count)
        baseline = rect.bottom()

        painter.setPen(QPen(QColor(p.rule), 1))
        for fraction in (0.5, 1.0):
            y = baseline - int((baseline - rect.top()) * fraction)
            painter.drawLine(rect.left(), y, rect.right(), y)

        mono = font_from_stack(MONO_STACK, 10)
        scale = (baseline - rect.top()) / peak
        for index, (new, review) in enumerate(zip(self._new, self._review)):
            x = rect.left() + index * (bar_width + gap)
            height = new * scale
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p.clay))
            painter.drawRect(int(x), int(baseline - height), int(bar_width), int(height))
            if review:
                review_height = review * scale
                painter.setBrush(QColor(p.kraft))
                painter.drawRect(
                    int(x),
                    int(baseline - height - review_height),
                    int(bar_width),
                    int(review_height),
                )
            if index % 2 == 0 and index < len(self._labels):
                painter.setPen(QColor(p.muted))
                painter.setFont(mono)
                painter.drawText(
                    int(x - 2),
                    baseline + 5,
                    int(bar_width + 18),
                    14,
                    int(Qt.AlignmentFlag.AlignLeft),
                    self._labels[index],
                )
        painter.end()


class MiniBarChart(QWidget):
    """Tiny painted bar chart (no external chart dependency)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._values: list[int] = []
        self._labels: list[str] = []
        self.setMinimumHeight(180)
        self._palette: Palette = palette_for("light")

    def set_theme(self, theme: str) -> None:
        self._palette = palette_for(theme)
        self.update()

    def set_data(self, labels: list[str], values: list[int]) -> None:
        self._labels = labels
        self._values = values
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(8, 8, -8, -24)
        if not self._values:
            painter.end()
            return
        top = max(1, *self._values)
        bar_count = len(self._values)
        gap = 14
        bar_width = max(10, int((rect.width() - gap * (bar_count - 1)) / bar_count))
        baseline = rect.bottom()
        painter.setPen(QPen(QColor(self._palette.rule), 1))
        painter.drawLine(rect.left(), baseline, rect.right(), baseline)
        for index, value in enumerate(self._values):
            height = int((baseline - rect.top() - 18) * value / top)
            x = rect.left() + index * (bar_width + gap)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(
                QColor(self._palette.clay if value else self._palette.rule_soft)
            )
            painter.drawRect(x, baseline - height, bar_width, height)
            painter.setPen(QColor(self._palette.muted))
            painter.setFont(font_from_stack(MONO_STACK, 10))
            if index < len(self._labels):
                painter.drawText(
                    x - 4,
                    baseline + 16,
                    bar_width + 8,
                    16,
                    int(Qt.AlignmentFlag.AlignHCenter),
                    self._labels[index],
                )
            painter.drawText(
                x - 4,
                max(0, baseline - height - 16),
                bar_width + 8,
                16,
                int(Qt.AlignmentFlag.AlignHCenter),
                str(value),
            )
        painter.end()
