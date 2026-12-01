"""Design tokens and the application stylesheet (v2).

视觉语言：暖纸底 + 墨色字 + 陶土强调，发丝线分层，不用阴影与圆角卡片流。
所有颜色、圆角、字体都集中在 ``Palette`` 与 ``build_stylesheet`` 里，
页面代码只使用 objectName / 动态属性，因此换肤不需要改页面。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication

RESOURCES = Path(__file__).resolve().parent.parent / "resources"

# --------------------------------------------------------------------- 字体
# 注意：QSS 支持多族回退（setFamilies），但 QFont.setFamily("a, b") 不支持。
# 这三套栈在本机分别解析为 Noto Sans CJK SC / Noto Serif CJK SC /
# Noto Sans Mono CJK SC；Windows 落到 Segoe UI + 微软雅黑，macOS 落到
# PingFang SC。字体栈里不写 "Noto Sans SC"（Linux 上并不存在这个族名）。
SANS_STACK = (
    '"Inter", "Segoe UI", "Noto Sans CJK SC", "Source Han Sans SC", '
    '"PingFang SC", "Microsoft YaHei", sans-serif'
)
SERIF_STACK = (
    '"Tiempos Text", "Iowan Old Style", "Source Serif 4", '
    '"Noto Serif CJK SC", "Source Han Serif SC", "Songti SC", Georgia, serif'
)
MONO_STACK = (
    '"SF Mono", "JetBrains Mono", "Cascadia Mono", '
    '"Noto Sans Mono CJK SC", "DejaVu Sans Mono", monospace'
)

# --------------------------------------------------------------------- 尺寸
SIDEBAR_WIDTH = 238
SIDEBAR_WIDTH_COMPACT = 200
SIDEBAR_COMPACT_BELOW = 1000
PAGE_MARGIN_X = 44
PAGE_MARGIN_Y = 34
CONTENT_MAX_WIDTH = 1180


@dataclass(frozen=True)
class Palette:
    """语义化色板。字段名即用途，不出现 ``accent`` 这种含糊名字。"""

    name: str
    paper: str          # 画布 / 侧栏底
    sheet: str          # 纸面（卡片、表格、输入框）
    sheet_alt: str      # 内嵌块、hover、进度槽
    ink: str            # 正文 / 标题
    ink_soft: str       # 次级正文、按钮文字
    muted: str          # 元信息、计数、说明
    rule: str           # 发丝线
    rule_soft: str      # 表格行分隔
    clay: str           # 强调填充
    clay_deep: str      # 强调文字 / 链接
    clay_soft: str      # 选中底、徽标底
    moss: str           # 成功
    ochre: str          # 提示
    brick: str          # 危险
    kraft: str          # 图表第二色
    on_clay: str        # 压在 clay 上的文字
    dark: bool = False

    # --- 兼容旧代码的属性别名（charts/widgets 仍在使用）----------------
    @property
    def bg(self) -> str:
        return self.paper

    @property
    def surface(self) -> str:
        return self.sheet

    @property
    def surface_alt(self) -> str:
        return self.sheet_alt

    @property
    def border(self) -> str:
        return self.rule

    @property
    def text(self) -> str:
        return self.ink

    @property
    def accent(self) -> str:
        return self.clay

    @property
    def accent_hover(self) -> str:
        return self.clay_deep

    @property
    def accent_soft(self) -> str:
        return self.clay_soft

    @property
    def success(self) -> str:
        return self.moss

    @property
    def warning(self) -> str:
        return self.ochre

    @property
    def danger(self) -> str:
        return self.brick

    @property
    def shadow(self) -> str:
        return "transparent"


LIGHT = Palette(
    name="light",
    paper="#F2EFE7",
    sheet="#FBFAF7",
    sheet_alt="#F7F4EC",
    ink="#1F1E1B",
    ink_soft="#4A4740",
    muted="#6F6A5E",
    rule="#E1DCD0",
    rule_soft="#EDE9DF",
    clay="#BE5836",
    clay_deep="#A8482B",
    clay_soft="#F3E2D6",
    moss="#4F6F52",
    ochre="#9A6B22",
    brick="#A33A2C",
    kraft="#C79A72",
    on_clay="#FFFFFF",
)

DARK = Palette(
    name="dark",
    paper="#1A1916",
    sheet="#21201C",
    sheet_alt="#2A2822",
    ink="#EDE9DE",
    ink_soft="#C6C0B2",
    muted="#8F8A7D",
    rule="#332F27",
    rule_soft="#2A2721",
    clay="#DF8A66",
    clay_deep="#F0A181",
    clay_soft="#3A2A21",
    moss="#86A98B",
    ochre="#D2A45E",
    brick="#DA8168",
    kraft="#C79A72",
    on_clay="#171612",
    dark=True,
)

PALETTES = {"light": LIGHT, "dark": DARK}


def palette_for(theme: str) -> Palette:
    return PALETTES.get(theme, LIGHT)


def build_stylesheet(p: Palette) -> str:
    icons = RESOURCES.as_posix()
    return f"""
