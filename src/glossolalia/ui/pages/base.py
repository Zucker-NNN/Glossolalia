"""Shared base class for Glossolalia pages."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from glossolalia.app.context import AppContext
from glossolalia.config.i18n import tr
from glossolalia.ui.theme import CONTENT_MAX_WIDTH, PAGE_MARGIN_X, PAGE_MARGIN_Y
from glossolalia.ui.widgets import PageHeader


class BasePage(QWidget):
    """A page owns a header and a content layout; ``refresh`` reloads data.

    页面骨架：页头（衬线标题 + 等宽元信息 + 发丝线）→ 内容列（限宽 1180 居中）。
    内容放在 QScrollArea 里，页面各自滚动，主窗口可以缩到 860×560。
    """

    title_key = ""
    subtitle_key = ""

    def __init__(
        self,
        context: AppContext,
        navigate: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.context = context
        self.navigate = navigate or (lambda _key: None)
        self.header = PageHeader(
            tr(self.title_key),
            tr(self.subtitle_key) if self.subtitle_key else "",
        )

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(0)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        holder = QWidget()
        holder.setObjectName("PageBody")
        row = QHBoxLayout(holder)
        row.setContentsMargins(PAGE_MARGIN_X, PAGE_MARGIN_Y, PAGE_MARGIN_X, 28)
        row.setSpacing(0)

        column = QWidget()
        column.setMaximumWidth(CONTENT_MAX_WIDTH)
        self._column = QVBoxLayout(column)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(18)
        self._column.addWidget(self.header)

        self.content = QVBoxLayout()
        self.content.setContentsMargins(0, 0, 0, 0)
        self.content.setSpacing(16)
        self._column.addLayout(self.content, 1)

        row.addStretch(1)
        row.addWidget(column, 30)
        row.addStretch(1)

        self._scroll.setWidget(holder)
        self._outer.addWidget(self._scroll)

    def refresh(self) -> None:  # pragma: no cover - overridden
        """Reload page data.  Called when the page becomes visible."""
