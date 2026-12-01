#!/usr/bin/env bash
# Run Glossolalia directly from this source tree.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -x "$ROOT/.venv/bin/python" ]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="${PYTHON:-python3}"
fi
export PYTHONPATH="$ROOT/src:$ROOT/vendor/core/pylib:$ROOT/vendor/core/generated${PYTHONPATH:+:$PYTHONPATH}"
exec "$PY" -m glossolalia.app.main "$@"