* {{
    font-family: {SANS_STACK};
    font-size: 14px;
    color: {p.ink};
}}
QMainWindow, QWidget#Root, QStackedWidget, QDialog, QMessageBox {{
    background: {p.paper};
}}
QWidget#PageBody {{ background: {p.paper}; }}
QScrollArea {{ background: {p.paper}; border: none; }}
QScrollArea > QWidget > QWidget {{ background: {p.paper}; }}
QToolTip {{
    background: {p.ink}; color: {p.paper}; border: none;
    padding: 5px 8px; border-radius: 3px; font-size: 12px;
}}

/* ---------------------------------------------------------- 排版 */
QLabel#Brand {{ font-family: {SERIF_STACK}; font-size: 21px; color: {p.ink}; }}
QLabel#BrandTagline {{
    font-family: {MONO_STACK}; font-size: 9px; color: {p.muted};
}}
QLabel#PageTitle {{ font-family: {SERIF_STACK}; font-size: 27px; color: {p.ink}; }}
QLabel#PageSubtitle {{
    font-family: {MONO_STACK}; font-size: 11px; color: {p.muted};
}}
QLabel#SectionTitle {{
    font-family: {SERIF_STACK}; font-size: 19px; color: {p.ink};
}}
QLabel#Overline {{
    font-family: {MONO_STACK}; font-size: 9px; color: {p.muted};
}}
QLabel#Meta {{ font-family: {MONO_STACK}; font-size: 11px; color: {p.muted}; }}
QLabel#MetaInk {{ font-family: {MONO_STACK}; font-size: 11px; color: {p.ink_soft}; }}
QLabel#Muted {{ font-size: 13px; color: {p.muted}; }}
QLabel#StatValue {{ font-family: {SERIF_STACK}; font-size: 30px; color: {p.ink}; }}
QLabel#StatTitle {{ font-family: {MONO_STACK}; font-size: 9px; color: {p.muted}; }}
QLabel#StatHint {{ font-family: {MONO_STACK}; font-size: 11px; color: {p.muted}; }}
QLabel#EmptyState {{ font-size: 13px; color: {p.muted}; }}
QLabel#Headword {{
    font-family: {SERIF_STACK}; font-size: 34px; color: {p.ink};
}}
QLabel#Phonetic {{
    font-family: {MONO_STACK}; font-size: 13px; color: {p.muted};
}}
QLabel#Meaning {{ font-size: 16px; color: {p.ink}; }}
QLabel#Example {{ font-size: 14px; color: {p.ink_soft}; }}
QLabel#Badge {{
    background: {p.clay_soft}; color: {p.clay_deep};
    border-radius: 2px; padding: 1px 6px;
    font-family: {MONO_STACK}; font-size: 9px;
}}
QLabel#BadgeSuccess {{
    background: {p.sheet_alt}; color: {p.moss};
    border-radius: 2px; padding: 1px 6px;
    font-family: {MONO_STACK}; font-size: 9px;
}}
QLabel#BadgeWarning {{
    background: {p.sheet_alt}; color: {p.ochre};
    border-radius: 2px; padding: 1px 6px;
    font-family: {MONO_STACK}; font-size: 9px;
}}

/* ---------------------------------------------------------- 容器 */
QFrame#Card {{
    background: {p.sheet};
    border: 1px solid {p.rule};
    border-radius: 3px;
}}
QFrame#Card QLabel {{ background: transparent; }}
QFrame#HLine {{ background: {p.rule}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#Sidebar {{ background: {p.paper}; border-right: 1px solid {p.rule}; }}
QFrame#Ledger {{ background: {p.sheet}; border: 1px solid {p.rule}; border-radius: 3px; }}
QFrame#VRule {{ background: {p.rule}; max-width: 1px; min-width: 1px; border: none; }}

