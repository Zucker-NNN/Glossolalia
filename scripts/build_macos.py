#!/usr/bin/env python3
"""Build a macOS app bundle using the shared PyInstaller configuration.

This reuses the packaging logic from scripts/build_linux.py; only the final
archive differs (macOS zip of the .app).  It must be run on macOS.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

if sys.platform != "darwin":
    raise SystemExit("scripts/build_macos.py must be run on macOS")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_linux import DIST, pyinstaller, run, version, write_buildinfo  # noqa: E402


def main() -> int:
    ver = version()
    info = write_buildinfo(ver)
    bundle = pyinstaller()
    app = DIST / "Glossolalia.app"
    target = DIST / f"Glossolalia-{ver}-macos.zip"
    if app.exists():
        run(
            [
                "ditto",
                "-c",
                "-k",
                "--keepParent",
                str(app),
                str(target),
            ]
        )
    elif bundle.exists():
        run(["tar", "-czf", str(target), "-C", str(DIST), bundle.name])
    else:
        raise SystemExit(f"PyInstaller output not found in {DIST}")
    info["artifact"] = target.name
    (DIST / "build-info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    checksum = hashlib.sha256(target.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS").write_text(f"{checksum}  {target.name}\n", encoding="utf-8")
    print(f"\nPackage: {target} ({target.stat().st_size / 1024 / 1024:.1f} MiB)")
    print(f"SHA-256: {checksum}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
