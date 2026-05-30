#!/usr/bin/env python3
"""
Synthesize speech via ElevenLabs REST API.

Keys: one key per line in keys/elevenlabs/keys.txt (see keys.txt.example).
On quota errors the key moves to old-keys.txt and the next line is tried.
Other errors: try remaining keys; if all keys fail → rotate Enode proxy IP and retry all keys.

Usage:
  .venv/bin/python scripts/elevenlabs_tts_synthesize.py synthesize \\
    --text "Xin chào." --output /tmp/test.mp3

  .venv/bin/python scripts/elevenlabs_tts_synthesize.py list-keys
  .venv/bin/python scripts/elevenlabs_tts_synthesize.py rotate-proxy
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import requests
from requests.exceptions import ProxyError, SSLError

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from elevenlabs_keys import (  # noqa: E402
    ElevenLabsKeyError,
    is_retirable_key_error,
    keys_file,
    load_active_keys,
    load_retired_keys,
    mask_key,
    retire_key,
)
from enode_proxy import (  # noqa: E402
    load_proxy_config,
    max_proxy_rotations,
    proxy_enabled,
    rotate_proxy_ip,
)
from gcp_adc import load_dotenv  # noqa: E402

TTS_BASE = "https://api.elevenlabs.io/v1"
DEFAULT_MODEL = "eleven_v3"
DEFAULT_OUTPUT_FORMAT = "mp3_44100_128"
DEFAULT_TIMEOUT = 300


def env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return float(raw)


def default_config() -> dict:
    return {
        "voice_id": os.environ.get("ELEVENLABS_VOICE_ID", "").strip(),
        "model_id": os.environ.get("ELEVENLABS_MODEL_ID", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        "output_format": os.environ.get("ELEVENLABS_OUTPUT_FORMAT", DEFAULT_OUTPUT_FORMAT).strip()
        or DEFAULT_OUTPUT_FORMAT,
        "stability": env_float("ELEVENLABS_STABILITY", 0.5),
        "similarity_boost": env_float("ELEVENLABS_SIMILARITY_BOOST", 0.75),
        "style": env_float("ELEVENLABS_STYLE", 0.0),
        "use_speaker_boost": os.environ.get("ELEVENLABS_SPEAKER_BOOST", "true").strip().lower()
        not in ("0", "false", "no"),
    }


def _parse_tts_error(status_code: int, body: str) -> RuntimeError:
    return RuntimeError(f"ElevenLabs TTS {status_code}: {body[:2000]}")


def _parse_error_status(msg: str) -> tuple[int, str]:
    status = 0
    body = msg
    if "ElevenLabs TTS " in msg:
        try:
            status = int(msg.split("ElevenLabs TTS ", 1)[1].split(":", 1)[0])
            body = msg.split(":", 1)[1].strip() if ":" in msg else msg
        except ValueError:
            pass
    return status, body


def _curl_proxy_args(cfg) -> list[str]:
    return [
        "-x",
        f"http://{cfg.host}:{cfg.port}",
        "-U",
        f"{cfg.user}:{cfg.password}",
    ]


def synthesize_mp3_curl(
    *,
    api_key: str,
    text: str,
    voice_id: str,
    model_id: str,
    output_format: str,
    stability: float,
    similarity_boost: float,
    style: float,
    use_speaker_boost: bool,
    timeout: int = DEFAULT_TIMEOUT,
    use_proxy: bool = True,
) -> bytes:
    url = f"{TTS_BASE}/text-to-speech/{voice_id}?output_format={output_format}"
    payload = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {
            "stability": stability,
            "similarity_boost": similarity_boost,
            "style": style,
            "use_speaker_boost": use_speaker_boost,
        },
    }
    cmd = [
        "curl",
        "-sS",
        "-X",
        "POST",
        url,
        "-H",
        f"xi-api-key: {api_key}",
        "-H",
        "Content-Type: application/json",
        "-H",
        "Accept: audio/mpeg",
        "-d",
        json.dumps(payload, ensure_ascii=False),
        "-w",
        "\n%{http_code}",
        "--max-time",
        str(timeout),
    ]
    if use_proxy and proxy_enabled():
        cmd = ["curl", *_curl_proxy_args(load_proxy_config()), *cmd[1:]]

    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"curl failed ({proc.returncode}): {err}")

    raw = proc.stdout
    if raw.rfind(b"\n") == -1:
        raise RuntimeError("curl returned unexpected output")
    body, status_raw = raw.rsplit(b"\n", 1)
    status_code = int(status_raw.decode("ascii", errors="replace") or "0")
    if status_code != 200:
        err = body.decode("utf-8", errors="replace")
        raise _parse_tts_error(status_code, err)
    if not body:
        raise RuntimeError("ElevenLabs TTS returned empty audio")
    return body


def synthesize_mp3(
    *,
    api_key: str,
    text: str,
    voice_id: str,
    model_id: str,
    output_format: str,
    stability: float,
    similarity_boost: float,
    style: float,
    use_speaker_boost: bool,
    timeout: int = DEFAULT_TIMEOUT,
    use_proxy: bool = True,
) -> bytes:
    url = f"{TTS_BASE}/text-to-speech/{voice_id}"
    payload = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {
            "stability": stability,
            "similarity_boost": similarity_boost,
            "style": style,
            "use_speaker_boost": use_speaker_boost,
        },
    }
    proxies = None
    if use_proxy and proxy_enabled():
        proxies = load_proxy_config().requests_proxies()

    try:
        resp = requests.post(
            url,
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            params={"output_format": output_format},
            json=payload,
            timeout=timeout,
            proxies=proxies,
        )
    except (SSLError, ProxyError) as err:
        print(f"requests failed ({type(err).__name__}) — retry via curl", file=sys.stderr, flush=True)
        return synthesize_mp3_curl(
            api_key=api_key,
            text=text,
            voice_id=voice_id,
            model_id=model_id,
            output_format=output_format,
            stability=stability,
            similarity_boost=similarity_boost,
            style=style,
            use_speaker_boost=use_speaker_boost,
            timeout=timeout,
            use_proxy=use_proxy,
        )
    if resp.status_code != 200:
        raise _parse_tts_error(resp.status_code, resp.text)
    if not resp.content:
        raise RuntimeError("ElevenLabs TTS returned empty audio")
    return resp.content


def synthesize_mp3_with_key_rotation(
    *,
    text: str,
    voice_id: str,
    model_id: str,
    output_format: str,
    stability: float,
    similarity_boost: float,
    style: float,
    use_speaker_boost: bool,
) -> tuple[bytes, str]:
    if not load_active_keys():
        path = keys_file()
        raise ElevenLabsKeyError(
            f"No keys in {path}. Copy keys.txt.example → keys.txt and paste API keys (one per line)."
        )

    use_proxy = proxy_enabled()
    max_rounds = (max_proxy_rotations() + 1) if use_proxy else 1
    if use_proxy:
        cfg = load_proxy_config()
        print(
            f"Proxy: {cfg.host}:{cfg.port} "
            f"(thử hết key → đổi IP, tối đa {max_rounds} vòng)",
            flush=True,
        )

    last_err: Exception | None = None
    for proxy_round in range(max_rounds):
        active = load_active_keys()
        if not active:
            break

        if proxy_round > 0:
            print(
                f"\n--- Proxy vòng {proxy_round + 1}/{max_rounds}: thử lại {len(active)} key ---",
                flush=True,
            )

        for api_key in active:
            print(
                f"ElevenLabs TTS using {mask_key(api_key)} voice={voice_id!r} model={model_id!r}",
                flush=True,
            )
            try:
                audio = synthesize_mp3(
                    api_key=api_key,
                    text=text,
                    voice_id=voice_id,
                    model_id=model_id,
                    output_format=output_format,
                    stability=stability,
                    similarity_boost=similarity_boost,
                    style=style,
                    use_speaker_boost=use_speaker_boost,
                )
                return audio, api_key
            except RuntimeError as err:
                last_err = err
                status, body = _parse_error_status(str(err))
                if is_retirable_key_error(status, body):
                    retire_key(api_key)
                    print(
                        f"Key quota exhausted — moved {mask_key(api_key)} → old-keys.txt",
                        file=sys.stderr,
                        flush=True,
                    )
                else:
                    short = str(err).replace("\n", " ")[:120]
                    print(f"  skip {mask_key(api_key)}: {short}", file=sys.stderr, flush=True)

        if not load_active_keys():
            break

        if use_proxy and proxy_round < max_rounds - 1 and load_active_keys():
            rotate_proxy_ip(reason="all keys failed this round")
            continue
        break

    raise ElevenLabsKeyError(
        f"All keys failed after {max_rounds} proxy round(s). "
        f"Last error: {last_err}"
    )


def cmd_list_keys(_: argparse.Namespace) -> int:
    load_dotenv()
    path = keys_file()
    old_path = path.with_name("old-keys.txt")
    active = load_active_keys()
    retired = load_retired_keys()
    print(f"Active keys ({path}):")
    for i, key in enumerate(active, 1):
        print(f"  {i}. {mask_key(key)}")
    if not active:
        print("  (none — copy keys.txt.example → keys.txt)")
    print(f"Retired keys ({old_path}): {len(retired)}")
    for key in retired[-5:]:
        print(f"  {mask_key(key)}")
    if len(retired) > 5:
        print(f"  … and {len(retired) - 5} more")
    if not retired:
        print("  (none)")
    if proxy_enabled():
        cfg = load_proxy_config()
        print(f"Proxy: {cfg.host}:{cfg.port} enabled")
    else:
        print("Proxy: disabled (set ELEVENLABS_USE_PROXY=1 in .env)")
    return 0


def cmd_rotate_proxy(_: argparse.Namespace) -> int:
    load_dotenv()
    if not load_proxy_config().change_ip_url:
        raise SystemExit("Set ENODE_PROXY_CHANGE_IP_URL in .env")
    rotate_proxy_ip(reason="manual")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd")

    synth = sub.add_parser("synthesize", help="Text to MP3")
    synth.add_argument("--text", required=True)
    synth.add_argument("--output", type=Path, required=True)
    synth.add_argument("--voice-id", default=None, help="Override ELEVENLABS_VOICE_ID")
    synth.add_argument("--model-id", default=None)
    synth.set_defaults(func=_cmd_synthesize)

    sub.add_parser("list-keys", help="Show active/retired key files").set_defaults(func=cmd_list_keys)
    sub.add_parser("rotate-proxy", help="Call Enode change-IP URL").set_defaults(func=cmd_rotate_proxy)

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        return 1
    return args.func(args)


def _cmd_synthesize(args: argparse.Namespace) -> int:
    load_dotenv()
    cfg = default_config()
    voice_id = (args.voice_id or cfg["voice_id"]).strip()
    if not voice_id:
        raise SystemExit("Set ELEVENLABS_VOICE_ID in .env or pass --voice-id")

    audio, key_used = synthesize_mp3_with_key_rotation(
        text=args.text,
        voice_id=voice_id,
        model_id=args.model_id or cfg["model_id"],
        output_format=cfg["output_format"],
        stability=cfg["stability"],
        similarity_boost=cfg["similarity_boost"],
        style=cfg["style"],
        use_speaker_boost=cfg["use_speaker_boost"],
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(audio)
    print(f"Wrote {args.output} ({len(audio)} bytes) via {mask_key(key_used)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
