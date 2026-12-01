#!/usr/bin/env python3
"""Build Glossolalia for Linux: PyInstaller bundle + .deb.

Typical use (from the project root):

    python3.13 -m venv .venv
    .venv/bin/pip install -r requirements.txt -r requirements-build.txt
    .venv/bin/python scripts/build_linux.py

Outputs:
    dist/Glossolalia/                     self-contained bundle
    dist/glossolalia_1.0.0_amd64.deb      Ubuntu package
    dist/build-info.json
    dist/SHA256SUMS
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import PyQt6

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src"
CORE = ROOT / "vendor" / "core"
BUILD = ROOT / "build"
DIST = ROOT / "dist"
VERSION_FILE = APP / "glossolalia" / "__init__.py"


def version() -> str:
    match = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', VERSION_FILE.read_text(encoding="utf-8"))
    return match.group(1) if match else "0.0.0"


def digest(paths: list[Path]) -> str:
    sha = hashlib.sha256()
    for base in paths:
        for item in sorted(base.rglob("*")):
            if not item.is_file() or "__pycache__" in item.parts:
                continue
            if item.suffix.lower() in (".pyc", ".pyo", ".so", ".pyd", ".dll") or item.name == "_buildinfo.py":
                continue
            sha.update(str(item.relative_to(ROOT)).encode())
            sha.update(item.read_bytes())
    return sha.hexdigest()


def run(cmd: list[str], **kwargs) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def git_commit() -> str:
    """Return the short HEAD hash when building from a git checkout."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return ""
    return result.stdout.strip()


def write_buildinfo(ver: str) -> dict[str, str]:
    source = digest(
        [APP / "glossolalia", CORE / "pylib" / "anki", CORE / "generated" / "anki"]
    )
    stamp = datetime.now(timezone.utc)
    commit = git_commit()
    info = {
        "name": "Glossolalia",
        "version": ver,
        "build_number": stamp.strftime("%Y%m%d.%H%M%S"),
        "build_date": stamp.isoformat(timespec="seconds"),
        "source_sha256": source,
        "git_commit": commit or "unavailable",
    }
    (APP / "glossolalia" / "_buildinfo.py").write_text(
        '"""Generated build metadata."""\n\n'
        f'BUILD_NUMBER = "{info["build_number"]}"\n'
        f'BUILD_DATE = "{info["build_date"]}"\n'
        f'SOURCE_SHA256 = "{source}"\n'
        f'GIT_COMMIT = "{commit}"\n',
        encoding="utf-8",
    )
    return info


def rebuild_core() -> None:
    rust = ROOT / "vendor" / "rust"
    if not (rust / "Cargo.toml").exists():
        raise SystemExit("vendor/rust is missing; cannot rebuild the native bridge")
    run(["cargo", "build", "--release", "-p", "rsbridge"], cwd=rust)
    built = rust / "target" / "release" / "librsbridge.so"
    if not built.exists():
        raise SystemExit("cargo did not produce target/release/librsbridge.so")
    shutil.copy2(built, CORE / "generated" / "anki" / "_rsbridge.so")
    print("native bridge rebuilt:", built)


def pyinstaller() -> Path:
    try:
        import PyInstaller  # noqa: F401
    except ImportError as error:
        raise SystemExit(
            "PyInstaller is not installed. Run: .venv/bin/pip install -r requirements-build.txt"
        ) from error
    if DIST.exists():
        shutil.rmtree(DIST)
    work = BUILD / "pyinstaller"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    qt_lib = Path(PyQt6.__file__).resolve().parent / "Qt6" / "lib"
    if qt_lib.is_dir():
        env["LD_LIBRARY_PATH"] = str(qt_lib) + (
            os.pathsep + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else ""
        )
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onedir",
            "--windowed",
            "--name",
            "Glossolalia",
            "--paths",
            str(APP),
            "--paths",
            str(CORE / "pylib"),
            "--paths",
            str(CORE / "generated"),
            "--add-data",
            f"{APP / 'glossolalia' / 'resources'}:glossolalia/resources",
            "--add-data",
            f"{APP / 'glossolalia' / 'ai' / 'prompts'}:glossolalia/ai/prompts",
            "--collect-submodules",
            "anki",
            "--exclude-module",
            "mypy",
            "--exclude-module",
            "ruff",
            "--distpath",
            str(DIST),
            "--workpath",
            str(work),
            "--specpath",
            str(work),
            str(ROOT / "scripts" / "entry.py"),
        ],
        cwd=ROOT,
        env=env,
    )
    return DIST / "Glossolalia"