/* ---------------------------------------------------------- 按钮 */
QPushButton {{
    background: {p.sheet};
    color: {p.ink};
    border: 1px solid {p.rule};
    border-radius: 3px;
    padding: 8px 14px;
    min-height: 18px;
    font-size: 14px;
}}
QPushButton:hover {{ background: {p.sheet_alt}; border-color: {p.muted}; }}
QPushButton:pressed {{ background: {p.rule_soft}; }}
QPushButton:disabled {{ color: {p.muted}; background: {p.sheet_alt}; border-color: {p.rule}; }}
QPushButton:focus {{ border-color: {p.clay}; }}
QPushButton[role="primary"] {{
    background: {p.clay};
    color: {p.on_clay};
    border: 1px solid {p.clay};
    font-weight: 600;
}}
QPushButton[role="primary"]:hover {{ background: {p.clay_deep}; border-color: {p.clay_deep}; }}
QPushButton[role="primary"]:disabled {{
    background: {p.sheet_alt}; color: {p.muted}; border-color: {p.rule};
}}
QPushButton[role="danger"] {{
    color: {p.brick}; border-color: {p.rule}; background: transparent;
}}
QPushButton[role="danger"]:hover {{ border-color: {p.brick}; background: {p.sheet}; }}
QPushButton[role="rate"] {{
    padding: 6px 10px;
    font-size: 13px;
    min-height: 44px;
}}
QPushButton[role="rate"][emphasis="good"] {{
    background: {p.clay};
    color: {p.on_clay};
    border: 1px solid {p.clay};
    font-weight: 600;
}}
QPushButton[role="rate"][emphasis="good"]:hover {{
    background: {p.clay_deep}; border-color: {p.clay_deep};
}}
QPushButton[role="quiet"] {{
    background: transparent; border: none; color: {p.ink_soft};
    padding: 4px 2px; text-align: left;
}}
QPushButton[role="quiet"]:hover {{ color: {p.ink}; }}
QPushButton[role="nav"] {{
    text-align: left;
    padding: 7px 0 7px 12px;
    border: none;
    border-left: 2px solid transparent;
    border-radius: 0;
    background: transparent;
    color: {p.ink_soft};
    font-size: 14px;
}}
QPushButton[role="nav"]:hover {{ color: {p.ink}; }}
QPushButton[role="nav"]:checked {{
    color: {p.ink};
    border-left: 2px solid {p.clay};
    font-weight: 600;
}}

/* ---------------------------------------------------------- 输入 */
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background: {p.sheet};
    border: 1px solid {p.rule};
    border-radius: 2px;
    min-height: 20px;
    padding: 6px 10px;
    selection-background-color: {p.clay_soft};
    selection-color: {p.ink};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {p.clay}; }}
QComboBox {{ padding-right: 28px; }}
QSpinBox {{ padding-right: 30px; }}
QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: top right;
    width: 24px; border: none;
}}
QComboBox::down-arrow {{
    image: url("{icons}/icons/chevron-down.svg"); width: 10px; height: 6px;
}}
QComboBox QAbstractItemView {{
    background: {p.sheet};
    border: 1px solid {p.rule};
    padding: 2px;
    selection-background-color: {p.clay_soft};
    selection-color: {p.ink};
    outline: 0;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border; width: 24px;
    background: transparent; border: none;
}}
QSpinBox::up-button {{
    subcontrol-position: top right; height: 50%;
    border-left: 1px solid {p.rule};
}}
QSpinBox::down-button {{
    subcontrol-position: bottom right; height: 50%;
    border-left: 1px solid {p.rule};
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {p.sheet_alt}; }}
QSpinBox::up-arrow {{ image: url("{icons}/icons/chevron-up.svg"); width: 10px; height: 6px; }}
QSpinBox::down-arrow {{ image: url("{icons}/icons/chevron-down.svg"); width: 10px; height: 6px; }}

