"""API key storage with OS keyring preference.

Order:
1. ``keyring`` (Windows Credential Manager / macOS Keychain / Secret Service)
   when the package and a working backend are available.
2. Fallback: ``<base>/secrets.json`` with ``0600`` permissions (documented risk:
   the key is protected only by filesystem permissions, not by an OS vault).

The key is never written to logs, config.json, exports or Git.
"""

from __future__ import annotations

import logging

from glossolalia.config.settings import SettingsStore

log = logging.getLogger("glossolalia.ai.secrets")
SERVICE_NAME = "glossolalia"


class SecretStore:
    def __init__(self, settings_store: SettingsStore) -> None:
        self._settings_store = settings_store
        self._keyring = None
        try:  # optional dependency; Glossolalia works without it
            import keyring  # type: ignore

            backend = keyring.get_keyring()
            self._keyring = keyring
            self.backend = "keyring"
            log.info("secret backend: keyring (%s)", backend.__class__.__name__)
        except Exception:
            self._keyring = None
            self.backend = "file"
            log.warning(
                "keyring unavailable; falling back to 0600 secrets.json (documented risk)"
            )

    def get(self, provider: str = "deepseek") -> str:
        if self._keyring is not None:
            try:
                value = self._keyring.get_password(SERVICE_NAME, provider)
                if value:
                    return value
            except Exception:  # pragma: no cover - backend failure
                log.warning("keyring read failed; falling back to file")
                self.backend = "file"
        return self._settings_store.api_key

    def set(self, provider: str, value: str) -> str:
        value = (value or "").strip()
        if self._keyring is not None:
            try:
                if value:
                    self._keyring.set_password(SERVICE_NAME, provider, value)
                else:
                    try:
                        self._keyring.delete_password(SERVICE_NAME, provider)
                    except Exception:
                        pass
                # Keep file fallback empty so a stale file cannot override.
                self._settings_store.save_api_key("")
                return "keyring"
            except Exception:  # pragma: no cover - backend failure
                log.warning("keyring write failed; falling back to file")
                self.backend = "file"
        self._settings_store.save_api_key(value)
        return "file"

    @property
    def warning(self) -> str:
        if self.backend == "file":
            return "当前使用 0600 文件保存 API Key（未检测到系统凭据管理器）"
        return "API Key 保存在系统凭据管理器中"
