#!/usr/bin/env bash
# Glossolalia one-command build for Linux and macOS.
# Reuses scripts/build_linux.py (Linux) and scripts/build_macos.py (macOS).
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd -P)"
cd "$ROOT"

usage() {
    cat <<'EOF'
Glossolalia build script

Usage:
  ./build.sh [options]

Options:
  -h, --help       Show this help and exit.
  --skip-deps      Reuse an existing .venv without running pip (advanced/offline).

What it does:
  1. Finds Python 3.11+ (PYTHON=... can override).
  2. Creates/reuses .venv and installs requirements.txt + requirements-build.txt.
  3. On Linux: builds dist/glossolalia_<version>_amd64.deb and the bundle.
     On macOS: builds a .app zip under dist/.
  4. Prints artifact paths and exits non-zero on failure.

Requirements:
  Linux: Python 3.11+, dpkg-deb (Ubuntu: sudo apt install dpkg-dev), network for pip.
  macOS: Python 3.11+, Xcode command line tools, network for pip.

Examples:
  ./build.sh
  PYTHON=/opt/python3.13/bin/python3.13 ./build.sh
EOF
}

SKIP_DEPS=0
for arg in "$@"; do
    case "$arg" in
        -h|--help) usage; exit 0 ;;
        --skip-deps) SKIP_DEPS=1 ;;
        *) echo "[ERROR] Unknown option: $arg" >&2; usage >&2; exit 2 ;;
    esac
done

log()  { printf '\n[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
fail() { printf '\n[ERROR] %s\n' "$*" >&2; exit 1; }
on_error() {
    local status=$?
    printf '\n[ERROR] build.sh failed (line %s, exit %s).\n' "$1" "$status" >&2
    printf '[ERROR] See the messages above; artifacts are in dist/ if the build reached packaging.\n' >&2
    exit "$status"
}
trap 'on_error "$LINENO"' ERR

log "Project: $ROOT"
case "$(uname -s)" in
    Linux)  PLATFORM=linux ;;
    Darwin) PLATFORM=macos ;;
    *) fail "Unsupported operating system: $(uname -s). Use build.bat on Windows." ;;
esac
log "Platform: $PLATFORM"

[ -f requirements.txt ] || fail "requirements.txt is missing; are you in the project root?"
[ -f requirements-build.txt ] || fail "requirements-build.txt is missing."

# --- Python interpreter selection -------------------------------------------------
PYTHON_BIN=""
if [ -n "${PYTHON:-}" ]; then
    if command -v "$PYTHON" >/dev/null 2>&1 && "$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        PYTHON_BIN="$PYTHON"
    else
        fail "PYTHON='$PYTHON' is not a working Python 3.11+ interpreter."
    fi
else
    for candidate in python3.13 python3.12 python3.11 python3; do
        if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
            PYTHON_BIN="$(command -v "$candidate")"
            break
        fi
    done
fi
if [ -z "$PYTHON_BIN" ]; then
    fail "Python 3.11+ was not found. Install Python 3.13 and/or set PYTHON=/path/to/python3.13.
  Ubuntu: sudo apt install python3.13 python3.13-venv  (or use uv)
  macOS:  brew install python@3.13
Then re-run: PYTHON=/path/to/python3.13 ./build.sh"
fi
log "Python: $PYTHON_BIN ($("$PYTHON_BIN" -c 'import platform; print(platform.python_version())'))"

# --- Virtual environment ----------------------------------------------------------
VENV="$ROOT/.venv"
UV_CACHE_DIR="${UV_CACHE_DIR:-$ROOT/.uv-cache}"

venv_ok() {
    [ -x "$VENV/bin/python" ] || return 1
    "$VENV/bin/python" -c 'import sys, encodings; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1 || return 1
    "$VENV/bin/python" -m pip --version >/dev/null 2>&1
}

show_venv_log() {
    if [ "${GLOSSOLALIA_DEBUG:-0}" = "1" ] && [ -f "${1:-}" ]; then
        tail -8 "$1" >&2
    fi
}

