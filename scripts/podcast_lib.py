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


def rule_polish_text_for_tts(text: str, *, max_line_chars: int = 38) -> str:
    """
    Heuristic pause/rhythm for Gemini TTS without an LLM call.
    Keeps meaning; adds … and line breaks for breath.
    """
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return ""

    def polish_line(line: str) -> list[str]:
        line = re.sub(r"\s*[–—]\s*", ", ", line)
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            return []

        # Light hesitation before questions
        if "?" in line and "…" not in line and "..." not in line:
            line = re.sub(r"(\S)\s*(\?)", r"\1…\2", line, count=1)

        # Common podcast openers
        line = re.sub(r"^(Đôi khi),", r"\1…", line)
        line = re.sub(r"^(Mỗi sáng),", r"\1…", line)
        line = re.sub(r"^(Có thể)", r"\1…", line)
        line = re.sub(r"^(Hay)\s", r"\1… ", line)
        line = re.sub(r"^(Và)\s", r"\1… ", line)

        if len(line) <= max_line_chars:
            return [line]

        out: list[str] = []
        if ", " in line:
            parts = [p.strip() for p in line.split(", ") if p.strip()]
            cur = parts[0]
            for part in parts[1:]:
                joiner = ", "
                if len(cur) + len(joiner) + len(part) > max_line_chars and cur:
                    if not cur.endswith("…"):
                        cur = cur.rstrip(".") + "…"
                    out.append(cur)
                    cur = part
                else:
                    cur = cur + joiner + part if cur else part
            if cur:
                out.append(cur)
            return out

        # Hard wrap very long lines without commas
        if len(line) > max_line_chars * 2:
            words = line.split()
            cur_words: list[str] = []
            cur_len = 0
            for w in words:
                add = len(w) + (1 if cur_words else 0)
                if cur_len + add > max_line_chars and cur_words:
                    chunk = " ".join(cur_words)
                    if not chunk.endswith("…"):
                        chunk += "…"
                    out.append(chunk)
                    cur_words = [w]
                    cur_len = len(w)
                else:
                    cur_words.append(w)
                    cur_len += add
            if cur_words:
                out.append(" ".join(cur_words))
            return out

        return [line]

    result_lines: list[str] = []
    for block in text.split("\n"):
        block = block.strip()
        if not block:
            continue
        result_lines.extend(polish_line(block))
    return "\n".join(result_lines)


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
