"""Load and rotate ElevenLabs API keys from keys.txt / old-keys.txt."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_KEYS_DIR = ROOT / "keys" / "elevenlabs"
KEYS_FILENAME = "keys.txt"
OLD_KEYS_FILENAME = "old-keys.txt"
PLACEHOLDER = "YOUR_ELEVENLABS_API_KEY_HERE"


class ElevenLabsKeyError(RuntimeError):
    pass


def keys_dir() -> Path:
    raw = os.environ.get("ELEVENLABS_KEYS_DIR", "").strip()
    return Path(raw).expanduser().resolve() if raw else DEFAULT_KEYS_DIR


def keys_file() -> Path:
    raw = os.environ.get("ELEVENLABS_KEYS_FILE", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return keys_dir() / KEYS_FILENAME


def old_keys_file() -> Path:
    return keys_file().with_name(OLD_KEYS_FILENAME)


def _is_key_line(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith("#") and stripped != PLACEHOLDER


def parse_keys(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if _is_key_line(line)]


def load_active_keys() -> list[str]:
    path = keys_file()
    if not path.is_file():
        return []
    return parse_keys(path.read_text(encoding="utf-8"))


def load_retired_keys() -> list[str]:
    path = old_keys_file()
    if not path.is_file():
        return []
    return parse_keys(path.read_text(encoding="utf-8"))


def retire_key(key: str) -> None:
    path = keys_file()
    if not path.is_file():
        raise ElevenLabsKeyError(f"Missing {path}")

    lines = path.read_text(encoding="utf-8").splitlines()
    new_lines: list[str] = []
    removed = False
    for line in lines:
        if not removed and line.strip() == key:
            removed = True
            continue
        new_lines.append(line)

    if not removed:
        raise ElevenLabsKeyError(f"Key not found in {path}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(new_lines) + ("\n" if new_lines else ""), encoding="utf-8")

    old_path = old_keys_file()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with old_path.open("a", encoding="utf-8") as fh:
        fh.write(f"# retired {stamp}\n{key}\n")


def mask_key(key: str) -> str:
    if len(key) <= 8:
        return "***"
    return f"{key[:4]}…{key[-4:]}"


def is_abuse_block_error(_status_code: int, body: str) -> bool:
    lower = body.lower()
    return "unusual_activity" in lower or "detected_unusual" in lower


def is_retirable_key_error(status_code: int, body: str) -> bool:
    """Quota/auth errors where trying the next key in keys.txt may help."""
    if is_abuse_block_error(status_code, body):
        return False
    lower = body.lower()
    if "paid_plan_required" in lower:
        return False
    if status_code in (401, 403, 429):
        return True
    if status_code == 402:
        return any(
            m in lower
            for m in ("quota", "credit", "character", "exceeded", "insufficient")
        )
    markers = (
        "quota",
        "credit",
        "character limit",
        "characters limit",
        "exceeded",
        "insufficient",
        "rate limit",
        "too many requests",
        "invalid api key",
    )
    return any(m in lower for m in markers)