/* ---------------------------------------------------------- 表格 */
QTableWidget {{
    background: {p.sheet};
    border: 1px solid {p.rule};
    border-radius: 3px;
    gridline-color: transparent;
    selection-background-color: {p.clay_soft};
    selection-color: {p.ink};
}}
QTableWidget::item {{ padding: 8px 10px; border-bottom: 1px solid {p.rule_soft}; }}
QTableWidget::item:selected {{ background: {p.clay_soft}; color: {p.ink}; }}
QHeaderView::section {{
    background: {p.paper};
    color: {p.muted};
    border: none;
    border-bottom: 1px solid {p.rule};
    padding: 8px 10px;
    font-family: {MONO_STACK};
    font-size: 10px;
    font-weight: 600;
}}
QTableCornerButton::section {{ background: {p.paper}; border: none; }}

/* ---------------------------------------------------------- 其他 */
QProgressBar {{
    background: {p.rule_soft};
    border: none;
    border-radius: 0;
    max-height: 4px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ background: {p.clay}; border-radius: 0; }}
QListWidget {{ background: transparent; border: none; outline: 0; }}
QListWidget::indicator, QListView::indicator {{
    width: 14px; height: 14px;
    border: 1px solid {p.rule};
    border-radius: 2px;
    background: {p.sheet};
}}
QListWidget::indicator:hover, QListView::indicator:hover {{
    border-color: {p.clay};
}}
QListWidget::indicator:checked, QListView::indicator:checked {{
    background: {p.clay};
    border-color: {p.clay};
    image: url("{icons}/icons/check.svg");
}}
QListWidget::item {{ padding: 9px 4px; border-bottom: 1px solid {p.rule_soft}; }}
QListWidget::item:selected {{ background: {p.clay_soft}; color: {p.ink}; }}
QTextBrowser {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{
    background: {p.rule}; border-radius: 5px; min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{ background: {p.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{
    background: {p.rule}; border-radius: 5px; min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{ background: {p.muted}; }}
QGroupBox {{
    border: 1px solid {p.rule};
    border-radius: 3px;
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 10px; padding: 0 4px;
    color: {p.muted}; font-family: {MONO_STACK}; font-size: 11px;
}}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 14px; height: 14px;
    border: 1px solid {p.rule};
    border-radius: 2px;
    background: {p.sheet};
}}
QRadioButton::indicator {{ border-radius: 7px; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {p.clay}; }}
QCheckBox::indicator:checked {{
    background: {p.clay}; border-color: {p.clay};
    image: url("{icons}/icons/check.svg");
}}
QRadioButton::indicator:checked {{ background: {p.clay}; border-color: {p.clay}; }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{
    background: {p.sheet_alt}; border-color: {p.rule};
}}
QTabWidget::pane {{ border: 1px solid {p.rule}; border-radius: 3px; top: -1px; }}
QTabBar::tab {{
    background: transparent; color: {p.muted};
    padding: 8px 14px; border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {p.ink}; border-bottom: 2px solid {p.clay}; }}
QTabBar::tab:hover {{ color: {p.ink}; }}
"""


def font_from_stack(stack: str, pixel_size: int = 0, weight: int = -1) -> QFont:
    """把 QSS 字体栈转成 QFont（用于 QPainter 绘制的图表等非 QSS 场景）。

    ``QFont.setFamily("a, b")`` 不做多族回退，必须用 ``setFamilies``。
    """
    font = QFont()
    families = [
        part.strip().strip('"').strip("'")
        for part in stack.split(",")
        if part.strip()
    ]
    generic = {"sans-serif", "serif", "monospace", "cursive", "fantasy"}
    font.setFamilies([f for f in families if f not in generic])
    if pixel_size:
        font.setPixelSize(pixel_size)
    if weight > 0:
        font.setWeight(QFont.Weight(weight))
    return font


def apply_theme(app: QApplication, theme: str) -> Palette:
    palette = palette_for(theme)
    app.setStyleSheet(build_stylesheet(palette))
    return palette


def app_icon() -> QIcon:
    """Load the bundled icon, falling back to a painted glyph."""
    svg = RESOURCES / "icons" / "glossolalia.svg"
    icon = QIcon(str(svg))
    if not icon.isNull():
        return icon
    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor(LIGHT.clay))
    painter = QPainter(pixmap)
    painter.setPen(QColor(LIGHT.on_clay))
    painter.setFont(painter.font())
    painter.drawText(pixmap.rect(), 0x84, "G")
    painter.end()
    return QIcon(pixmap)
