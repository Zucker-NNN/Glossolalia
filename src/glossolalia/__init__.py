"""Glossolalia - a local-first vocabulary learning desktop application."""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

APP_NAME = "Glossolalia"
APP_ID = "glossolalia"
APP_VERSION = "1.0.0"
# Internal compatibility marker for backup manifests (never shown in the UI).
CORE_VERSION = "26.09.3"


def _bootstrap_vendored_core() -> None:
    """Make an editable/source install find the vendored learning core.

    The release bundle and ``scripts/run.sh`` already put these directories on
    ``sys.path``.  This fallback keeps ``pip install -e .`` + ``glossolalia``
    working from a checkout without requiring a separate Anki installation.
    """

    root = _Path(__file__).resolve().parents[2]
    for sub in ("pylib", "generated"):
        candidate = root / "vendor" / "core" / sub
        if candidate.is_dir() and str(candidate) not in _sys.path:
            _sys.path.insert(0, str(candidate))


_bootstrap_vendored_core()

__all__ = ["APP_NAME", "APP_ID", "APP_VERSION", "CORE_VERSION"]

