#!/usr/bin/env python3
"""
Synthesize full podcast narration in ONE TTS API call (Gemini or ElevenLabs).

Usage:
  .venv/bin/python scripts/podcast_tts_synthesize.py projects/foo/podcast.json
  .venv/bin/python scripts/podcast_tts_synthesize.py projects/foo/podcast.json --provider elevenlabs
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


def resolve_provider(cli: str | None, podcast_data: dict) -> str:
    if cli:
        return cli
    from_json = (podcast_data.get("tts_provider") or "").strip().lower()
    if from_json in ("gemini", "elevenlabs"):
        return from_json
    env = os.environ.get("PODCAST_TTS_PROVIDER", "gemini").strip().lower()
    return env if env in ("gemini", "elevenlabs") else "gemini"


def synthesize_gemini(
    *,
    narration: str,
    podcast_data: dict,
    voice_override: str | None,
) -> tuple[bytes, str]:
    tts = podcast_data.get("gemini_tts") or {}
    cfg = default_config()
    model = tts.get("model") or cfg["model"]
    lang = tts.get("language") or cfg["language"]
    voice = normalize_gemini_voice(voice_override or tts.get("voice") or cfg["voice"])
    prompt = tts.get("prompt") or cfg["prompt"]
    rate = float(tts.get("speaking_rate", cfg["speaking_rate"]))
    pitch = float(tts.get("pitch", 0.0))
    vol = float(tts.get("volume_gain_db", cfg["volume_gain_db"]))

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
    meta = f"model={model!r} voice={voice!r} lang={lang!r}"
    return mp3, meta


def synthesize_elevenlabs(
    *,
    narration: str,
    podcast_data: dict,
    voice_id_override: str | None,
) -> tuple[bytes, str]:
    from elevenlabs_tts_synthesize import (  # noqa: E402
        default_config,
        synthesize_mp3_with_key_rotation,
    )
    from elevenlabs_keys import mask_key  # noqa: E402

    tts = podcast_data.get("elevenlabs_tts") or {}
    cfg = default_config()
    voice_id = (voice_id_override or tts.get("voice_id") or cfg["voice_id"]).strip()
    if not voice_id:
        raise SystemExit("Set ELEVENLABS_VOICE_ID in .env or elevenlabs_tts.voice_id in podcast.json")

    model_id = tts.get("model_id") or cfg["model_id"]
    mp3, key_used = synthesize_mp3_with_key_rotation(
        text=narration,
        voice_id=voice_id,
        model_id=model_id,
        output_format=tts.get("output_format") or cfg["output_format"],
        stability=float(tts.get("stability", cfg["stability"])),
        similarity_boost=float(tts.get("similarity_boost", cfg["similarity_boost"])),
        style=float(tts.get("style", cfg["style"])),
        use_speaker_boost=bool(tts.get("use_speaker_boost", cfg["use_speaker_boost"])),
    )
    meta = f"provider=elevenlabs voice_id={voice_id!r} model={model_id!r} key={mask_key(key_used)}"
    return mp3, meta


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
    parser.add_argument(
        "--provider",
        choices=["gemini", "elevenlabs"],
        default=None,
        help="TTS backend (default: PODCAST_TTS_PROVIDER or gemini)",
    )
    parser.add_argument("--voice", default=None, help="Override gemini_tts.voice (Gemini only)")
    parser.add_argument(
        "--voice-id",
        default=None,
        help="Override ELEVENLABS_VOICE_ID / elevenlabs_tts.voice_id (ElevenLabs only)",
    )
    args = parser.parse_args()

    load_dotenv()
    podcast_path = args.podcast.resolve()
    project_dir = project_dir_from_script(podcast_path)
    data = load_podcast(podcast_path)
    narration = build_narration(data)
    provider = resolve_provider(args.provider, data)

    out_rel = data.get("audio", {}).get("narration") if isinstance(data.get("audio"), dict) else None
    output = Path(args.output) if args.output else project_dir / (out_rel or "audio/narration.mp3")

    if args.dry_run:
        print(f"Narration chars: {len(narration)}")
        print(f"Would write: {output}")
        print(f"provider={provider!r}")
        return 0

    if provider == "elevenlabs":
        mp3, meta = synthesize_elevenlabs(
            narration=narration,
            podcast_data=data,
            voice_id_override=args.voice_id,
        )
    else:
        mp3, meta = synthesize_gemini(
            narration=narration,
            podcast_data=data,
            voice_override=args.voice,
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(mp3)

    narration_txt = project_dir / "narration.txt"
    narration_txt.write_text(narration, encoding="utf-8")
    print(f"Wrote {output} ({len(mp3)} bytes)")
    print(f"Wrote {narration_txt} ({len(narration)} chars)")
    print(meta)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
