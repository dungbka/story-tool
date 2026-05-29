#!/usr/bin/env python3
"""
Synthesize full podcast narration in ONE Gemini TTS API call.

Usage:
  .venv/bin/python scripts/podcast_tts_synthesize.py projects/foo/podcast.json
  .venv/bin/python scripts/podcast_tts_synthesize.py projects/foo/podcast.json --dry-run
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gemini_tts_synthesize import (  # noqa: E402
    _adc_access_token,
    default_config,
    normalize_gemini_voice,
    synthesize_mp3_resilient,
)
from gcp_adc import load_dotenv  # noqa: E402
from podcast_lib import build_narration, load_podcast, project_dir_from_script  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("podcast", type=Path, help="Path to podcast.json")
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output MP3 (default: audio/narration.mp3 beside podcast.json)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print narration length only")
    parser.add_argument("--voice", default=None, help="Override gemini_tts.voice (e.g. Leda, Sulafat)")
    args = parser.parse_args()

    load_dotenv()
    podcast_path = args.podcast.resolve()
    project_dir = project_dir_from_script(podcast_path)
    data = load_podcast(podcast_path)
    narration = build_narration(data)

    out_rel = data.get("audio", {}).get("narration") if isinstance(data.get("audio"), dict) else None
    output = Path(args.output) if args.output else project_dir / (out_rel or "audio/narration.mp3")

    tts = data.get("gemini_tts") or {}
    cfg = default_config()
    model = tts.get("model") or cfg["model"]
    lang = tts.get("language") or cfg["language"]
    voice = normalize_gemini_voice(args.voice or tts.get("voice") or cfg["voice"])
    prompt = tts.get("prompt") or cfg["prompt"]
    rate = float(tts.get("speaking_rate", cfg["speaking_rate"]))
    pitch = float(tts.get("pitch", 0.0))
    vol = float(tts.get("volume_gain_db", cfg["volume_gain_db"]))

    if args.dry_run:
        print(f"Narration chars: {len(narration)}")
        print(f"Would write: {output}")
        print(f"model={model!r} voice={voice!r}")
        return 0

    token = _adc_access_token()
    mp3 = synthesize_mp3_resilient(
        access_token=token,
        text=narration,
        language_code=lang,
        voice_name=voice,
        model_name=model,
        prompt=prompt,
        speaking_rate=rate,
        pitch=pitch,
        volume_gain_db=vol,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(mp3)

    narration_txt = project_dir / "narration.txt"
    narration_txt.write_text(narration, encoding="utf-8")
    print(f"Wrote {output} ({len(mp3)} bytes)")
    print(f"Wrote {narration_txt} ({len(narration)} chars)")
    print(f"model={model!r} voice={voice!r} lang={lang!r}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
