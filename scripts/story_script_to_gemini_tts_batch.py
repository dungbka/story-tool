#!/usr/bin/env python3
"""
Emit gemini_tts_batch.jsonl from script.json for scripts/gemini_tts_synthesize.py.

Reads per-character voice settings and optional gemini_tts block:

  "gemini_tts": {
    "model": "gemini-2.5-pro-tts",
    "default_prompt": "Warm Vietnamese children's storyteller..."
  },
  "voices": {
    "narrator": {
      "voice": "Leda",
      "language": "vi-VN",
      "model": "gemini-2.5-pro-tts",
      "prompt": "Optional per-character style prompt",
      "speaking_rate": 0.9
    }
  }

Chirp3 voice names (vi-VN-Chirp3-HD-Leda) are normalized to Gemini names (Leda).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gemini_tts_synthesize import DEFAULT_MODEL, DEFAULT_PROMPT_VI, normalize_gemini_voice  # noqa: E402


def iter_lines(script: dict):
    for scene in script.get("scenes", []):
        shots = scene.get("shots")
        if shots:
            for shot in shots:
                for line in shot.get("lines", []):
                    yield line
        else:
            for line in scene.get("lines", []):
                yield line


def resolve_prompt(voice_cfg: dict, gemini_defaults: dict) -> str:
    for key in ("prompt", "tts_prompt", "gemini_prompt"):
        val = voice_cfg.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    val = gemini_defaults.get("default_prompt")
    if isinstance(val, str) and val.strip():
        return val.strip()
    return DEFAULT_PROMPT_VI


def resolve_model(voice_cfg: dict, gemini_defaults: dict) -> str:
    for key in ("model", "tts_model", "gemini_model"):
        val = voice_cfg.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    val = gemini_defaults.get("model")
    if isinstance(val, str) and val.strip():
        return val.strip()
    return DEFAULT_MODEL


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("script", type=Path)
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output JSONL (default: <project>/gemini_tts_batch.jsonl)",
    )
    args = p.parse_args()

    script = json.loads(args.script.read_text(encoding="utf-8"))
    voices = script["voices"]
    gemini_defaults = script.get("gemini_tts") or {}
    root = args.script.parent
    out = args.output or root / "gemini_tts_batch.jsonl"

    rows = []
    for line in iter_lines(script):
        cid = line["character_id"]
        v = voices[cid]
        rows.append(
            {
                "text": line["text"],
                "output": str(root / line["audio"]),
                "voice": normalize_gemini_voice(v["voice"]),
                "language": v.get("language", "vi-VN"),
                "model": resolve_model(v, gemini_defaults),
                "prompt": resolve_prompt(v, gemini_defaults),
                "speaking_rate": v.get("speaking_rate", 0.92),
                "pitch": v.get("pitch", 0),
                "volume_gain_db": v.get("volume_gain_db", 0),
            }
        )

    with out.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} lines → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
