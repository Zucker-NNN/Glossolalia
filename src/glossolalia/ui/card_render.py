"""Anki 卡片 HTML → Qt 富文本可正确显示的 HTML。

Qt 的 ``QTextDocument`` 只支持 CSS 的一个小子集，而 apkg 模板是按浏览器
写出来的。实测（Qt 6.8）不支持的包括：

* ``@import``（整段样式表被丢弃）
* ``padding``（行内、块级都不生效）、``border``（完全不绘制）
* ``display:none`` / ``visibility:hidden``（元素照常显示）
* ``position`` / ``float``（按普通块排列）
* ``background-size`` / ``background-repeat`` / ``background-position``
* ``height`` / ``overflow``（靠内容撑开）
* 行内元素的 ``margin`` / ``border-radius``

本模块把这些差异逐条抹平，输出一个 Qt 能正确排版的文档：

1. 拆出 ``<style>``、删除 ``<script>``
2. 删除 ``display:none`` 的子树（Qt 隐藏不了，也没有 JS 折叠）
3. 递归内联 ``@import``（限制深度与目录逃逸）
4. 归一化 CSS：丢弃不支持属性、``padding`` 改写为 ``margin``、
   夹紧字号与行高、映射字体泛类、收敛颜色、去掉横幅背景
5. 给行内徽标注入窄空格（Qt 忽略行内 padding）
6. 剥离超宽图片的 ``width``/``height`` 属性
7. 基础 + 模板 + 兜底合并成**一个** ``<style>`` 块

第 7 步不能省：Qt 对**跨 ``<style>`` 块**的同名属性是「先声明者优先」，
与浏览器相反；分块写的话兜底覆盖永远不生效。
"""

from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

__all__ = ["CardTheme", "CardRenderer", "prepare_card_html"]

#: Qt 不支持的属性：丢弃比留下半截更好
DROP_PROPS = {
    "position", "float", "clear", "display", "visibility",
    "box-shadow", "-webkit-box-shadow", "text-shadow", "outline",
    "overflow", "overflow-x", "overflow-y",
    "z-index", "cursor", "transition", "transform", "opacity", "filter",
    "background-image", "background-repeat", "background-size",
    "background-position", "background-attachment",
    "height", "max-height", "min-height",
    "content", "box-sizing", "resize", "user-select", "pointer-events",
}

TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", re.S)
STYLE_RE = re.compile(r"(?is)<style[^>]*>(.*?)</style>")
SCRIPT_RE = re.compile(r"(?is)<script[^>]*>.*?</script>")
IMPORT_RE = re.compile(r"""@import\s+(?:url\(\s*)?['"]([^'"]+)['"]\s*\)?\s*;""", re.I)
RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}", re.S)
ANKI_PLAY_RE = re.compile(r"\[anki:play:[^\]]*\]", re.I)
AUDIO_TAG_RE = re.compile(r"(?is)<audio[^>]*>.*?</audio>")
COMMENT_RE = re.compile(r"(?s)/\*.*?\*/")
LINE_COMMENT_RE = re.compile(r"(?m)^\s*//.*$")

INLINE_TAGS = ("span", "a", "font", "b", "i", "u", "strong", "em", "sub", "sup")
EMPTY_BLOCK_TAGS = ("div", "p", "li", "span", "section", "td")
BLOCK_TAGS = {
    "div", "p", "li", "ul", "ol", "dl", "dd", "dt", "table", "tr", "td", "th",
    "section", "span", "b", "i", "u", "a", "font", "strong", "em",
    "h1", "h2", "h3", "h4", "blockquote", "pre",
}

_MAX_IMPORT_DEPTH = 4
_MAX_IMPORT_BYTES = 512 * 1024
_MAX_PAD_MARGIN_PX = 12.0
_MIN_LINE_HEIGHT = 1.18
_MAX_LINE_HEIGHT = 2.20
_MIN_FONT_PX = 9.0
_MAX_FONT_PX = 44.0


