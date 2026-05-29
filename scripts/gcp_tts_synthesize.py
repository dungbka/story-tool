#!/usr/bin/env python3
"""
Synthesize speech to MP3 via Google Cloud Text-to-Speech (REST + ADC).

Usage:
  .venv/bin/python scripts/gcp_tts_synthesize.py synthesize \\
    --text "Ngày xưa có một chú thỏ." --voice vi-VN-Neural2-A \\
    --language vi-VN --output audio/scene_01_narrator.mp3

  .venv/bin/python scripts/gcp_tts_synthesize.py list-voices --language vi-VN

  .venv/bin/python scripts/gcp_tts_synthesize.py batch --manifest voices_manifest.jsonl
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from contextlib import contextmanager

import requests

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from gcp_adc import get_access_token, load_dotenv, resolve_project  # noqa: E402

TTS_BASE = "https://texttospeech.googleapis.com/v1"
DEFAULT_LANGUAGE = "vi-VN"
DEFAULT_VOICE = "vi-VN-Neural2-A"
DEFAULT_SPEAKING_RATE = 0.92
DEFAULT_VOLUME_GAIN_DB = 0.0


@contextmanager
def _adc_credentials_context():
    saved = os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
    try:
        yield
    finally:
        if saved is not None:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = saved


def _adc_access_token() -> str:
    with _adc_credentials_context():
        return get_access_token()


def _resolve_adc_project(explicit: str | None, token: str) -> str:
    with _adc_credentials_context():
        return resolve_project(explicit, access_token=token)


def env_float(key: str, default: float) -> float:
    raw = os.environ.get(key, "").strip()
    if not raw:
        return default
    return float(raw)


def default_voice_config() -> tuple[str, str, float, float]:
    load_dotenv()
    lang = os.environ.get("TTS_LANGUAGE_CODE", DEFAULT_LANGUAGE).strip() or DEFAULT_LANGUAGE
    name = os.environ.get("TTS_VOICE_NAME", DEFAULT_VOICE).strip() or DEFAULT_VOICE
    rate = env_float("TTS_SPEAKING_RATE", DEFAULT_SPEAKING_RATE)
    vol = env_float("TTS_VOLUME_GAIN_DB", DEFAULT_VOLUME_GAIN_DB)
    return lang, name, rate, vol


def synthesize_mp3(
    *,
    access_token: str,
    text: str,
    language_code: str,
    voice_name: str,
    speaking_rate: float,
    pitch: float = 0.0,
    volume_gain_db: float = 0.0,
) -> bytes:
    body = {
        "input": {"text": text},
        "voice": {"languageCode": language_code, "name": voice_name},
        "audioConfig": {
            "audioEncoding": "MP3",
            "speakingRate": speaking_rate,
            "pitch": pitch,
            "volumeGainDb": volume_gain_db,
        },
    }
    resp = requests.post(
        f"{TTS_BASE}/text:synthesize",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=utf-8",
            "x-goog-user-project": _resolve_adc_project(None, access_token),
        },
        json=body,
        timeout=120,
    )
    if not resp.ok:
        raise RuntimeError(f"Cloud TTS API {resp.status_code}: {resp.text[:2000]}")

    data = resp.json()
    b64 = data.get("audioContent")
    if not b64:
        raise RuntimeError(f"No audioContent in response: {json.dumps(data)[:500]}")
    return base64.b64decode(b64)


def synthesize_mp3_resilient(
    *,
    access_token: str,
    text: str,
    language_code: str,
    voice_name: str,
    speaking_rate: float,
    pitch: float = 0.0,
    volume_gain_db: float = 0.0,
) -> bytes:
    """Synthesize MP3; if voice rejects pitch, retry once with pitch=0."""
    try:
        return synthesize_mp3(
            access_token=access_token,
            text=text,
            language_code=language_code,
            voice_name=voice_name,
            speaking_rate=speaking_rate,
            pitch=pitch,
            volume_gain_db=volume_gain_db,
        )
    except RuntimeError as err:
        msg = str(err).lower()
        if pitch == 0 or "pitch" not in msg or "400" not in msg:
            raise
        print(
            f"Warning: {voice_name!r} does not support pitch={pitch}; retrying with pitch=0",
            file=sys.stderr,
        )
        return synthesize_mp3(
            access_token=access_token,
            text=text,
            language_code=language_code,
            voice_name=voice_name,
            speaking_rate=speaking_rate,
            pitch=0.0,
            volume_gain_db=volume_gain_db,
        )


def list_voices(access_token: str, language_code: str | None) -> list[dict]:
    params = {}
    if language_code:
        params["languageCode"] = language_code
    resp = requests.get(
        f"{TTS_BASE}/voices",
        headers={
            "Authorization": f"Bearer {access_token}",
            "x-goog-user-project": _resolve_adc_project(None, access_token),
        },
        params=params,
        timeout=60,
    )
    if not resp.ok:
        raise RuntimeError(f"Cloud TTS voices {resp.status_code}: {resp.text[:2000]}")
    return resp.json().get("voices", [])


def cmd_synthesize(args: argparse.Namespace) -> int:
    token = _adc_access_token()
    lang, voice, rate, vol = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate
    if args.volume_gain_db is not None:
        vol = args.volume_gain_db

    mp3 = synthesize_mp3_resilient(
        access_token=token,
        text=args.text,
        language_code=lang,
        voice_name=voice,
        speaking_rate=rate,
        pitch=args.pitch,
        volume_gain_db=vol,
    )
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "wb") as f:
        f.write(mp3)
    print(f"Wrote {args.output} ({len(mp3)} bytes) voice={voice!r}")
    return 0


def cmd_list_voices(args: argparse.Namespace) -> int:
    token = _adc_access_token()
    voices = list_voices(token, args.language)
    for v in voices:
        langs = ", ".join(v.get("languageCodes", []))
        print(f"{v.get('name')}\t{v.get('ssmlGender')}\t{langs}")
    print(f"Total: {len(voices)}")
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    """Each JSONL line: text, output, voice, language?, speaking_rate?, pitch?"""
    token = _adc_access_token()
    default_lang, default_voice, default_rate, default_vol = default_voice_config()
    count = 0
    with open(args.manifest, encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            row = json.loads(line)
            text = row["text"]
            output = row["output"]
            voice = row.get("voice", default_voice)
            lang = row.get("language", default_lang)
            rate = float(row.get("speaking_rate", default_rate))
            pitch = float(row.get("pitch", 0.0))
            vol = float(row.get("volume_gain_db", default_vol))
            if args.dry_run:
                print(f"  [{line_no}] {output!r} voice={voice!r}")
                continue
            mp3 = synthesize_mp3_resilient(
                access_token=token,
                text=text,
                language_code=lang,
                voice_name=voice,
                speaking_rate=rate,
                pitch=pitch,
                volume_gain_db=vol,
            )
            os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
            with open(output, "wb") as out_f:
                out_f.write(mp3)
            print(f"  [{line_no}] {output} ({len(mp3)} bytes)")
            count += 1
    print(f"Done. {count} file(s).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--language", default=None, help="BCP-47, e.g. vi-VN")
    common.add_argument("--voice", default=None, help="Voice name, e.g. vi-VN-Neural2-A")
    common.add_argument("--speaking-rate", type=float, default=None)
    common.add_argument("--pitch", type=float, default=0.0)
    common.add_argument("--volume-gain-db", type=float, default=None)

    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("synthesize", parents=[common], help="Text to MP3")
    s.add_argument("--text", required=True)
    s.add_argument("--output", required=True)
    s.set_defaults(func=cmd_synthesize)

    lv = sub.add_parser("list-voices", help="List available voices")
    lv.add_argument("--language", default="vi-VN")
    lv.set_defaults(func=cmd_list_voices)

    b = sub.add_parser("batch", help="Batch from JSONL manifest")
    b.add_argument("--manifest", required=True, help="JSONL: text, output, voice, ...")
    b.add_argument("--dry-run", action="store_true")
    b.set_defaults(func=cmd_batch)

    return p


def main() -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
