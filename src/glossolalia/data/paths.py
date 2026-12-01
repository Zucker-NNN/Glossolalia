"""Filesystem layout for Glossolalia's private data directory.

Glossolalia never reads or writes the original core data directory by default.
On Linux the base is ``$XDG_DATA_HOME/Glossolalia`` (``~/.local/share/Glossolalia``);
on Windows it is ``%APPDATA%\\Glossolalia``.  ``GLOSSOLALIA_BASE`` can override it
(used by portable installs and custom data locations).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def _default_base() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "Glossolalia"
        return Path.home() / "AppData" / "Roaming" / "Glossolalia"
    xdg_data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg_data) / "Glossolalia"


@dataclass(frozen=True)
class GlossolaliaPaths:
    """All paths used by Glossolalia (created lazily via :meth:`ensure`)."""

    base: Path

    @classmethod
    def resolve(cls, base: str | os.PathLike[str] | None = None) -> "GlossolaliaPaths":
        if base is None:
            base = os.environ.get("GLOSSOLALIA_BASE")
        return cls(Path(base).expanduser().resolve()) if base else cls(_default_base())

    @property
    def data_dir(self) -> Path:
        return self.base / "data"

    @property
    def collection_path(self) -> Path:
        return self.data_dir / "collection.anki2"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "collection.media"

    @property
    def logs_dir(self) -> Path:
        return self.base / "logs"

    @property
    def cache_dir(self) -> Path:
        return self.base / "cache"

    @property
    def backups_dir(self) -> Path:
        return self.base / "backups"

    @property
    def config_path(self) -> Path:
        return self.base / "config.json"

    @property
    def secrets_path(self) -> Path:
        return self.base / "secrets.json"

    def ensure(self) -> "GlossolaliaPaths":
        for folder in (
            self.base,
            self.data_dir,
            self.media_dir,
            self.logs_dir,
            self.cache_dir,
            self.backups_dir,
        ):
            folder.mkdir(parents=True, exist_ok=True)
            # Learning data is private: owner-only directories (ignored on Windows).
            try:
                folder.chmod(0o700)
            except OSError:
                pass
        return self

    def is_inside_base(self, path: str | os.PathLike[str]) -> bool:
        try:
            Path(path).resolve().relative_to(self.base)
            return True
        except ValueError:
            return False
