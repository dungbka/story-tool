#!/usr/bin/env python3
"""Podcast helpers: narration text, paths, and scene text joining."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_SCENE_JOIN = "\n\n"


def load_podcast(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def scene_join(data: dict[str, Any]) -> str:
    return data.get("scene_join") if data.get("scene_join") is not None else DEFAULT_SCENE_JOIN


def scene_texts(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Return (scene_id, text) in order."""
    out: list[tuple[str, str]] = []
    for scene in data.get("scenes", []):
        sid = scene["id"]
        text = (scene.get("text") or "").strip()
        if not text:
            raise ValueError(f"Scene {sid!r} has empty text")
        out.append((sid, text))
    if not out:
        raise ValueError("podcast.json has no scenes")
    return out


def build_narration(data: dict[str, Any]) -> str:
    explicit = (data.get("narration") or "").strip()
    if explicit:
        return explicit
    joiner = scene_join(data)
    parts = [text for _, text in scene_texts(data)]
    return joiner.join(parts)


def rule_polish_text_for_tts(text: str, *, max_line_chars: int = 52) -> str:
    """
    Light cleanup for Gemini TTS: flat rhythm, few pauses (no heavy …).
    """
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return ""

    text = re.sub(r"\s*[–—]\s*", ", ", text)
    text = re.sub(r"\.{3,}", ".", text)
    text = text.replace("…", "")
    text = re.sub(r"\s+", " ", text).strip()

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not sentences:
        return text

    lines: list[str] = []
    buf = ""
    for sent in sentences:
        candidate = f"{buf} {sent}".strip() if buf else sent
        if len(candidate) <= max_line_chars:
            buf = candidate
            continue
        if buf:
            lines.append(buf)
        buf = sent
    if buf:
        lines.append(buf)

    if len(lines) > 2:
        mid = (len(lines) + 1) // 2
        lines = [" ".join(lines[:mid]), " ".join(lines[mid:])]

    return "\n".join(lines)


def normalize_text(text: str) -> str:
    """Collapse whitespace for fuzzy matching; keep sentence punctuation."""
    return re.sub(r"\s+", " ", text.strip())


def normalize_words(text: str) -> list[str]:
    """Split normalized text into tokens (Vietnamese-friendly rough split)."""
    norm = normalize_text(text)
    if not norm:
        return []
    return norm.split(" ")


def project_dir_from_script(script_path: Path) -> Path:
    return script_path.resolve().parent


def resolve_path(project_dir: Path, rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute():
        return p
    return (project_dir / p).resolve()