@dataclass(frozen=True)
class CardTheme:
    """卡片渲染需要的主题切片（与 QSS 主题解耦，便于单测）。"""

    name: str
    sheet: str
    sheet_alt: str
    ink: str
    ink_soft: str
    muted: str
    rule: str
    accent_text: str
    sans: str
    serif: str
    mono: str
    dark: bool = False

    @classmethod
    def from_palette(cls, palette) -> "CardTheme":
        from glossolalia.ui.theme import MONO_STACK, SANS_STACK, SERIF_STACK

        return cls(
            name=palette.name,
            sheet=palette.sheet,
            sheet_alt=palette.sheet_alt,
            ink=palette.ink,
            ink_soft=palette.ink_soft,
            muted=palette.muted,
            rule=palette.rule,
            accent_text=palette.clay_deep,
            sans=SANS_STACK,
            serif=SERIF_STACK,
            mono=MONO_STACK,
            dark=bool(palette.dark),
        )


# ------------------------------------------------------------------ 颜色

_NAMED = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0),
    "green": (0, 128, 0), "blue": (0, 0, 255), "gray": (128, 128, 128),
    "grey": (128, 128, 128), "silver": (192, 192, 192), "navy": (0, 0, 128),
    "transparent": (255, 255, 255),
}


def _parse_color(value: str) -> tuple[int, int, int] | None:
    v = value.strip().lower()
    if v in _NAMED:
        return _NAMED[v]
    m = re.fullmatch(r"#([0-9a-f]{3})", v)
    if m:
        return tuple(int(c * 2, 16) for c in m.group(1))  # type: ignore[return-value]
    m = re.fullmatch(r"#([0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    m = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,[^)]*)?\)", v)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None


def _luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = (c / 255 for c in rgb)

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _saturation(rgb: tuple[int, int, int]) -> float:
    r, g, b = (c / 255 for c in rgb)
    high, low = max(r, g, b), min(r, g, b)
    return 0.0 if high <= 0 else (high - low) / high


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#%02X%02X%02X" % rgb


# ------------------------------------------------------------------ CSS

def _strip_comments(css: str) -> str:
    css = COMMENT_RE.sub("", css)
    return LINE_COMMENT_RE.sub("", css)


def expand_imports(css: str, media_dir: Path, depth: int = 0) -> str:
    """把 ``@import`` 的文件内容就地内联（Qt 不支持 @import）。"""
    root = media_dir.resolve()

    def repl(match: re.Match[str]) -> str:
        name = match.group(1).strip()
        if depth >= _MAX_IMPORT_DEPTH or name.startswith(("http://", "https://", "data:")):
            return ""
        try:
            target = (root / name).resolve()
            target.relative_to(root)          # 防目录穿越
        except (ValueError, OSError):
            return ""
        if not target.is_file() or target.stat().st_size > _MAX_IMPORT_BYTES:
            return ""
        try:
            text = target.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return ""
        return expand_imports(text, root, depth + 1)

    return IMPORT_RE.sub(repl, css)


