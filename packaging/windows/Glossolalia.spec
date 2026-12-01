# -*- mode: python ; coding: utf-8 -*-
# Windows-native PyInstaller spec.
# Build with: py -3.13 -m PyInstaller packaging\windows\Glossolalia.spec

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parents[2]
APP = ROOT / "src"
CORE = ROOT / "vendor" / "core"

import PyQt6

datas = [
    (str(APP / "glossolalia" / "resources"), "glossolalia/resources"),
    (str(APP / "glossolalia" / "ai" / "prompts"), "glossolalia/ai/prompts"),
    (str(Path(PyQt6.__file__).resolve().parent / "Qt6" / "bin"), "PyQt6/Qt6/bin"),
]
hiddenimports = collect_submodules("anki")

a = Analysis(
    [str(ROOT / "scripts" / "entry.py")],
    pathex=[str(APP), str(CORE / "pylib"), str(CORE / "generated")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["mypy", "ruff"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Glossolalia",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT / "packaging" / "windows" / "glossolalia.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Glossolalia",
)
