"""User preferences for Glossolalia.

Settings live in ``<base>/config.json``; the AI API key is kept in a separate
``secrets.json`` written with ``0600`` permissions so it never ends up in
plain-text config exports or logs.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

THEMES = ("light", "dark")
LANGUAGES = ("zh", "en")
#: 学习内容语言；auto = 按单词脚本自动判断
CONTENT_LANGUAGES = ("auto", "en", "ja", "ko", "zh", "fr", "de", "es", "ru")
AI_PROVIDERS = ("ollama", "deepseek")


@dataclass
class AppSettings:
    theme: str = "light"
    language: str = "zh"
    daily_goal: int = 20
    daily_new_goal: int = 20
    daily_review_goal: int = 50
    daily_minutes_goal: int = 0
    weekly_goal: int = 100
    page_size: int = 20
    review_deck_id: int = 0
    # 发音
    audio_autoplay_learn: bool = True
    audio_autoplay_review: bool = False
    audio_tts_fallback: bool = True
    # 内容语言（AI / 练习的默认语言）
    content_language: str = "auto"
    explanation_language: str = "zh"
    deck_languages: dict[str, str] = field(default_factory=dict)
    ai_provider: str = "ollama"
    ai_base_url: str = "http://127.0.0.1:11434"
    ai_model: str = ""
    ai_enabled: bool = False
    ai_timeout: float = 60.0
    ai_max_retries: int = 1
    ai_cache_ttl_hours: int = 24
    ai_temperature: float = 0.7
    ai_max_tokens: int = 0
    window_width: int = 1180
    window_height: int = 780
    extra: dict[str, Any] = field(default_factory=dict)

    def sanitized(self) -> "AppSettings":
        if self.theme not in THEMES:
            self.theme = "light"
        if self.language not in LANGUAGES:
            self.language = "zh"
        if self.content_language not in CONTENT_LANGUAGES:
            self.content_language = "auto"
        if self.explanation_language not in LANGUAGES:
            self.explanation_language = "zh"
        if not isinstance(self.deck_languages, dict):
            self.deck_languages = {}
        self.deck_languages = {
            str(key): str(value)
            for key, value in self.deck_languages.items()
            if value in CONTENT_LANGUAGES and value != "auto"
        }
        if self.ai_provider not in AI_PROVIDERS:
            self.ai_provider = "ollama"
        self.daily_goal = max(1, min(1000, int(self.daily_goal)))
        self.daily_new_goal = max(0, min(1000, int(self.daily_new_goal)))
        self.daily_review_goal = max(0, min(5000, int(self.daily_review_goal)))
        self.daily_minutes_goal = max(0, min(1440, int(self.daily_minutes_goal)))
        self.weekly_goal = max(0, min(10000, int(self.weekly_goal)))
        self.page_size = max(5, min(200, int(self.page_size)))
        self.ai_timeout = max(5.0, min(600.0, float(self.ai_timeout)))
        self.ai_max_retries = max(0, min(3, int(self.ai_max_retries)))
        self.ai_cache_ttl_hours = max(1, min(24 * 30, int(self.ai_cache_ttl_hours)))
        self.ai_temperature = max(0.0, min(2.0, float(self.ai_temperature)))
        self.ai_max_tokens = max(0, min(32000, int(self.ai_max_tokens)))
        return self

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "AppSettings":
        known = {f.name for f in fields(cls)}
        clean = {k: v for k, v in raw.items() if k in known}
        return cls(**clean).sanitized()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SettingsStore:
    """Load/save :class:`AppSettings` and the AI secret."""

    def __init__(self, config_path: Path, secrets_path: Path) -> None:
        self._config_path = config_path
        self._secrets_path = secrets_path
        self._settings = AppSettings()
        self._api_key = ""

    @property
    def settings(self) -> AppSettings:
        return self._settings

    @property
    def api_key(self) -> str:
        return self._api_key

    def load(self) -> AppSettings:
        if self._config_path.exists():
            try:
                raw = json.loads(self._config_path.read_text(encoding="utf-8"))
                self._settings = AppSettings.from_dict(raw)
            except (OSError, ValueError):
                # Corrupt config must never stop the app from starting.
                self._settings = AppSettings()
        if self._secrets_path.exists():
            try:
                raw = json.loads(self._secrets_path.read_text(encoding="utf-8"))
                self._api_key = str(raw.get("deepseek_api_key", ""))
            except (OSError, ValueError):
                self._api_key = ""
        return self._settings

    def save(self, settings: AppSettings | None = None) -> None:
        if settings is not None:
            self._settings = settings.sanitized()
        _atomic_write_json(self._config_path, self._settings.to_dict())

    def save_api_key(self, key: str) -> None:
        self._api_key = key.strip()
        payload = {"deepseek_api_key": self._api_key}
        _atomic_write_json(self._secrets_path, payload, private=True)


def _atomic_write_json(
    path: Path, payload: dict[str, Any], private: bool = False
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        if private:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
