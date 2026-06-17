#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_LOCAL="$ROOT/.env"
if [[ -f "$ENV_LOCAL" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$ENV_LOCAL"
  set +a
fi
PYTHON="${ROOT}/.venv-sheets/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  echo "Missing .venv-sheets — run: python3 -m venv .venv-sheets && .venv-sheets/bin/pip install -r scripts/requirements-sheets.txt" >&2
  exit 1
fi
exec "$PYTHON" "$ROOT/scripts/task_dispatcher_antigravity.py" "$@"
