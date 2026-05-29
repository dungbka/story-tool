#!/usr/bin/env python3
"""Light Ken Burns motion presets for story/podcast slideshow renders."""

from __future__ import annotations

from typing import Any

MOTION_TYPES = (
    "none",
    "zoom_in",
    "zoom_slow",
    "zoom_out",
    "drift",
    "pan_left",
    "pan_right",
    "pan_up",
    "pan_down",
)

DEFAULT_MOTION: dict[str, Any] = {
    "type": "zoom_slow",
    "amount": 0.045,
}


def _scale_pad(width: int, height: int) -> str:
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p"
    )


def normalize_motion(raw: Any, *, fallback: dict[str, Any] | None = None) -> dict[str, Any]:
    base = dict(DEFAULT_MOTION)
    if fallback:
        base.update({k: v for k, v in fallback.items() if v is not None})
    if raw is None:
        return base
    if isinstance(raw, str):
        base["type"] = raw.strip() or base["type"]
        return base
    if isinstance(raw, dict):
        base.update(raw)
        return base
    return base


def resolve_scene_motion(
    scene: dict[str, Any],
    *,
    timeline_default: dict[str, Any] | None = None,
    project_default: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Merge motion: scene > timeline.motion_default > project motion_default."""
    fallback = normalize_motion(project_default, fallback=None)
    fallback = normalize_motion(timeline_default, fallback=fallback)
    return normalize_motion(scene.get("motion"), fallback=fallback)


def build_motion_filter(
    *,
    width: int,
    height: int,
    fps: int,
    duration_s: float,
    motion: dict[str, Any],
) -> str:
    """Return ffmpeg -vf chain for static or subtle Ken Burns motion."""
    mtype = (motion.get("type") or "zoom_in").strip()
    amount = max(0.0, min(float(motion.get("amount", 0.06)), 0.2))

    if mtype == "none" or amount == 0.0:
        return _scale_pad(width, height)

    if mtype not in MOTION_TYPES:
        raise ValueError(f"Unknown motion.type {mtype!r}; choose: {', '.join(MOTION_TYPES)}")

    frames = max(int(duration_s * fps), 1)
    # Upscale headroom so zoom/pan does not expose black borders.
    big_w = width * 2
    big_h = height * 2
    pre = (
        f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase,"
        f"crop={big_w}:{big_h}"
    )

    z_end = 1.0 + amount
    if mtype == "zoom_in":
        z = f"1+{amount}*on/{frames}"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif mtype == "zoom_slow":
        slow = amount * 0.55
        z = f"1+{slow}*on/{frames}"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif mtype == "zoom_out":
        z = f"{z_end}-{amount}*on/{frames}"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif mtype == "drift":
        z = f"1+{amount * 0.75}*on/{frames}"
        drift = amount * 0.85
        x = f"(iw-iw/zoom)*({drift}*on/{frames})"
        y = f"(ih-ih/zoom)*({drift * 0.65}*on/{frames})"
    elif mtype == "pan_right":
        z = f"{z_end}"
        x = f"(iw-iw/zoom)*on/{frames}"
        y = "ih/2-ih/zoom/2"
    elif mtype == "pan_left":
        z = f"{z_end}"
        x = f"(iw-iw/zoom)*(1-on/{frames})"
        y = "ih/2-ih/zoom/2"
    elif mtype == "pan_down":
        z = f"{z_end}"
        x = "iw/2-iw/zoom/2"
        y = f"(ih-ih/zoom)*on/{frames}"
    else:  # pan_up
        z = f"{z_end}"
        x = "iw/2-iw/zoom/2"
        y = f"(ih-ih/zoom)*(1-on/{frames})"

    zoompan = (
        f"zoompan=z='{z}':x='{x}':y='{y}':"
        f"d={frames}:s={width}x{height}:fps={fps}"
    )
    return f"{pre},{zoompan},format=yuv420p"