create_venv() {
    local py="$1"
    local logfile
    rm -rf "$VENV"
    logfile="$(mktemp "${TMPDIR:-/tmp}/glossolalia-venv.XXXXXX" 2>/dev/null || true)"
    log "Creating virtual environment: $VENV"

    # Preferred: standard venv (works with distro Python + python3-venv).
    if "$py" -m venv "$VENV" >"${logfile:-/dev/null}" 2>&1 && venv_ok; then
        [ -n "$logfile" ] && rm -f "$logfile"
        return 0
    fi
    echo "[WARN] Standard venv creation failed for $py." >&2
    echo "[WARN] This is common for uv-managed standalone Python builds without ensurepip." >&2
    show_venv_log "${logfile:-}"
    rm -rf "$VENV"

    # Fallback: uv creates a venv and seeds pip without ensurepip.
    if command -v uv >/dev/null 2>&1; then
        log "Retrying with 'uv venv --seed' (cache: $UV_CACHE_DIR)..."
        if UV_CACHE_DIR="$UV_CACHE_DIR" uv venv --python "$py" --seed "$VENV" >"${logfile:-/dev/null}" 2>&1 && venv_ok; then
            [ -n "$logfile" ] && rm -f "$logfile"
            return 0
        fi
        echo "[WARN] uv venv fallback failed." >&2
        show_venv_log "${logfile:-}"
    fi

    # Never leave a half-created .venv behind: a broken python symlink would
    # otherwise make later manual commands fail with 'No module named encodings'.
    rm -rf "$VENV"
    [ -n "$logfile" ] && rm -f "$logfile"
    return 1
}

if venv_ok; then
    log "Using existing virtual environment: $VENV"
elif ! create_venv "$PYTHON_BIN"; then
    fail "Could not create a working .venv with $PYTHON_BIN.
  This interpreter may be a uv-managed standalone build without working
  ensurepip, or python3-venv is missing.
  Fix one of:
    Ubuntu: sudo apt install python3.13 python3.13-venv
            PYTHON=/usr/bin/python3.13 ./build.sh
    macOS:  brew install python@3.13
            PYTHON=/opt/homebrew/bin/python3.13 ./build.sh
    Or install/use uv, then re-run ./build.sh (it will use 'uv venv --seed').
  The partial .venv has been removed automatically."
fi
VENV_PY="$VENV/bin/python"

# --- Dependencies ----------------------------------------------------------------
hash_requirements() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum requirements.txt requirements-build.txt | sha256sum | awk '{print $1}'
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 requirements.txt requirements-build.txt | shasum -a 256 | awk '{print $1}'
    else
        echo "no-hash-tool"
    fi
}
REQ_HASH="$(hash_requirements)"
MARKER="$VENV/.glossolalia-deps"

deps_import_ok() {
    "$VENV_PY" -c 'import PyQt6, PyInstaller, requests, google.protobuf, orjson' >/dev/null 2>&1
}

if [ "$SKIP_DEPS" -eq 1 ]; then
    log "Skipping dependency installation (--skip-deps)."
    deps_import_ok || fail "Existing .venv is missing runtime/build dependencies; run ./build.sh without --skip-deps."
elif [ -f "$MARKER" ] && [ "$(cat "$MARKER" 2>/dev/null || true)" = "$REQ_HASH" ] && deps_import_ok; then
    log "Dependencies already installed (requirements unchanged)."
else
    log "Installing dependencies into .venv (network required)..."
    export PIP_DISABLE_PIP_VERSION_CHECK=1
    "$VENV_PY" -m pip install -r requirements.txt -r requirements-build.txt || fail \
        "pip install failed. Check network/proxy access to PyPI, then re-run ./build.sh.
  Offline rebuild: install dependencies manually, then run ./build.sh --skip-deps"
    printf '%s\n' "$REQ_HASH" > "$MARKER"
    deps_import_ok || fail "Dependencies were installed but imports still fail (PyQt6/PyInstaller)."
fi

# --- Platform packaging ----------------------------------------------------------
if [ "$PLATFORM" = "linux" ]; then
    command -v dpkg-deb >/dev/null 2>&1 || fail "dpkg-deb is required to build the .deb.
  Ubuntu: sudo apt install dpkg-dev"
    log "Building Linux bundle and .deb (scripts/build_linux.py)..."
    "$VENV_PY" scripts/build_linux.py
    ARTIFACT_DIR="$ROOT/dist"
    log "Build complete."
else
    command -v ditto >/dev/null 2>&1 || fail "macOS 'ditto' is required (part of macOS)."
    log "Building macOS app bundle (scripts/build_macos.py)..."
    "$VENV_PY" scripts/build_macos.py
    ARTIFACT_DIR="$ROOT/dist"
    log "Build complete."
fi

if [ -d "$ARTIFACT_DIR" ]; then
    echo
    echo "Artifacts in $ARTIFACT_DIR:"
    ls -lh "$ARTIFACT_DIR" | sed '1d'
fi
echo
echo "Done. Install on Ubuntu with: sudo apt install ./dist/glossolalia_<version>_amd64.deb"