def startup_check(bundle: Path) -> None:
    """Fail the build if the frozen bundle cannot start (catches missing Qt libs)."""
    data_dir = BUILD / "startup-data"
    shutil.rmtree(data_dir, ignore_errors=True)
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["GLOSSOLALIA_BASE"] = str(data_dir)
    executable = bundle / "Glossolalia"
    if not executable.exists():
        raise SystemExit(f"frozen executable not found: {executable}")
    try:
        run([str(executable), "--startup-check"], env=env, timeout=120)
    finally:
        shutil.rmtree(data_dir, ignore_errors=True)


def make_deb(bundle: Path, ver: str, info: dict[str, str]) -> Path:
    staging = BUILD / "deb"
    if staging.exists():
        shutil.rmtree(staging)
    app = staging / "opt" / "glossolalia"
    app.mkdir(parents=True)
    shutil.copytree(bundle, app / "Glossolalia", symlinks=True)
    shutil.copy2(ROOT / "LICENSE", app / "LICENSE")
    shutil.copy2(ROOT / "README.md", app / "README.md")
    for readable in (app / "README.md", app / "LICENSE"):
        readable.chmod(0o644)

    bin_dir = staging / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    wrapper = bin_dir / "glossolalia"
    wrapper.write_text("#!/bin/sh\nexec /opt/glossolalia/Glossolalia/Glossolalia \"$@\"\n", encoding="utf-8")
    wrapper.chmod(0o755)

    apps = staging / "usr" / "share" / "applications"
    apps.mkdir(parents=True)
    shutil.copy2(ROOT / "packaging" / "linux" / "glossolalia.desktop", apps / "glossolalia.desktop")
    icons = staging / "usr" / "share" / "icons" / "hicolor" / "scalable" / "apps"
    icons.mkdir(parents=True)
    shutil.copy2(ROOT / "packaging" / "linux" / "glossolalia.svg", icons / "glossolalia.svg")

    doc = staging / "usr" / "share" / "doc" / "glossolalia"
    doc.mkdir(parents=True)
    shutil.copy2(ROOT / "LICENSE", doc / "copyright")
    shutil.copy2(ROOT / "README.md", doc / "README.md")
    for readable in (doc / "copyright", doc / "README.md"):
        readable.chmod(0o644)

    size_kb = sum(p.stat().st_size for p in app.rglob("*") if p.is_file()) // 1024
    control = staging / "DEBIAN" / "control"
    control.parent.mkdir(parents=True)
    depends = (
        "libc6 (>= 2.31), libstdc++6, libx11-6, libx11-xcb1, libxcb1, libxcb-cursor0, "
        "libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, "
        "libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, libxcb-xkb1, "
        "libxkbcommon0, libxkbcommon-x11-0, libegl1, libgl1, libfontconfig1, "
        "libdbus-1-3, libsm6, libice6, libasound2"
    )
    control.write_text(
        f"""Package: glossolalia
Version: {ver}
Section: education
Priority: optional
Architecture: amd64
Maintainer: Glossolalia maintainers <maintainers@localhost>
Installed-Size: {size_kb}
Depends: {depends}
Recommends: ollama
Description: Glossolalia - vocabulary learning with spaced repetition
 A local-first vocabulary learning desktop app with a modern interface,
 learning analytics, weak-word analysis, offline exercises and optional
 local or cloud AI support.
 .
 AI providers are optional and are not bundled.
""",
        encoding="utf-8",
    )
    for script_name, body in (
        ("postinst", "#!/bin/sh\nset -e\nif command -v update-desktop-database >/dev/null 2>&1; then\n  update-desktop-database -q /usr/share/applications || true\nfi\nexit 0\n"),
        ("postrm", "#!/bin/sh\n# User learning data is never removed by the package.\nexit 0\n"),
    ):
        script = staging / "DEBIAN" / script_name
        script.write_text(body, encoding="utf-8")
        script.chmod(0o755)

    target = DIST / f"glossolalia_{ver}_amd64.deb"
    run(["dpkg-deb", "--build", "--root-owner-group", str(staging), str(target)])
    (DIST / "build-info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild-core", action="store_true", help="rebuild the Rust bridge with cargo first")
    args = parser.parse_args()
    ver = version()
    info = write_buildinfo(ver)
    if args.rebuild_core:
        rebuild_core()
    bundle = pyinstaller()
    startup_check(bundle)
    deb = make_deb(bundle, ver, info)
    checksum = hashlib.sha256(deb.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS").write_text(f"{checksum}  {deb.name}\n", encoding="utf-8")
    print(f"\nPackage: {deb} ({deb.stat().st_size / 1024 / 1024:.1f} MiB)")
    print(f"SHA-256: {checksum}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
