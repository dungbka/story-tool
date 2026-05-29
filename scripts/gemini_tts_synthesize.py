#!/usr/bin/env python3
"""
Synthesize speech via Google Cloud Text-to-Speech — Gemini TTS models (REST + ADC).

Default model: gemini-2.5-pro-tts (expressive, style prompts). Also supports
gemini-2.5-flash-tts, gemini-3.1-flash-tts-preview, etc.

Usage:
  .venv/bin/python scripts/gemini_tts_synthesize.py synthesize \\
    --text "Ngay xua o quan Cao Binh." \\
    --prompt "Warm Vietnamese children's storyteller, clear and gentle." \\
    --voice Leda --language vi-VN \\
    --output /tmp/test.mp3

  .venv/bin/python scripts/gemini_tts_synthesize.py batch \\
    --manifest projects/foo/gemini_tts_batch.jsonl

  .venv/bin/python scripts/gemini_tts_synthesize.py list-voices
  .venv/bin/python scripts/gemini_tts_synthesize.py list-models

Docs: https://cloud.google.com/text-to-speech/docs/gemini-tts
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from contextlib import contextmanager

import requests

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from gcp_adc import get_access_token, load_dotenv, resolve_project  # noqa: E402

TTS_BASE = "https://texttospeech.googleapis.com/v1"

DEFAULT_MODEL = "gemini-2.5-pro-tts"
DEFAULT_LANGUAGE = "vi-VN"
DEFAULT_VOICE = "Leda"
DEFAULT_SPEAKING_RATE = 0.92
DEFAULT_VOLUME_GAIN_DB = 0.0

DEFAULT_PROMPT_VI = (
    "Sweet, warm, and expressive Vietnamese female voice. Fairy tale narrator style, "
    "gentle, kind, and enthusiastic. The tone should be magical and whimsical, with clear "
    "pronunciation and natural emotional shifts to capture a child's imagination. "
    "Medium-slow pace."
)

# Gemini-TTS voice catalog (see Cloud docs — names without Chirp3 prefix).
GEMINI_VOICES: list[tuple[str, str]] = [
    ("Achernar", "Female"),
    ("Achird", "Male"),
    ("Algenib", "Male"),
    ("Algieba", "Male"),
    ("Alnilam", "Male"),
    ("Aoede", "Female"),
    ("Autonoe", "Female"),
    ("Callirrhoe", "Female"),
    ("Charon", "Male"),
    ("Despina", "Female"),
    ("Enceladus", "Male"),
    ("Erinome", "Female"),
    ("Fenrir", "Male"),
    ("Gacrux", "Female"),
    ("Iapetus", "Male"),
    ("Kore", "Female"),
    ("Laomedeia", "Female"),
    ("Leda", "Female"),
    ("Orus", "Male"),
    ("Pulcherrima", "Female"),
    ("Puck", "Male"),
    ("Rasalgethi", "Male"),
    ("Sadachbia", "Male"),
    ("Sadaltager", "Male"),
    ("Schedar", "Male"),
    ("Sulafat", "Female"),
    ("Umbriel", "Male"),
    ("Vindemiatrix", "Female"),
    ("Zephyr", "Female"),
    ("Zubenelgenubi", "Male"),
]

GEMINI_TTS_MODELS = [
    ("gemini-2.5-pro-tts", "High quality, style control, multi-speaker"),
    ("gemini-2.5-flash-tts", "Lower latency, good quality"),
    ("gemini-2.5-flash-lite-preview-tts", "Cost-efficient preview"),
    ("gemini-3.1-flash-tts-preview", "Latest flash preview"),
]

_CHIRP_VOICE_RE = re.compile(
    r"^(?:[a-z]{2}-[A-Z]{2}-)?(?:Chirp3-HD-|Neural2-|Wavenet-|Standard-)?(.+)$",
    re.IGNORECASE,
)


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


def _request_timeout(text_len: int) -> int:
    """Long narration (podcast) needs more than 180s."""
    base = int(os.environ.get("GEMINI_TTS_TIMEOUT", "180"))
    if text_len > 800:
        return max(base, 600)
    if text_len > 400:
        return max(base, 300)
    return base


def env_float(key: str, default: float) -> float:
    raw = os.environ.get(key, "").strip()
    if not raw:
        return default
    return float(raw)


def normalize_gemini_voice(voice_name: str) -> str:
    """Map vi-VN-Chirp3-HD-Leda → Leda for Gemini-TTS voice.name."""
    name = voice_name.strip()
    if not name:
        return DEFAULT_VOICE
    m = _CHIRP_VOICE_RE.match(name)
    if m:
        short = m.group(1)
        # Preserve API casing for known voices (e.g. Leda not leda).
        for canonical, _ in GEMINI_VOICES:
            if canonical.lower() == short.lower():
                return canonical
        return short[:1].upper() + short[1:] if short else name
    return name


def default_config() -> dict[str, str | float]:
    load_dotenv()
    return {
        "model": os.environ.get("GEMINI_TTS_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        "language": os.environ.get("GEMINI_TTS_LANGUAGE", DEFAULT_LANGUAGE).strip()
        or DEFAULT_LANGUAGE,
        "voice": normalize_gemini_voice(
            os.environ.get("GEMINI_TTS_VOICE", DEFAULT_VOICE).strip() or DEFAULT_VOICE
        ),
        "prompt": os.environ.get("GEMINI_TTS_PROMPT", DEFAULT_PROMPT_VI).strip()
        or DEFAULT_PROMPT_VI,
        "speaking_rate": env_float("GEMINI_TTS_SPEAKING_RATE", DEFAULT_SPEAKING_RATE),
        "volume_gain_db": env_float("GEMINI_TTS_VOLUME_GAIN_DB", DEFAULT_VOLUME_GAIN_DB),
    }


def _build_synthesize_body(
    *,
    text: str,
    language_code: str,
    voice_name: str,
    model_name: str,
    prompt: str | None,
    speaking_rate: float,
    pitch: float,
    volume_gain_db: float,
) -> dict:
    voice = normalize_gemini_voice(voice_name)
    inp: dict[str, str] = {"text": text}
    if prompt and prompt.strip():
        inp["prompt"] = prompt.strip()

    body: dict = {
        "input": inp,
        "voice": {
            "languageCode": language_code,
            "name": voice,
            "modelName": model_name,
        },
        "audioConfig": {
            "audioEncoding": "MP3",
            "speakingRate": speaking_rate,
            "pitch": pitch,
            "volumeGainDb": volume_gain_db,
        },
    }
    return body


def synthesize_mp3(
    *,
    access_token: str,
    text: str,
    language_code: str,
    voice_name: str,
    model_name: str,
    prompt: str | None = None,
    speaking_rate: float = DEFAULT_SPEAKING_RATE,
    pitch: float = 0.0,
    volume_gain_db: float = 0.0,
) -> bytes:
    body = _build_synthesize_body(
        text=text,
        language_code=language_code,
        voice_name=voice_name,
        model_name=model_name,
        prompt=prompt,
        speaking_rate=speaking_rate,
        pitch=pitch,
        volume_gain_db=volume_gain_db,
    )
    project = _resolve_adc_project(None, access_token)
    resp = requests.post(
        f"{TTS_BASE}/text:synthesize",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=utf-8",
            "x-goog-user-project": project,
        },
        json=body,
        timeout=_request_timeout(len(text)),
    )
    if resp.ok:
        data = resp.json()
        b64 = data.get("audioContent")
        if b64:
            return base64.b64decode(b64)
        raise RuntimeError(f"No audioContent in response: {json.dumps(data)[:500]}")

    # Some doc examples use snake_case model_name — retry once if modelName rejected.
    err_text = resp.text[:2000]
    if resp.status_code == 400 and "modelName" in body.get("voice", {}):
        alt = dict(body)
        alt["voice"] = dict(body["voice"])
        alt["voice"]["model_name"] = alt["voice"].pop("modelName")
        resp2 = requests.post(
            f"{TTS_BASE}/text:synthesize",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=utf-8",
                "x-goog-user-project": project,
            },
            json=alt,
            timeout=_request_timeout(len(text)),
        )
        if resp2.ok:
            data = resp2.json()
            b64 = data.get("audioContent")
            if b64:
                return base64.b64decode(b64)

    raise RuntimeError(f"Gemini TTS API {resp.status_code}: {err_text}")


def synthesize_mp3_resilient(
    *,
    access_token: str,
    text: str,
    language_code: str,
    voice_name: str,
    model_name: str,
    prompt: str | None = None,
    speaking_rate: float = DEFAULT_SPEAKING_RATE,
    pitch: float = 0.0,
    volume_gain_db: float = 0.0,
) -> bytes:
    try:
        return synthesize_mp3(
            access_token=access_token,
            text=text,
            language_code=language_code,
            voice_name=voice_name,
            model_name=model_name,
            prompt=prompt,
            speaking_rate=speaking_rate,
            pitch=pitch,
            volume_gain_db=volume_gain_db,
        )
    except RuntimeError as err:
        msg = str(err).lower()
        if pitch == 0 or "pitch" not in msg or "400" not in msg:
            raise
        print(
            f"Warning: model={model_name!r} voice={voice_name!r} "
            f"rejected pitch={pitch}; retrying with pitch=0",
            file=sys.stderr,
        )
        return synthesize_mp3(
            access_token=access_token,
            text=text,
            language_code=language_code,
            voice_name=voice_name,
            model_name=model_name,
            prompt=prompt,
            speaking_rate=speaking_rate,
            pitch=0.0,
            volume_gain_db=volume_gain_db,
        )


def cmd_synthesize(args: argparse.Namespace) -> int:
    token = _adc_access_token()
    cfg = default_config()
    model = args.model or cfg["model"]
    lang = args.language or cfg["language"]
    voice = normalize_gemini_voice(args.voice or cfg["voice"])
    prompt = args.prompt if args.prompt is not None else cfg["prompt"]
    rate = args.speaking_rate if args.speaking_rate is not None else cfg["speaking_rate"]
    vol = args.volume_gain_db if args.volume_gain_db is not None else cfg["volume_gain_db"]

    mp3 = synthesize_mp3_resilient(
        access_token=token,
        text=args.text,
        language_code=lang,
        voice_name=voice,
        model_name=model,
        prompt=prompt,
        speaking_rate=float(rate),
        pitch=args.pitch,
        volume_gain_db=float(vol),
    )
    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "wb") as f:
        f.write(mp3)
    print(
        f"Wrote {args.output} ({len(mp3)} bytes) "
        f"model={model!r} voice={voice!r} lang={lang!r}"
    )
    return 0


def cmd_list_voices(_args: argparse.Namespace) -> int:
    for name, gender in GEMINI_VOICES:
        print(f"{name}\t{gender}")
    print(f"Total: {len(GEMINI_VOICES)} (Gemini-TTS catalog)")
    return 0


def cmd_list_models(_args: argparse.Namespace) -> int:
    for model_id, desc in GEMINI_TTS_MODELS:
        print(f"{model_id}\t{desc}")
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    """
    JSONL per line:
      text, output (required)
      voice, language, model, prompt (optional)
      speaking_rate, pitch, volume_gain_db (optional)
    """
    token = _adc_access_token()
    cfg = default_config()
    count = 0
    with open(args.manifest, encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            row = json.loads(line)
            text = row["text"]
            output = row["output"]
            model = row.get("model", cfg["model"])
            lang = row.get("language", cfg["language"])
            voice = normalize_gemini_voice(row.get("voice", cfg["voice"]))
            prompt = row.get("prompt", cfg["prompt"])
            rate = float(row.get("speaking_rate", cfg["speaking_rate"]))
            pitch = float(row.get("pitch", 0.0))
            vol = float(row.get("volume_gain_db", cfg["volume_gain_db"]))

            if args.dry_run:
                print(f"  [{line_no}] {output!r} model={model!r} voice={voice!r}")
                continue

            mp3 = synthesize_mp3_resilient(
                access_token=token,
                text=text,
                language_code=lang,
                voice_name=voice,
                model_name=model,
                prompt=prompt,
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
    common.add_argument(
        "--voice",
        default=None,
        help="Gemini voice name, e.g. Leda (Chirp3 prefix is stripped automatically)",
    )
    common.add_argument(
        "--model",
        default=None,
        help=f"Gemini TTS model (default: {DEFAULT_MODEL})",
    )
    common.add_argument(
        "--prompt",
        default=None,
        help="Style / delivery instructions (natural language, English or Vietnamese)",
    )
    common.add_argument("--speaking-rate", type=float, default=None)
    common.add_argument("--pitch", type=float, default=0.0)
    common.add_argument("--volume-gain-db", type=float, default=None)

    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("synthesize", parents=[common], help="Text to MP3 via Gemini TTS")
    s.add_argument("--text", required=True)
    s.add_argument("--output", required=True)
    s.set_defaults(func=cmd_synthesize)

    sub.add_parser("list-voices", help="Print Gemini-TTS voice names").set_defaults(
        func=cmd_list_voices
    )
    sub.add_parser("list-models", help="Print Gemini-TTS model IDs").set_defaults(
        func=cmd_list_models
    )

    b = sub.add_parser("batch", help="Batch from JSONL manifest")
    b.add_argument("--manifest", required=True)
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
