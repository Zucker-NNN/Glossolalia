"""音频播放：优先卡片自带的 mp3，其次系统 TTS。

导入的 apkg 常把真人发音放在媒体目录里，字段里用 ``[sound:xxx.mp3]``
或 ``<audio src=…>`` 引用。本模块负责：

* 从笔记字段 / 卡片 HTML 里找出音频文件名并解析到媒体目录
* 用 QMediaPlayer 播放（全局单例，避免每次点读都新建播放器）
* 没有音频时尝试系统 TTS（QtTextToSpeech），失败静默

TTS 在 Linux 上依赖 speech-dispatcher，很多机器没有可用语音；
因此 ``tts_available()`` 必须被 UI 用来决定是否显示相关按钮。
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Iterable, Sequence

from glossolalia.services.language import guess_language

log = logging.getLogger("glossolalia.services.audio")

SOUND_RE = re.compile(r"\[sound:([^\]]+)\]", re.I)
AUDIO_SRC_RE = re.compile(r"<audio[^>]+src\s*=\s*[\"']([^\"']+)[\"']", re.I)
AUDIO_TAG_RE = re.compile(r"(?is)<audio[^>]*>.*?</audio>")
AUDIO_EXTS = (".mp3", ".ogg", ".wav", ".m4a", ".flac", ".aac", ".opus")

try:  # QtMultimedia 在部分 PyQt6 wheel 里是可选模块
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

    _HAS_MULTIMEDIA = True
except Exception:  # pragma: no cover - depends on wheel
    QAudioOutput = None  # type: ignore[assignment,misc]
    QMediaPlayer = None  # type: ignore[assignment,misc]
    _HAS_MULTIMEDIA = False

try:  # QtTextToSpeech 需要 Qt 插件，冻结打包时要显式收集
    from PyQt6.QtTextToSpeech import QTextToSpeech

    _HAS_TTS = True
except Exception:  # pragma: no cover - depends on wheel
    QTextToSpeech = None  # type: ignore[assignment,misc]
    _HAS_TTS = False


def sound_names(*texts: str) -> list[str]:
    """从若干文本里提取音频文件名（去重、保序）。"""
    names: list[str] = []
    for text in texts:
        if not text:
            continue
        for match in SOUND_RE.findall(text):
            names.append(match.strip())
        for match in AUDIO_SRC_RE.findall(text):
            names.append(Path(match.strip()).name)
    seen: set[str] = set()
    out: list[str] = []
    for name in names:
        low = name.lower()
        if low not in seen:
            seen.add(low)
            out.append(name)
    return out


class AudioService:
    """媒体解析 + 播放。构造时不接触 Qt 播放器（延迟到第一次播放）。"""

    def __init__(self, media_dir: Path | str) -> None:
        self.media_dir = Path(media_dir)
        self._player = None
        self._output = None
        self._tts = None
        self._tts_ready: bool | None = None
        self._tts_locales: list[str] = []
        self._last_error = ""

    # ------------------------------------------------------------------ 解析
    def resolve(self, name: str) -> Path | None:
        if not name:
            return None
        candidate = (self.media_dir / Path(name).name).resolve()
        try:
            candidate.relative_to(self.media_dir.resolve())
        except (ValueError, OSError):
            return None
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate
        return None

    def files_for_fields(self, fields: Iterable[str]) -> list[Path]:
        paths: list[Path] = []
        for name in sound_names(*list(fields)):
            path = self.resolve(name)
            if path is not None and path not in paths:
                paths.append(path)
        return paths

    def files_for_html(self, html: str) -> list[Path]:
        return self.files_for_fields([html])

    def guess_by_word(self, word: str) -> Path | None:
        """没有标签时的兜底：媒体目录里是否有 ``word.mp3`` 这类文件。"""
        cleaned = re.sub(r"[\\/:*?\"<>|\s]+", "_", (word or "").strip()).lower()
        if not cleaned:
            return None
        try:
            entries = {entry.name.lower(): entry for entry in self.media_dir.iterdir()
                       if entry.suffix.lower() in AUDIO_EXTS}
        except OSError:
            return None
        for name, entry in entries.items():
            stem = Path(name).stem
            if stem == cleaned or stem.replace("_", " ") == cleaned:
                return entry
        return None

    # ------------------------------------------------------------------ 播放
    def _ensure_player(self) -> bool:
        if not _HAS_MULTIMEDIA:
            self._last_error = "QtMultimedia 不可用"
            return False
        if self._player is None:
            try:
                self._player = QMediaPlayer()
                self._output = QAudioOutput()
                self._player.setAudioOutput(self._output)
            except Exception as error:  # pragma: no cover - audio backend missing
                self._last_error = str(error)
                self._player = None
                return False
        return True

    def play_file(self, path: Path | str) -> bool:
        from PyQt6.QtCore import QUrl

        if not self._ensure_player():
            return False
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.resolve(str(path)) or (self.media_dir / path)
        if not Path(candidate).is_file():
            self._last_error = f"missing audio: {path}"
            return False
        try:
            self._player.stop()
            self._player.setSource(QUrl.fromLocalFile(str(candidate)))
            self._player.play()
            return True
        except Exception as error:  # pragma: no cover
            self._last_error = str(error)
            log.warning("audio playback failed: %s", error)
            return False

    def play_for_word(
        self,
        word: str,
        *,
        fields: Sequence[str] | None = None,
        html: str = "",
        allow_tts: bool = True,
    ) -> str:
        """按优先级播放，返回 ``file`` / ``tts`` / ``none``。"""
        candidates: list[Path] = []
        if fields:
            candidates.extend(self.files_for_fields(fields))
        if html:
            candidates.extend(self.files_for_html(html))
        if not candidates:
            guessed = self.guess_by_word(word)
            if guessed is not None:
                candidates.append(guessed)
        for path in candidates:
            if self.play_file(path):
                return "file"
        if allow_tts and word and self.speak(word):
            return "tts"
        return "none"

    # ------------------------------------------------------------------ TTS
    def tts_available(self) -> bool:
        if self._tts_ready is not None:
            return self._tts_ready
        self._tts_ready = False
        if not _HAS_TTS:
            return False
        try:
            engines = [name for name in QTextToSpeech.availableEngines()
                       if name.lower() not in ("mock",)]
            if not engines:
                return False
            self._tts = QTextToSpeech(engines[0])
            self._tts_locales = [locale.name() for locale in self._tts.availableLocales()]
            self._tts_ready = bool(self._tts_locales)
        except Exception as error:  # pragma: no cover - engine init failure
            self._last_error = str(error)
            self._tts = None
        return bool(self._tts_ready)

    def speak(self, text: str, language: str = "") -> bool:
        if not self.tts_available() or not self._tts:
            return False
        try:
            from PyQt6.QtCore import QLocale

            wanted = (language or guess_language(text)).lower()
            match = next(
                (name for name in self._tts_locales if name.lower().startswith(wanted)),
                None,
            )
            if match:
                self._tts.setLocale(QLocale(match))
            self._tts.stop()
            self._tts.say(text)
            return True
        except Exception as error:  # pragma: no cover
            self._last_error = str(error)
            return False

    @property
    def last_error(self) -> str:
        return self._last_error


def strip_audio_placeholders(html: str) -> str:
    """删掉 Anki 的 ``[anki:play:q:0]`` 占位符（Qt 里没有脚本去替换它）。"""
    return AUDIO_TAG_RE.sub("", re.sub(r"\[anki:play:[^\]]*\]", "", html))
