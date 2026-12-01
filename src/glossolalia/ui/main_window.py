"""Glossolalia main window: 目录式侧栏 + 页面栈。

侧栏是"书的目录"：文字导航 + 分组 overline + 右侧等宽计数，
不用图标、不用圆角胶囊；激活项用左侧 2px 陶土条表示。
"""

from __future__ import annotations

from dataclasses import replace

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from glossolalia import APP_NAME, APP_VERSION
from glossolalia.app.context import AppContext
from glossolalia.config.i18n import tr
from glossolalia.ui.pages import (
    AiLearningPage,
    ContextPage,
    DashboardPage,
    LearnPage,
    ReportsPage,
    ReviewPage,
    SettingsPage,
    TrainingPage,
    VocabularyPage,
)
from glossolalia.ui.theme import (
    SIDEBAR_COMPACT_BELOW,
    SIDEBAR_WIDTH,
    SIDEBAR_WIDTH_COMPACT,
    app_icon,
    apply_theme,
)
from glossolalia.ui.widgets import hline

MIN_WIDTH = 860
MIN_HEIGHT = 560

NAV_ITEMS = (
    ("dashboard", "nav.dashboard"),
    ("learn", "learn.title"),
    ("review", "nav.review"),
    ("vocabulary", "nav.vocabulary"),
    ("context", "context.title"),
    ("training", "nav.training"),
    ("ai", "nav.ai"),
    ("reports", "nav.reports"),
    ("settings", "nav.settings"),
)

NAV_GROUPS = (
    ("nav.group.study", ("dashboard", "learn", "review")),
    ("nav.group.vocab", ("vocabulary", "context")),
    ("nav.group.practice", ("training", "ai")),
    ("nav.group.system", ("reports", "settings")),
)


