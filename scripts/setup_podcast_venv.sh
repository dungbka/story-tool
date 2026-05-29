#!/usr/bin/env bash
# Install stable-ts (Whisper forced alignment) into the project venv.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$ROOT/.venv"
if [[ ! -d "$VENV" ]]; then
  echo "Run bash scripts/setup_venv.sh first"
  exit 1
fi
"$VENV/bin/pip" install -r "$ROOT/scripts/requirements-podcast.txt"
echo "Podcast alignment ready: stable-ts in $VENV"
echo "First align run downloads Whisper weights (~150MB–3GB by model)."
