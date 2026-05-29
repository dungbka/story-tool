#!/usr/bin/env python3
"""
Synthesize speech to MP3 via Google Cloud Text-to-Speech (REST + ADC).

Auth (no service account JSON):
  gcloud auth application-default login

Config (.env or flags):
  GOOGLE_CLOUD_PROJECT, TTS_LANGUAGE_CODE, TTS_VOICE_NAME, TTS_SPEAKING_RATE

Examples:
  scripts/.venv-gcp-tts/bin/python scripts/gcp_tts_synthesize.py synthesize \\
    --text "A" --output asset/_gen_test/letter_a.mp3

  scripts/.venv-gcp-tts/bin/python scripts/gcp_tts_synthesize.py list-voices \\
    --language vi-VN

  scripts/.venv-gcp-tts/bin/python scripts/gcp_tts_synthesize.py alphabet-vi \\
    --slot voice1 --asset alpha_006
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys

import requests

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from contextlib import contextmanager

from gcp_adc import get_access_token, load_dotenv, resolve_project  # noqa: E402


@contextmanager
def _adc_credentials_context():
    """Cloud TTS uses gcloud user ADC, not the Sheets service account JSON."""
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

TTS_BASE = "https://texttospeech.googleapis.com/v1"
ROOT = os.path.dirname(SCRIPT_DIR)
VI_OUT_ROOT = os.path.join(ROOT, "asset", "card", "alphabet", "vi")
NUM_OUT_ROOT = os.path.join(ROOT, "asset", "card", "num")
COL_OUT_ROOT = os.path.join(ROOT, "asset", "card", "col")
SHAP_OUT_ROOT = os.path.join(ROOT, "asset", "card", "shap")
TRAN_OUT_ROOT = os.path.join(ROOT, "asset", "card", "tran")
ANI_OUT_ROOT = os.path.join(ROOT, "asset", "card", "ani")
FRUI_OUT_ROOT = os.path.join(ROOT, "asset", "card", "frui")

DEFAULT_LANGUAGE = "vi-VN"
DEFAULT_VOICE = "vi-VN-Neural2-A"
DEFAULT_SPEAKING_RATE = 0.92


def env_float(key: str, default: float) -> float:
    raw = os.environ.get(key, "").strip()
    if not raw:
        return default
    return float(raw)


def default_voice_config() -> tuple[str, str, float]:
    load_dotenv()
    lang = os.environ.get("TTS_LANGUAGE_CODE", DEFAULT_LANGUAGE).strip() or DEFAULT_LANGUAGE
    name = os.environ.get("TTS_VOICE_NAME", DEFAULT_VOICE).strip() or DEFAULT_VOICE
    rate = env_float("TTS_SPEAKING_RATE", DEFAULT_SPEAKING_RATE)
    return lang, name, rate


def synthesize_mp3(
    *,
    access_token: str,
    text: str,
    language_code: str,
    voice_name: str,
    speaking_rate: float,
    pitch: float = 0.0,
) -> bytes:
    body = {
        "input": {"text": text},
        "voice": {"languageCode": language_code, "name": voice_name},
        "audioConfig": {
            "audioEncoding": "MP3",
            "speakingRate": speaking_rate,
            "pitch": pitch,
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


def list_voices(access_token: str, language_code: str | None) -> list[dict]:
    params = {}
    if language_code:
        params["languageCode"] = language_code
    resp = requests.get(
        f"{TTS_BASE}/voices",
        headers={"Authorization": f"Bearer {access_token}"},
        params=params,
        timeout=60,
    )
    # not ok raise
    if not resp.ok:
        raise RuntimeError(f"Cloud TTS voices {resp.status_code}: {resp.text[:2000]}")
    return resp.json().get("voices", [])


def _fetch_color_vi_voice_rows() -> list[tuple[str, str, str]]:
    try:
        from genai_asset.sheet_color import fetch_color_voice_rows

        return fetch_color_voice_rows()
    except ImportError:
        pass

    return [("col_001", "màu đỏ", "quả táo có màu đỏ")]


def _sync_color_vi_sheet(fn_name: str) -> None:
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from genai_asset import sheet_color; "
            "getattr(sheet_color, %r)()"
        ) % (SCRIPT_DIR, fn_name)
        subprocess.run([sheets_py, "-c", code], check=True, env=os.environ)
        return
    from genai_asset import sheet_color

    getattr(sheet_color, fn_name)()


def _fetch_alphabet_vi_voice_rows() -> list[tuple[str, str, str]]:
    try:
        from genai_asset.sheet_alphabet_vi import fetch_alphabet_vi_rows

        rows = fetch_alphabet_vi_rows()
        return [(name, letter, phrase) for name, letter, phrase in rows]
    except ImportError:
        pass

    # Fallback aligned with sheet data
    from genai_asset.sheet_alphabet_vi import FALLBACK_ROWS

    return [(n, a, b) for n, a, b in FALLBACK_ROWS]


def cmd_synthesize(args: argparse.Namespace) -> int:
    token = _adc_access_token()
    lang, voice, rate = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate

    mp3 = synthesize_mp3(
        access_token=token,
        text=args.text,
        language_code=lang,
        voice_name=voice,
        speaking_rate=rate,
        pitch=args.pitch,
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


def _sync_num_vi_sheet(fn_name: str) -> None:
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from genai_asset import sheet_num_vi; "
            "getattr(sheet_num_vi, %r)()"
        ) % (SCRIPT_DIR, fn_name)
        subprocess.run([sheets_py, "-c", code], check=True, env=os.environ)
        return
    from genai_asset import sheet_num_vi

    getattr(sheet_num_vi, fn_name)()


def _fetch_num_vi_voice_rows() -> list[tuple[str, str, str, str]]:
    import json
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import json, sys; sys.path.insert(0, %r); "
            "from genai_asset.sheet_num_vi import fetch_num_vi_voice_rows; "
            "print(json.dumps(fetch_num_vi_voice_rows()))"
        ) % SCRIPT_DIR
        out = subprocess.check_output([sheets_py, "-c", code], env=os.environ, text=True)
        return [tuple(row) for row in json.loads(out)]

    from genai_asset.sheet_num_vi import fetch_num_vi_voice_rows

    return fetch_num_vi_voice_rows()


def cmd_num_vi(args: argparse.Namespace) -> int:
    rows = _fetch_num_vi_voice_rows()
    jobs: list[tuple[str, str, str, str]] = []
    for asset_name, num_type, word, phrase in rows:
        if args.asset and asset_name != args.asset:
            continue
        if args.slot == "voice1":
            jobs.append((asset_name, num_type, word, word))
        elif args.slot == "voice2":
            jobs.append((asset_name, num_type, phrase, phrase))
        else:
            raise ValueError(f"unknown slot {args.slot!r}")

    if not jobs:
        print("No matching assets.", file=sys.stderr)
        return 1

    lang, voice, rate = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate

    print(f"{len(jobs)} {args.slot} via Cloud TTS ({voice})")
    token = _adc_access_token()

    for asset_name, num_type, label, text in jobs:
        out = os.path.join(NUM_OUT_ROOT, num_type, asset_name, f"{args.slot}.mp3")
        if args.dry_run:
            print(f"  {num_type}/{asset_name} {label!r} -> {out}")
            continue
        mp3 = synthesize_mp3(
            access_token=token,
            text=text,
            language_code=lang,
            voice_name=voice,
            speaking_rate=rate,
            pitch=args.pitch,
        )
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(mp3)
        print(f"  {num_type}/{asset_name} {label!r} -> {out}")

    if args.sync_sheet and not args.dry_run:
        if args.asset:
            print("Skip --sync-sheet with --asset (use full batch)", file=sys.stderr)
        elif args.slot == "voice1":
            _sync_num_vi_sheet("sync_sound1_paths")
        elif args.slot == "voice2":
            _sync_num_vi_sheet("sync_sound2_paths")

    print("Done.")
    return 0


def cmd_color_vi(args: argparse.Namespace) -> int:
    rows = _fetch_color_vi_voice_rows()
    jobs: list[tuple[str, str, str]] = []
    for asset_name, voice1, voice2 in rows:
        if args.asset and asset_name != args.asset:
            continue
        if args.slot == "voice1":
            jobs.append((asset_name, voice1, voice1))
        elif args.slot == "voice2":
            jobs.append((asset_name, voice2, voice2))
        else:
            raise ValueError(f"unknown slot {args.slot!r}")

    if not jobs:
        print("No matching assets.", file=sys.stderr)
        return 1

    lang, voice, rate = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate

    print(f"{len(jobs)} {args.slot} via Cloud TTS ({voice})")
    token = _adc_access_token()

    for asset_name, label, text in jobs:
        out = os.path.join(COL_OUT_ROOT, asset_name, f"{args.slot}.mp3")
        if args.dry_run:
            print(f"  {asset_name} {label!r} -> {out}")
            continue
        mp3 = synthesize_mp3(
            access_token=token,
            text=text,
            language_code=lang,
            voice_name=voice,
            speaking_rate=rate,
            pitch=args.pitch,
        )
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(mp3)
        print(f"  {asset_name} {label!r} -> {out}")

    if args.sync_sheet and not args.dry_run:
        if args.asset:
            print("Skip --sync-sheet with --asset (use full batch)", file=sys.stderr)
        elif args.slot == "voice1":
            _sync_color_vi_sheet("sync_sound1_paths_to_sheet")
        elif args.slot == "voice2":
            _sync_color_vi_sheet("sync_sound2_paths_to_sheet")

    print("Done.")
    return 0


def _sync_shape_vi_sheet(fn_name: str) -> None:
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from genai_asset import sheet_shape; "
            "getattr(sheet_shape, %r)()"
        ) % (SCRIPT_DIR, fn_name)
        subprocess.run([sheets_py, "-c", code], check=True, env=os.environ)
        return
    from genai_asset import sheet_shape

    getattr(sheet_shape, fn_name)()


def _fetch_shape_vi_voice_rows() -> list[tuple[str, str, str]]:
    try:
        from genai_asset.sheet_shape import fetch_shape_voice_rows

        return fetch_shape_voice_rows()
    except ImportError:
        pass
    return [("shap_001", "hình tròn", "mặt trăng có hình tròn")]


def cmd_shape_vi(args: argparse.Namespace) -> int:
    rows = _fetch_shape_vi_voice_rows()
    jobs: list[tuple[str, str, str]] = []
    for asset_name, voice1, voice2 in rows:
        if args.asset and asset_name != args.asset:
            continue
        if args.slot == "voice1":
            jobs.append((asset_name, voice1, voice1))
        elif args.slot == "voice2":
            jobs.append((asset_name, voice2, voice2))
        else:
            raise ValueError(f"unknown slot {args.slot!r}")

    if not jobs:
        print("No matching assets.", file=sys.stderr)
        return 1

    lang, voice, rate = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate

    print(f"{len(jobs)} {args.slot} via Cloud TTS ({voice})")
    token = _adc_access_token()

    for asset_name, label, text in jobs:
        out = os.path.join(SHAP_OUT_ROOT, asset_name, f"{args.slot}.mp3")
        if args.dry_run:
            print(f"  {asset_name} {label!r} -> {out}")
            continue
        mp3 = synthesize_mp3(
            access_token=token,
            text=text,
            language_code=lang,
            voice_name=voice,
            speaking_rate=rate,
            pitch=args.pitch,
        )
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(mp3)
        print(f"  {asset_name} {label!r} -> {out}")

    if args.sync_sheet and not args.dry_run:
        if args.asset:
            print("Skip --sync-sheet with --asset (use full batch)", file=sys.stderr)
        elif args.slot == "voice1":
            _sync_shape_vi_sheet("sync_sound1_paths_to_sheet")
        elif args.slot == "voice2":
            _sync_shape_vi_sheet("sync_sound2_paths_to_sheet")

    print("Done.")
    return 0


def _sync_tran_vi_sheet(fn_name: str) -> None:
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from genai_asset import sheet_tran; "
            "getattr(sheet_tran, %r)()"
        ) % (SCRIPT_DIR, fn_name)
        subprocess.run([sheets_py, "-c", code], check=True, env=os.environ)
        return
    from genai_asset import sheet_tran

    getattr(sheet_tran, fn_name)()


def _fetch_tran_vi_voice_rows() -> list[tuple[str, str, str]]:
    try:
        from genai_asset.sheet_tran import fetch_tran_voice_rows

        return fetch_tran_voice_rows()
    except ImportError:
        pass
    return [("tran_001", "xe cứu thương", "xe cứu thương")]


def cmd_tran_vi(args: argparse.Namespace) -> int:
    rows = _fetch_tran_vi_voice_rows()
    jobs: list[tuple[str, str, str]] = []
    for asset_name, voice1, voice2 in rows:
        if args.asset and asset_name != args.asset:
            continue
        if args.slot == "voice1":
            jobs.append((asset_name, voice1, voice1))
        elif args.slot == "voice2":
            jobs.append((asset_name, voice2, voice2))
        else:
            raise ValueError(f"unknown slot {args.slot!r}")

    if not jobs:
        print("No matching assets.", file=sys.stderr)
        return 1

    lang, voice, rate = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate

    print(f"{len(jobs)} {args.slot} via Cloud TTS ({voice})")
    token = _adc_access_token()

    for asset_name, label, text in jobs:
        out = os.path.join(TRAN_OUT_ROOT, asset_name, f"{args.slot}.mp3")
        if args.dry_run:
            print(f"  {asset_name} {label!r} -> {out}")
            continue
        mp3 = synthesize_mp3(
            access_token=token,
            text=text,
            language_code=lang,
            voice_name=voice,
            speaking_rate=rate,
            pitch=args.pitch,
        )
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(mp3)
        print(f"  {asset_name} {label!r} -> {out}")

    if args.sync_sheet and not args.dry_run:
        if args.asset:
            print("Skip --sync-sheet with --asset (use full batch)", file=sys.stderr)
        elif args.slot == "voice1":
            _sync_tran_vi_sheet("sync_sound1_paths_to_sheet")
        elif args.slot == "voice2":
            _sync_tran_vi_sheet("sync_sound2_paths_to_sheet")

    print("Done.")
    return 0


def _sync_animal_vi_sheet(fn_name: str) -> None:
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from genai_asset import sheet_animal; "
            "getattr(sheet_animal, %r)()"
        ) % (SCRIPT_DIR, fn_name)
        subprocess.run([sheets_py, "-c", code], check=True, env=os.environ)
        return
    from genai_asset import sheet_animal

    getattr(sheet_animal, fn_name)()


def _fetch_animal_vi_voice_rows() -> list[tuple[str, str, str, str]]:
    import json
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import json, sys; sys.path.insert(0, %r); "
            "from genai_asset.sheet_animal import fetch_animal_voice_rows; "
            "print(json.dumps(fetch_animal_voice_rows()))"
        ) % SCRIPT_DIR
        out = subprocess.check_output([sheets_py, "-c", code], env=os.environ, text=True)
        return [tuple(row) for row in json.loads(out)]

    from genai_asset.sheet_animal import fetch_animal_voice_rows

    return fetch_animal_voice_rows()


def cmd_animal_vi(args: argparse.Namespace) -> int:
    rows = _fetch_animal_vi_voice_rows()
    jobs: list[tuple[str, str, str, str]] = []
    for asset_name, row_type, text1, text2 in rows:
        if args.asset and asset_name != args.asset:
            continue
        if args.slot == "voice1":
            jobs.append((asset_name, row_type, text1, text1))
        elif args.slot == "voice2":
            jobs.append((asset_name, row_type, text2, text2))
        else:
            raise ValueError(f"unknown slot {args.slot!r}")

    if not jobs:
        print("No matching assets.", file=sys.stderr)
        return 1

    lang, voice, rate = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate

    print(f"{len(jobs)} {args.slot} via Cloud TTS ({voice})")
    token = _adc_access_token()

    for asset_name, row_type, label, text in jobs:
        out = os.path.join(ANI_OUT_ROOT, row_type, asset_name, f"{args.slot}.mp3")
        if args.dry_run:
            print(f"  {row_type}/{asset_name} {label!r} -> {out}")
            continue
        mp3 = synthesize_mp3(
            access_token=token,
            text=text,
            language_code=lang,
            voice_name=voice,
            speaking_rate=rate,
            pitch=args.pitch,
        )
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(mp3)
        print(f"  {row_type}/{asset_name} {label!r} -> {out}")

    if args.sync_sheet and not args.dry_run:
        if args.asset:
            print("Skip --sync-sheet with --asset (use full batch)", file=sys.stderr)
        elif args.slot == "voice1":
            _sync_animal_vi_sheet("sync_sound1_paths")
        elif args.slot == "voice2":
            _sync_animal_vi_sheet("sync_sound2_paths")

    print("Done.")
    return 0


def _sync_fruit_vi_sheet(fn_name: str) -> None:
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import sys; sys.path.insert(0, %r); "
            "from genai_asset import sheet_fruit; "
            "getattr(sheet_fruit, %r)()"
        ) % (SCRIPT_DIR, fn_name)
        subprocess.run([sheets_py, "-c", code], check=True, env=os.environ)
        return
    from genai_asset import sheet_fruit

    getattr(sheet_fruit, fn_name)()


def _fetch_fruit_vi_voice_rows() -> list[tuple[str, str, str, str]]:
    import json
    import subprocess

    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    sheets_py = os.path.join(ROOT, ".venv-sheets", "bin", "python")
    if os.path.isfile(sheets_py) and creds and os.path.isfile(creds):
        code = (
            "import json, sys; sys.path.insert(0, %r); "
            "from genai_asset.sheet_fruit import fetch_fruit_voice_rows; "
            "print(json.dumps(fetch_fruit_voice_rows()))"
        ) % SCRIPT_DIR
        out = subprocess.check_output([sheets_py, "-c", code], env=os.environ, text=True)
        return [tuple(row) for row in json.loads(out)]

    from genai_asset.sheet_fruit import fetch_fruit_voice_rows

    return fetch_fruit_voice_rows()


def cmd_fruit_vi(args: argparse.Namespace) -> int:
    rows = _fetch_fruit_vi_voice_rows()
    jobs: list[tuple[str, str, str, str]] = []
    for asset_name, row_type, text1, text2 in rows:
        if args.asset and asset_name != args.asset:
            continue
        if args.slot == "voice1":
            jobs.append((asset_name, row_type, text1, text1))
        elif args.slot == "voice2":
            jobs.append((asset_name, row_type, text2, text2))
        else:
            raise ValueError(f"unknown slot {args.slot!r}")

    if not jobs:
        print("No matching assets.", file=sys.stderr)
        return 1

    lang, voice, rate = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate

    print(f"{len(jobs)} {args.slot} via Cloud TTS ({voice})")
    token = _adc_access_token()

    for asset_name, row_type, label, text in jobs:
        out = os.path.join(FRUI_OUT_ROOT, row_type, asset_name, f"{args.slot}.mp3")
        if args.dry_run:
            print(f"  {row_type}/{asset_name} {label!r} -> {out}")
            continue
        mp3 = synthesize_mp3(
            access_token=token,
            text=text,
            language_code=lang,
            voice_name=voice,
            speaking_rate=rate,
            pitch=args.pitch,
        )
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(mp3)
        print(f"  {row_type}/{asset_name} {label!r} -> {out}")

    if args.sync_sheet and not args.dry_run:
        if args.asset:
            print("Skip --sync-sheet with --asset (use full batch)", file=sys.stderr)
        elif args.slot == "voice1":
            _sync_fruit_vi_sheet("sync_sound1_paths")
        elif args.slot == "voice2":
            _sync_fruit_vi_sheet("sync_sound2_paths")

    print("Done.")
    return 0


def cmd_alphabet_vi(args: argparse.Namespace) -> int:
    rows = _fetch_alphabet_vi_voice_rows()
    jobs: list[tuple[str, str, str]] = []
    for asset_name, letter, phrase in rows:
        if args.asset and asset_name != args.asset:
            continue
        if args.slot == "voice1":
            jobs.append((asset_name, letter, letter))
        elif args.slot == "voice2":
            jobs.append((asset_name, phrase, phrase))
        else:
            raise ValueError(f"unknown slot {args.slot!r}")

    if not jobs:
        print("No matching assets.", file=sys.stderr)
        return 1

    lang, voice, rate = default_voice_config()
    if args.language:
        lang = args.language
    if args.voice:
        voice = args.voice
    if args.speaking_rate is not None:
        rate = args.speaking_rate

    print(f"{len(jobs)} {args.slot} via Cloud TTS ({voice})")
    token = _adc_access_token()

    for asset_name, label, text in jobs:
        out = os.path.join(VI_OUT_ROOT, asset_name, f"{args.slot}.mp3")
        if args.dry_run:
            print(f"  {asset_name} {label!r} -> {out}")
            continue
        mp3 = synthesize_mp3(
            access_token=token,
            text=text,
            language_code=lang,
            voice_name=voice,
            speaking_rate=rate,
            pitch=args.pitch,
        )
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(mp3)
        print(f"  {asset_name} {label!r} -> {out}")

    if args.sync_sheet and not args.dry_run:
        if args.asset:
            print("Skip --sync-sheet with --asset (use full batch)", file=sys.stderr)
        elif args.slot == "voice1":
            from genai_asset.sheet_alphabet_vi import sync_sound1_paths_to_sheet

            sync_sound1_paths_to_sheet(rows)
        elif args.slot == "voice2":
            from genai_asset.sheet_alphabet_vi import sync_sound2_paths_to_sheet

            sync_sound2_paths_to_sheet(rows)

    print("Done.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--language", default=None, help="BCP-47, e.g. vi-VN")
    common.add_argument("--voice", default=None, help="Voice name, e.g. vi-VN-Neural2-A")
    common.add_argument("--speaking-rate", type=float, default=None)
    common.add_argument("--pitch", type=float, default=0.0)

    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("synthesize", parents=[common], help="Text to MP3")
    s.add_argument("--text", required=True)
    s.add_argument("--output", required=True)
    s.set_defaults(func=cmd_synthesize)

    lv = sub.add_parser("list-voices", help="List available voices")
    lv.add_argument("--language", default="vi-VN")
    lv.set_defaults(func=cmd_list_voices)

    a = sub.add_parser("alphabet-vi", parents=[common], help="Batch alphabet VI voice files")
    a.add_argument("--slot", choices=["voice1", "voice2"], required=True)
    a.add_argument("--asset", default=None)
    a.add_argument("--dry-run", action="store_true")
    a.add_argument(
        "--sync-sheet",
        action="store_true",
        help="After generation, write sound1_path (H) or sound2_path (J) on asset_aphabet_vi",
    )
    a.set_defaults(func=cmd_alphabet_vi)

    c = sub.add_parser("color-vi", parents=[common], help="Batch color VI voice files")
    c.add_argument("--slot", choices=["voice1", "voice2"], required=True)
    c.add_argument("--asset", default=None)
    c.add_argument("--dry-run", action="store_true")
    c.add_argument(
        "--sync-sheet",
        action="store_true",
        help="After generation, write sound1_path (J) or sound2_path (L) on asset_color",
    )
    c.set_defaults(func=cmd_color_vi)

    n = sub.add_parser("num-vi", parents=[common], help="Batch number VI voice files")
    n.add_argument("--slot", choices=["voice1", "voice2"], required=True)
    n.add_argument("--asset", default=None)
    n.add_argument("--dry-run", action="store_true")
    n.add_argument(
        "--sync-sheet",
        action="store_true",
        help="After generation, write sound1_path or sound2_path on asset_num",
    )
    n.set_defaults(func=cmd_num_vi)

    sh = sub.add_parser("shape-vi", parents=[common], help="Batch shape VI voice files")
    sh.add_argument("--slot", choices=["voice1", "voice2"], required=True)
    sh.add_argument("--asset", default=None)
    sh.add_argument("--dry-run", action="store_true")
    sh.add_argument(
        "--sync-sheet",
        action="store_true",
        help="After generation, write sound1_path or sound2_path on asset_shape",
    )
    sh.set_defaults(func=cmd_shape_vi)

    tr = sub.add_parser("tran-vi", parents=[common], help="Batch transport VI voice files")
    tr.add_argument("--slot", choices=["voice1", "voice2"], required=True)
    tr.add_argument("--asset", default=None)
    tr.add_argument("--dry-run", action="store_true")
    tr.add_argument(
        "--sync-sheet",
        action="store_true",
        help="After generation, write sound1_path or sound2_path on asset_tran",
    )
    tr.set_defaults(func=cmd_tran_vi)

    an = sub.add_parser("animal-vi", parents=[common], help="Batch animal VI voice files")
    an.add_argument("--slot", choices=["voice1", "voice2"], required=True)
    an.add_argument("--asset", default=None)
    an.add_argument("--dry-run", action="store_true")
    an.add_argument(
        "--sync-sheet",
        action="store_true",
        help="After generation, write sound1_path or sound2_path on asset_animal",
    )
    an.set_defaults(func=cmd_animal_vi)

    fr = sub.add_parser("fruit-vi", parents=[common], help="Batch fruit VI voice files")
    fr.add_argument("--slot", choices=["voice1", "voice2"], required=True)
    fr.add_argument("--asset", default=None)
    fr.add_argument("--dry-run", action="store_true")
    fr.add_argument(
        "--sync-sheet",
        action="store_true",
        help="After generation, write sound1_path or sound2_path on asset_fruit",
    )
    fr.set_defaults(func=cmd_fruit_vi)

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