def _split_decls(body: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for chunk in body.split(";"):
        if ":" not in chunk:
            continue
        prop, _, value = chunk.partition(":")
        prop, value = prop.strip().lower(), value.strip()
        if prop and value:
            out.append((prop, value))
    return out


def _number(value: str) -> float | None:
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(px|pt|em|rem|%)?\s*", value)
    return float(m.group(1)) if m else None


def _clamp_font_size(value: str) -> str:
    n = _number(value)
    if n is None:
        return value
    if "pt" in value:
        n *= 4 / 3
    return f"{max(_MIN_FONT_PX, min(_MAX_FONT_PX, n)):.1f}px"


def _clamp_line_height(value: str, font_px: float | None) -> str:
    """把模板里离谱的行高拉回可读区间。

    ``#english{font-size:40px;line-height:80%}`` 在浏览器里靠 overflow 勉强成立，
    Qt 不做这种补偿，单词会直接压到音标上。
    """
    v = value.strip()
    n = _number(v)
    if n is None:
        return v
    if v.endswith("%"):
        ratio = n / 100.0
    elif v.endswith(("px", "pt")):
        if not font_px:
            return v
        ratio = n / (font_px * (4 / 3 if v.endswith("pt") else 1))
    else:
        ratio = n
    return f"{max(_MIN_LINE_HEIGHT, min(_MAX_LINE_HEIGHT, ratio)):.2f}"


def _map_font_family(value: str, theme: CardTheme) -> str:
    """把模板里的 sans-serif / Arial 换成主题字族。

    Qt 会把泛类解析成系统默认（本机是 DejaVu Sans），一句
    ``.card{font-family:sans-serif}`` 就能让整张卡"没设计过"。
    """
    low = value.lower()
    if "serif" in low and "sans" not in low:
        return theme.serif
    if "mono" in low:
        return theme.mono
    return theme.sans


def normalize_css(css: str, theme: CardTheme) -> str:
    css = _strip_comments(css)
    # 声明了 background-image 的选择器：图片已丢弃，保留纯色只会变成突兀色带
    image_selectors = {
        " ".join(m.group(1).split())
        for m in RULE_RE.finditer(css)
        if "background-image" in m.group(2).lower()
    }
    out: list[str] = []
    for match in RULE_RE.finditer(css):
        selector = " ".join(match.group(1).split())
        if not selector or selector.startswith("@"):
            continue
        decls = _split_decls(match.group(2))

        font_px = None
        for prop, value in decls:
            if prop == "font-size":
                n = _number(value)
                if n is not None:
                    font_px = n * (4 / 3 if "pt" in value else 1)

        # Qt 只认 margin：把 padding 补成尚未声明的 margin
        pad = {"top": 0.0, "right": 0.0, "bottom": 0.0, "left": 0.0}
        declared_margins = {prop for prop, _ in decls if prop.startswith("margin")}
        for prop, value in decls:
            if prop == "padding":
                nums = [n for n in (_number(v) for v in value.split()) if n is not None]
                if not nums:
                    continue
                if len(nums) == 1:
                    pad = dict.fromkeys(pad, nums[0])
                elif len(nums) == 2:
                    pad = {"top": nums[0], "bottom": nums[0],
                           "right": nums[1], "left": nums[1]}
                elif len(nums) == 3:
                    pad = {"top": nums[0], "right": nums[1],
                           "left": nums[1], "bottom": nums[2]}
                else:
                    pad = {"top": nums[0], "right": nums[1],
                           "bottom": nums[2], "left": nums[3]}
            elif prop.startswith("padding-"):
                side = prop.split("-", 1)[1]
                nums = [n for n in (_number(v) for v in value.split()) if n is not None]
                if side in pad and nums:
                    pad[side] = nums[0]

        kept: list[str] = []
        for prop, value in decls:
            if prop in DROP_PROPS or prop.startswith(("-webkit-", "-moz-", "-o-")):
                continue
            if selector in image_selectors and prop in ("background", "background-color"):
                continue
            if prop == "font-family":
                value = _map_font_family(value, theme)
            elif prop == "font-size":
                value = _clamp_font_size(value)
            elif prop == "line-height":
                value = _clamp_line_height(value, font_px)
            elif prop in ("color", "background-color", "background"):
                rgb = _parse_color(value)
                if rgb is not None:
                    lum, sat = _luminance(rgb), _saturation(rgb)
                    if prop != "color":
                        if lum > 0.995 and not theme.dark:
                            rgb = _parse_color(theme.sheet) or rgb
                        elif lum > 0.80 and sat < 0.18:
                            rgb = _parse_color(theme.sheet_alt) or rgb
                        elif theme.dark and lum > 0.60 and sat < 0.25:
                            rgb = _parse_color(theme.sheet_alt) or rgb
                    else:
                        if not theme.dark and sat < 0.22 and lum > 0.72:
                            rgb = _parse_color(theme.muted) or rgb
                        if theme.dark and lum < 0.24:
                            rgb = _parse_color(theme.ink) or rgb
                    value = _hex(rgb)
            kept.append(f"{prop}:{value}")

        for side, amount in pad.items():
            if amount and "margin" not in declared_margins:
                kept.append(f"margin-{side}:{min(amount, _MAX_PAD_MARGIN_PX):.1f}px")
        if kept:
            out.append(f"{selector}{{{';'.join(kept)}}}")
    return "\n".join(out)


# ------------------------------------------------------------------ HTML

def _attr(attrs: str, name: str) -> str | None:
    m = re.search(rf'\b{name}\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))', attrs, re.I)
    if not m:
        return None
    return m.group(1) or m.group(2) or m.group(3) or ""


def _hidden_selectors(css: str) -> tuple[set[str], set[str]]:
    """从 CSS 里挑出 ``display:none`` 的选择器，返回 (id 集合, class 集合)。"""
    ids: set[str] = set()
    classes: set[str] = set()
    for match in RULE_RE.finditer(_strip_comments(css)):
        if not re.search(r"display\s*:\s*none", match.group(2), re.I):
            continue
        for selector in match.group(1).split(","):
            selector = selector.strip()
            if m := re.fullmatch(r"#([\w-]+)", selector):
                ids.add(m.group(1))
            elif m := re.fullmatch(r"\.([\w-]+)", selector):
                classes.add(m.group(1))
    return ids, classes


def _is_hidden(attrs: str, ids: set[str], classes: set[str]) -> bool:
    if re.search(r"display\s*:\s*none", attrs, re.I):
        return True
    el_id = _attr(attrs, "id")
    if el_id and el_id in ids:
        return True
    cls = _attr(attrs, "class") or ""
    return any(token in classes for token in cls.split())


def _match_close(html: str, start: int, tag: str) -> int:
    depth = 1
    for m in TAG_RE.finditer(html, start):
        if m.group(2).lower() != tag:
            continue
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return m.end()
    return len(html)


def drop_hidden(html: str, ids: set[str], classes: set[str]) -> str:
    """删除 ``display:none`` 的元素（Qt 无法隐藏，也没有 JS 可展开）。"""
    out: list[str] = []
    cursor = 0
    while True:
        found = None
        for cand in TAG_RE.finditer(html, cursor):
            if cand.group(1) == "" and _is_hidden(cand.group(3), ids, classes):
                found = cand
                break
        if found is None:
            out.append(html[cursor:])
            break
        out.append(html[cursor:found.start()])
        tag = found.group(2).lower()
        cursor = _match_close(html, found.end(), tag) if tag in BLOCK_TAGS else found.end()
    return "".join(out)


def strip_empty_blocks(html: str) -> str:
    """删掉只剩空白/不换行空格、且没有图片的块。

    模板常用「空 div + 背景图」当分区标题；图片被丢弃后这些 div 就变成
    一段没有内容的空隙，把整张卡片撑得很长。
    """
    pattern = re.compile(
        r"<(" + "|".join(EMPTY_BLOCK_TAGS) + r")((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>",
        re.I,
    )
    for _ in range(3):
        changed = False
        out: list[str] = []
        cursor = 0
        while True:
            found = None
            for cand in pattern.finditer(html, cursor):
                tag = cand.group(1).lower()
                close_end = _match_close(html, cand.end(), tag)
                inner = html[cand.end():close_end]
                text = re.sub(r"(?is)<[^>]*>", "", inner)
                text = re.sub(
                    r"&(nbsp|thinsp|ensp|emsp|#160|#8201|#8194|#8195);", "", text, flags=re.I
                )
                text = text.replace("\u2009", "").replace("\xa0", "").strip()
                if not text and "<img" not in inner.lower():
                    found = (cand, close_end)
                    break
            if found is None:
                out.append(html[cursor:])
                break
            cand, close_end = found
            out.append(html[cursor:cand.start()])
            cursor = close_end
            changed = True
        html = "".join(out)
        if not changed:
            break
    return html


def _inline_gaps(css: str) -> dict[str, float]:
    """找出「行内元素上的水平留白」。Qt 忽略行内 padding/margin，只能补空格。"""
    gaps: dict[str, float] = {}
    for match in RULE_RE.finditer(css):
        selector = match.group(1).strip()
        if not re.fullmatch(r"[.#][\w-]+", selector):
            continue
        decls = dict(_split_decls(match.group(2)))
        if decls.get("display", "").strip().lower() in ("block", "table", "list-item"):
            continue
        total = 0.0
        for prop in ("padding", "padding-left", "padding-right",
                     "margin-right", "margin-left"):
            value = decls.get(prop)
            if not value:
                continue
            parts = [n for n in (_number(v) for v in value.split()) if n is not None]
            if not parts:
                continue
            if prop == "padding" and len(parts) >= 2:
                total += parts[1] * 2
            elif prop in ("padding-left", "padding-right", "margin-right", "margin-left"):
                total += parts[0]
        if total >= 3:
            gaps[selector] = total
    return gaps


def apply_inline_gaps(html: str, gaps: dict[str, float]) -> str:
    """把行内徽标的留白补成窄空格（U+2009）。"""
    if not gaps:
        return html
    pattern = re.compile(
        r"<(" + "|".join(INLINE_TAGS) + r")((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", re.I
    )
    out: list[str] = []
    cursor = 0
    while True:
        found = None
        for cand in pattern.finditer(html, cursor):
            classes = (_attr(cand.group(2), "class") or "").split()
            el_id = _attr(cand.group(2), "id") or ""
            width = 0.0
            for cls in classes:
                width = max(width, gaps.get("." + cls, 0.0))
            if el_id:
                width = max(width, gaps.get("#" + el_id, 0.0))
            if width > 0:
                found = (cand, width)
                break
        if found is None:
            out.append(html[cursor:])
            break
        cand, width = found
        tag = cand.group(1).lower()
        close_end = _match_close(html, cand.end(), tag)
        closing = f"</{tag}>"
        insert_at = (
            close_end - len(closing)
            if html[:close_end].lower().endswith(closing)
            else close_end
        )
        count = max(1, min(3, int(round(width / 6.0))))
        out.append(html[cursor:insert_at])
        out.append("\u2009" * count)
        cursor = close_end
    return "".join(out)


def fix_media(html: str, width: int) -> str:
    """图片比正文宽时去掉写死的 width/height，交给加载期重采样。"""

    def repl(match: re.Match[str]) -> str:
        attrs = match.group(1)
        w = _attr(attrs, "width")
        try:
            too_wide = w is not None and int(re.sub(r"\D", "", w) or 0) > width
        except ValueError:
            too_wide = False
        if not too_wide:
            return match.group(0)
        attrs = re.sub(
            r'\b(width|height)\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>]+)', "", attrs, flags=re.I
        )
        return f"<img{attrs}>"

    return re.sub(r"(?is)<img((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", repl, html)


def _base_css(theme: CardTheme) -> str:
    return f"""
.card {{
    font-family: {theme.sans};
    font-size: 16px;
    line-height: 1.62;
    color: {theme.ink};
    word-wrap: break-word;
}}
.card b, .card strong {{ color: {theme.ink}; font-weight: 600; }}
.card i, .card em {{ color: {theme.ink_soft}; }}
.card a {{ color: {theme.accent_text}; text-decoration: none; }}
.card img {{ max-width: 100%; }}
#english, .headword {{ line-height: 1.14; }}
.phonetic {{ display: block; color: {theme.muted}; font-size: 14px; line-height: 1.6; }}
.card ul, .card ol {{ margin: 8px 0; }}
.card li {{ margin-bottom: 5px; }}
"""


def prepare_card_html(
    html: str,
    media_dir: Path,
    theme: CardTheme,
    width: int = 780,
) -> str:
    """把 core 渲染出的卡片 HTML 变成 Qt 能正确排版的 HTML。"""
    styles = STYLE_RE.findall(html)
    body = STYLE_RE.sub("", html)
    body = SCRIPT_RE.sub("", body)
    # Anki 网页端用脚本把这两个东西换成播放键；Qt 里它们会原样显示成文字
    body = ANKI_PLAY_RE.sub("", body)
    body = AUDIO_TAG_RE.sub("", body)
    raw_css = "\n".join(styles)

    ids, classes = _hidden_selectors(raw_css)
    body = drop_hidden(body, ids, classes)
    body = strip_empty_blocks(body)

    expanded_css = expand_imports(raw_css, Path(media_dir))
    body = apply_inline_gaps(body, _inline_gaps(expanded_css))
    body = fix_media(body, width)

    combined = "\n".join(
        part for part in (_base_css(theme), normalize_css(expanded_css, theme)) if part.strip()
    )
    # 只能有一个 <style>：Qt 对跨块同名属性是「先声明者优先」
    return f"<style>{combined}</style>" + f'<div class="card gloss">{body}</div>'


class CardRenderer:
    """带 LRU 缓存的卡片渲染器。

    同一张卡在翻回去时不需要重新解析；宽度或主题变化时自动失效。
    """

    def __init__(self, media_dir: Path | str, capacity: int = 24) -> None:
        self.media_dir = Path(media_dir)
        self.capacity = capacity
        self._cache: OrderedDict[tuple, str] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def render(self, html: str, *, width: int, theme: CardTheme) -> str:
        key = (hash(html), width, theme.name)
        cached = self._cache.get(key)
        if cached is not None:
            self.hits += 1
            self._cache.move_to_end(key)
            return cached
        self.misses += 1
        result = prepare_card_html(html, self.media_dir, theme, width)
        self._cache[key] = result
        self._cache.move_to_end(key)
        while len(self._cache) > self.capacity:
            self._cache.popitem(last=False)
        return result

    def clear(self) -> None:
        self._cache.clear()


def iter_style_selectors(css: str) -> Iterable[str]:
    """调试辅助：列出样式表里的选择器。"""
    for match in RULE_RE.finditer(_strip_comments(css)):
        yield " ".join(match.group(1).split())