class MainWindow(QMainWindow):
    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self.context = context
        self._nav_buttons: dict[str, QPushButton] = {}
        self._nav_counts: dict[str, QLabel] = {}
        self._pages: dict[str, QWidget] = {}
        self._palette = apply_theme(
            QApplication.instance(), context.settings.theme  # type: ignore[arg-type]
        )
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} · 词汇学习")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        screen = QApplication.primaryScreen()
        width = context.settings.window_width
        height = context.settings.window_height
        if screen is not None:
            available = screen.availableGeometry()
            width = min(width, max(MIN_WIDTH, available.width() - 80))
            height = min(height, max(MIN_HEIGHT, available.height() - 80))
        self.resize(width, height)
        self._build()

    # Construction ------------------------------------------------------
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = self._build_sidebar()
        layout.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self._create_pages()
        self._install_shortcuts()
        self.navigate("dashboard")
        self._update_counts()

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(24, 22, 18, 16)
        layout.setSpacing(0)

        brand = QLabel(APP_NAME)
        brand.setObjectName("Brand")
        tagline = QLabel("LOCAL VOCABULARY")
        tagline.setObjectName("BrandTagline")
        layout.addWidget(brand)
        layout.addWidget(tagline)
        layout.addSpacing(24)

        labels = {key: label_key for key, label_key in NAV_ITEMS}
        for group_index, (group_key, keys) in enumerate(NAV_GROUPS):
            if group_index:
                layout.addSpacing(16)
            overline = QLabel(tr(group_key))
            overline.setObjectName("Overline")
            layout.addWidget(overline)
            layout.addSpacing(4)
            for key in keys:
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(0)
                button = QPushButton(tr(labels[key]))
                button.setProperty("role", "nav")
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(
                    lambda _checked=False, page_key=key: self.navigate(page_key)
                )
                row_layout.addWidget(button, 1)
                count = QLabel("")
                count.setObjectName("Overline")
                count.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                count.setFixedWidth(38)
                row_layout.addWidget(count)
                layout.addWidget(row)
                self._nav_buttons[key] = button
                self._nav_counts[key] = count

        layout.addStretch(1)
        layout.addWidget(hline())
        layout.addSpacing(12)
        self.theme_button = QPushButton()
        self.theme_button.setProperty("role", "quiet")
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.clicked.connect(self._toggle_theme)
        layout.addWidget(self.theme_button)
        layout.addSpacing(4)
        version = QLabel(f"v{APP_VERSION} · local-first")
        version.setObjectName("BrandTagline")
        layout.addWidget(version)
        self._update_theme_button()
        return sidebar

    def _create_pages(self) -> None:
        while self.stack.count():
            widget = self.stack.widget(0)
            self.stack.removeWidget(widget)
            widget.deleteLater()
        self._pages = {
            "dashboard": DashboardPage(self.context, self.navigate),
            "learn": LearnPage(self.context, self.navigate),
            "review": ReviewPage(self.context, self.navigate),
            "vocabulary": VocabularyPage(self.context, self.navigate),
            "context": ContextPage(self.context, self.navigate),
            "training": TrainingPage(self.context, self.navigate),
            "ai": AiLearningPage(self.context, self.navigate),
            "reports": ReportsPage(self.context, self.navigate),
            "settings": SettingsPage(self.context, self.navigate),
        }
        for page in self._pages.values():
            self.stack.addWidget(page)
        settings: SettingsPage = self._pages["settings"]  # type: ignore[assignment]
        settings.theme_changed.connect(self._on_theme_changed)
        settings.language_changed.connect(self._on_language_changed)
        settings.data_changed.connect(self.refresh_all)

    def _install_shortcuts(self) -> None:
        keys = [item[0] for item in NAV_ITEMS]
        for index, key in enumerate(keys, start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(lambda page_key=key: self.navigate(page_key))
        refresh = QShortcut(QKeySequence("Ctrl+R"), self)
        refresh.activated.connect(self.refresh_all)

    # Navigation --------------------------------------------------------
    def navigate(self, key: str) -> None:
        if key.startswith("vocabulary:"):
            action = key.split(":", 1)[1]
            self.navigate("vocabulary")
            page = self._pages["vocabulary"]
            if hasattr(page, "handle_nav"):
                page.handle_nav(action)  # type: ignore[attr-defined]
            return
        if key not in self._pages:
            return
        page = self._pages[key]
        self.stack.setCurrentWidget(page)
        for name, button in self._nav_buttons.items():
            button.setChecked(name == key)
        if hasattr(page, "refresh"):
            page.refresh()  # type: ignore[attr-defined]
        self._update_counts()

    def refresh_all(self) -> None:
        vocabulary = self._pages.get("vocabulary")
        if vocabulary is not None and hasattr(vocabulary, "reload_decks"):
            vocabulary.reload_decks()  # type: ignore[attr-defined]
        review = self._pages.get("review")
        if review is not None and hasattr(review, "reload_decks"):
            review.reload_decks()  # type: ignore[attr-defined]
        current = self.stack.currentWidget()
        if current is not None and hasattr(current, "refresh"):
            current.refresh()  # type: ignore[attr-defined]
        self._update_counts()

    def _update_counts(self) -> None:
        """侧栏计数：单词总数、待复习。失败不影响导航。"""
        try:
            notes = int(self.context.collection.col.note_count())
        except Exception:  # pragma: no cover - collection busy/closed
            notes = None
        try:
            new, learning, due = self.context.analytics.pending_global()
        except Exception:  # pragma: no cover
            new = learning = due = None
        if "vocabulary" in self._nav_counts and notes is not None:
            self._nav_counts["vocabulary"].setText(str(notes))
        if new is not None:
            if "learn" in self._nav_counts:
                self._nav_counts["learn"].setText(str((new or 0) + (learning or 0)))
            if "review" in self._nav_counts:
                self._nav_counts["review"].setText(str(due or 0))

    # Theme / language --------------------------------------------------
    def _toggle_theme(self) -> None:
        new_theme = "dark" if self.context.settings.theme == "light" else "light"
        self.context.set_theme(new_theme)
        self._on_theme_changed(new_theme)

    def _on_theme_changed(self, theme: str) -> None:
        self._palette = apply_theme(QApplication.instance(), theme)  # type: ignore[arg-type]
        self._update_theme_button()
        for page in self._pages.values():
            handler = getattr(page, "on_theme_changed", None)
            if handler is not None:
                handler(theme)

    def _update_theme_button(self) -> None:
        light = self.context.settings.theme == "light"
        glyph = "◐" if light else "☀"
        key = "theme.to_dark" if light else "theme.to_light"
        self.theme_button.setText(f"{glyph}   {tr(key)}")

    def _on_language_changed(self, _language: str) -> None:
        self._create_pages()
        self.navigate("settings")
        self._rebuild_sidebar_labels()

    def _rebuild_sidebar_labels(self) -> None:
        labels = {key: label_key for key, label_key in NAV_ITEMS}
        for key, button in self._nav_buttons.items():
            button.setText(tr(labels[key]))
        self._update_theme_button()

    # Lifecycle ---------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        if not hasattr(self, "sidebar"):
            return
        compact = self.width() < SIDEBAR_COMPACT_BELOW
        target = SIDEBAR_WIDTH_COMPACT if compact else SIDEBAR_WIDTH
        if self.sidebar.width() != target:
            self.sidebar.setFixedWidth(target)

    def closeEvent(self, event) -> None:
        settings = replace(
            self.context.settings,
            window_width=max(MIN_WIDTH, self.width()),
            window_height=max(MIN_HEIGHT, self.height()),
        )
        if self.context.persist_settings:
            self.context.update_settings(settings)
        self.context.close()
        super().closeEvent(event)
