#!/usr/bin/env python3
"""Resolve video aspect ratio and export dimensions from script.json."""

from __future__ import annotations

import os
from typing import Any

from gcp_adc import load_dotenv

ASPECT_RATIOS = ("16:9", "9:16")

# width x height for 1080p-class export (video render target)
DIMENSIONS: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
}

COMPOSITION_SUFFIX: dict[str, str] = {
    "16:9": "Wide 16:9 landscape cinematic composition, no text, no watermark.",
    "9:16": "Vertical 9:16 portrait cinematic composition, mobile full-screen framing, no text, no watermark.",
}

CHARACTER_SHEET_ASPECT_HINT: dict[str, str] = {
    "16:9": "wide 16:9 character sheet framing",
    "9:16": "tall 9:16 vertical character sheet framing, full body centered",
}


def _infer_from_dimensions(width: int, height: int) -> str | None:
    if width <= 0 or height <= 0:
        return None
    if width > height:
        return "16:9"
    if height > width:
        return "9:16"
    return "1:1"  # square — not supported for pipeline


def resolve_aspect_ratio(script: dict[str, Any], *, explicit: str | None = None) -> str:
    """Return '16:9' or '9:16'. explicit / script.aspect_ratio / width×height / env."""
    if explicit and explicit.strip() in ASPECT_RATIOS:
        return explicit.strip()

    raw = (script.get("aspect_ratio") or "").strip()
    if raw in ASPECT_RATIOS:
        return raw

    load_dotenv()
    env = os.environ.get("STORY_ASPECT_RATIO", "").strip()
    if env in ASPECT_RATIOS:
        return env

    w = int(script.get("width") or 0)
    h = int(script.get("height") or 0)
    inferred = _infer_from_dimensions(w, h)
    if inferred in ASPECT_RATIOS:
        return inferred

    return "16:9"  # default landscape YouTube


def resolve_dimensions(script: dict[str, Any], aspect_ratio: str | None = None) -> tuple[int, int]:
    """Export width and height; align with aspect_ratio preset when needed."""
    ar = aspect_ratio or resolve_aspect_ratio(script)
    preset_w, preset_h = DIMENSIONS[ar]

    w = int(script.get("width") or 0)
    h = int(script.get("height") or 0)
    if w > 0 and h > 0:
        inferred = _infer_from_dimensions(w, h)
        if inferred == ar or inferred is None:
            return w, h
    return preset_w, preset_h


def composition_suffix(aspect_ratio: str) -> str:
    return COMPOSITION_SUFFIX.get(aspect_ratio, COMPOSITION_SUFFIX["16:9"])
