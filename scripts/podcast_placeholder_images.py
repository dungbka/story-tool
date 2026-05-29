#!/usr/bin/env python3
"""Generate mood gradient placeholder PNGs (1080x1920) when Vertex image is unavailable."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from story_format import resolve_dimensions, resolve_aspect_ratio  # noqa: E402

# Shinkai-inspired gradient pairs (top, bottom) per mood key
MOOD_GRADIENTS: dict[str, tuple[str, str]] = {
    "cover": ("#FFB347", "#6B5B95"),
    "classroom": ("#FFF8E7", "#FFDAB9"),
    "bicycle": ("#FF6B6B", "#4ECDC4"),
    "youth_hope": ("#87CEEB", "#FFE066"),
    "distance": ("#708090", "#2F4F4F"),
    "calm_truth": ("#B0C4DE", "#778899"),
    "wedding_news": ("#1a1a2e", "#16213e"),
    "not_me": ("#2c3e50", "#4a6741"),
    "bittersweet": ("#667eea", "#764ba2"),
    "closure": ("#f7971e", "#ffd200"),
    "cozy_night": ("#232526", "#414345"),
    "reflective": ("#536976", "#292E49"),
    "hopeful": ("#56CCF2", "#F2C94C"),
    "default": ("#667db6", "#0082c8"),
}


def gradient_png(out: Path, *, w: int, h: int, top: str, bottom: str) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"scale={w}:{h},"
        f"geq=r='r(X,Y)+((255-r(X,Y))*Y/{h})':"
        f"g='g(X,Y)+((255-g(X,Y))*Y/{h})':"
        f"b='b(X,Y)+((255-b(X,Y))*Y/{h})'"
    )
    # Simpler: use lavfi color + vignette via geq is complex; use dual color source
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={top}:s={w}x{h}:d=1",
        "-vf",
        f"fade=t=in:st=0:d=1:alpha=1,format=rgba,"
        f"geq=r='r(X,Y)*(1-Y/{h})+255*(Y/{h})':g='g(X,Y)*(1-Y/{h})':b='b(X,Y)*(1-Y/{h})'",
        "-frames:v",
        "1",
        str(out),
    ]
    # Fallback simpler approach with geq linear blend between two solid colors
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"gradients=s={w}x{h}:c0={top}:c1={bottom}:nb_colors=256:seed=42",
        "-frames:v",
        "1",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        # Ultimate fallback: solid color
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={top}:s={w}x{h}",
                "-frames:v",
                "1",
                str(out),
            ],
            check=True,
        )


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("podcast", type=Path)
    args = p.parse_args()

    data = json.loads(args.podcast.read_text(encoding="utf-8"))
    project_dir = args.podcast.resolve().parent
    ar = resolve_aspect_ratio(data)
    w, h = resolve_dimensions(data, ar)

    count = 0
    for scene in data.get("scenes", []):
        out_rel = scene.get("image")
        if not out_rel:
            continue
        mood = (scene.get("mood") or "default").strip()
        top, bottom = MOOD_GRADIENTS.get(mood, MOOD_GRADIENTS["default"])
        out = project_dir / out_rel
        if out.is_file():
            print(f"  skip {scene['id']}: exists")
            continue
        gradient_png(out, w=w, h=h, top=top, bottom=bottom)
        print(f"  placeholder {scene['id']} → {out_rel} ({mood})")
        count += 1

    print(f"Done. {count} placeholder(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
