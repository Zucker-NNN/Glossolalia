"""按文档高度自适应、关闭内部滚动条的卡片视图。

复习页的核心诉求是「内容一次看得完」，所以这里刻意不用 QTextBrowser 的
滚动能力：把 ``setFixedHeight`` 设为文档实际高度，由外层页面统一滚动。
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QUrl, Qt
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QFrame, QSizePolicy, QTextBrowser, QWidget


class CardView(QTextBrowser):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.document().setDocumentMargin(0)
        self.setStyleSheet("QTextBrowser { background: transparent; border: none; }")
        self._fitting = False

    # ------------------------------------------------------------------
    def set_card(self, html: str) -> None:
        self.setHtml(html)
        self.fit_height()

    def fit_height(self) -> None:
        """把控件高度贴到文档高度（由页面负责滚动）。"""
        if self._fitting:
            return
        self._fitting = True
        try:
            width = self.viewport().width() or self.width()
            if width > 0:
                self.document().setTextWidth(width)
            height = int(self.document().size().height()) + 1
            if abs(height - self.height()) > 1:
                self.setFixedHeight(height)
        finally:
            self._fitting = False

    def content_width(self) -> int:
        return max(320, self.viewport().width() or self.width())

    # ------------------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self.fit_height()

    def loadResource(self, resource_type: int, url: QUrl) -> Any:  # noqa: N802 - Qt API
        resource = super().loadResource(resource_type, url)
        if isinstance(resource, QImage):
            limit = self.content_width()
            if resource.width() > limit:
                return resource.scaledToWidth(
                    limit, Qt.TransformationMode.SmoothTransformation
                )
        return resource
