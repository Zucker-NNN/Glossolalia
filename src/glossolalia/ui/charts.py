"""Lightweight QPainter charts (no chart library dependency)."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from glossolalia.ui.theme import Palette, palette_for


@dataclass
class Series:
    name: str
    values: list[float]
    color: str


class _BaseChart(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette: Palette = palette_for("light")
        self._labels: list[str] = []
        self._series: list[Series] = []
        self._empty_text = "暂无数据"
        self.setMinimumHeight(200)

    def set_theme(self, theme: str) -> None:
        self._palette = palette_for(theme)
        self.update()

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        self.update()

    def _has_data(self) -> bool:
        return bool(self._series) and any(
            any(v > 0 for v in s.values) for s in self._series
        )

    def _draw_empty(self, painter: QPainter) -> None:
        painter.setPen(QColor(self._palette.muted))
        font = QFont(painter.font())
        font.setPointSizeF(max(9, font.pointSizeF()))
        painter.setFont(font)
        painter.drawText(
            self.rect(), int(Qt.AlignmentFlag.AlignCenter), self._empty_text
        )

    def _draw_legend(self, painter: QPainter, top: int) -> None:
        x = 10
        painter.setFont(
            QFont(painter.font().family(), max(8, painter.font().pointSize() - 2))
        )
        for series in self._series:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(series.color))
            painter.drawRoundedRect(QRectF(x, top + 4, 10, 10), 2, 2)
            painter.setPen(QColor(self._palette.muted))
            painter.drawText(x + 15, top + 13, series.name)
            x += 20 + painter.fontMetrics().horizontalAdvance(series.name) + 12


class StackedBarChart(_BaseChart):
    """Daily bars: each bar stacks new + review words."""

    def set_data(self, labels: list[str], series: list[Series]) -> None:
        self._labels = labels
        self._series = series
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._has_data():
            self._draw_empty(painter)
            painter.end()
            return
        legend_height = 22
        rect = self.rect().adjusted(12, legend_height + 6, -12, -26)
        self._draw_legend(painter, 2)
        totals = [
            sum(series.values[index] for series in self._series)
            for index in range(len(self._labels))
        ]
        top = max([1.0, *totals])
        count = max(1, len(self._labels))
        gap = 6
        bar_width = max(6, int((rect.width() - gap * (count - 1)) / count))
        baseline = rect.bottom()
        painter.setPen(QPen(QColor(self._palette.border), 1))
        painter.drawLine(rect.left(), baseline, rect.right(), baseline)
        for index in range(count):
            x = rect.left() + index * (bar_width + gap)
            y = baseline
            for series in self._series:
                value = series.values[index] if index < len(series.values) else 0
                height = int((baseline - rect.top() - 16) * value / top)
                if height <= 0:
                    continue
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(series.color))
                painter.drawRoundedRect(QRectF(x, y - height, bar_width, height), 2, 2)
                y -= height
            painter.setPen(QColor(self._palette.muted))
            font = QFont(painter.font())
            font.setPointSizeF(max(7, font.pointSizeF() - 2))
            painter.setFont(font)
            if index % max(1, count // 8) == 0:
                painter.drawText(
                    x - 4,
                    baseline + 16,
                    bar_width + 8,
                    16,
                    int(Qt.AlignmentFlag.AlignHCenter),
                    self._labels[index],
                )
        painter.end()


class AccuracyLineChart(_BaseChart):
    def set_data(self, labels: list[str], values: list[float | None]) -> None:
        self._labels = labels
        self._values = values
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        values = getattr(self, "_values", [])
        if not values or not any(v is not None for v in values):
            self._draw_empty(painter)
            painter.end()
            return
        rect = self.rect().adjusted(16, 14, -16, -26)
        painter.setPen(QPen(QColor(self._palette.border), 1))
        for ratio in (0.0, 0.5, 1.0):
            y = rect.bottom() - int(rect.height() * ratio)
            painter.drawLine(rect.left(), y, rect.right(), y)
            painter.setPen(QColor(self._palette.muted))
            painter.drawText(rect.left() - 2, y - 4, f"{ratio * 100:.0f}%")
            painter.setPen(QPen(QColor(self._palette.border), 1))
        points = []
        count = len(values)
        for index, value in enumerate(values):
            if value is None:
                continue
            x = rect.left() + (rect.width() * index / max(1, count - 1))
            y = rect.bottom() - rect.height() * max(0.0, min(1.0, value))
            points.append((x, y))
        if len(points) >= 2:
            painter.setPen(QPen(QColor(self._palette.accent), 2))
            for start, end in zip(points, points[1:]):
                painter.drawLine(int(start[0]), int(start[1]), int(end[0]), int(end[1]))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._palette.accent))
        for x, y in points:
            painter.drawEllipse(QRectF(x - 3, y - 3, 6, 6))
        painter.setPen(QColor(self._palette.muted))
        font = QFont(painter.font())
        font.setPointSizeF(max(7, font.pointSizeF() - 2))
        painter.setFont(font)
        for index in range(0, count, max(1, count // 6)):
            x = rect.left() + (rect.width() * index / max(1, count - 1))
            if index < len(self._labels):
                painter.drawText(
                    int(x) - 20,
                    rect.bottom() + 6,
                    40,
                    16,
                    int(Qt.AlignmentFlag.AlignHCenter),
                    self._labels[index],
                )
        painter.end()
