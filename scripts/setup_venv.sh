#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$ROOT/.venv"
python3 -m venv "$VENV"
"$VENV/bin/pip" install -r "$ROOT/scripts/requirements.txt"
echo "Ready: $VENV/bin/python"
echo "Requires: ffmpeg, gcloud ADC (gcloud auth application-default login)"
