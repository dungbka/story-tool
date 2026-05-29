#!/usr/bin/env python3
"""
Build timeline.json from script.json + generated audio/image files.

script.json must list scenes with image path and ordered dialogue lines
(each line: character_id, audio path relative to project root).

Usage:
  .venv/bin/python scripts/story_timeline_build.py projects/my_story/script.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
ROOT = SCRIPT_DIR.parent

from story_format import resolve_aspect_ratio, resolve_dimensions  # noqa: E402
from story_motion import normalize_motion  # noqa: E402


def ffprobe_duration_ms(path: Path) -> int:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return int(float(out) * 1000)


def resolve_path(project_dir: Path, rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute():
        return p
    return (project_dir / p).resolve()


def build_timeline(script_path: Path) -> dict:
    project_dir = script_path.resolve().parent
    data = json.loads(script_path.read_text(encoding="utf-8"))

    aspect_ratio = resolve_aspect_ratio(data)
    width, height = resolve_dimensions(data, aspect_ratio)
    fps = int(data.get("fps", 30))
    gap_ms = int(data.get("line_gap_ms", 300))
    tail_ms = int(data.get("scene_tail_ms", 500))
    motion_default = normalize_motion(data.get("motion_default"))

    def build_shot_entry(
        shot_id: str,
        shot: dict,
        *,
        scene_tail_ms: int,
        scene_gap_ms: int,
        motion_fallback: dict,
    ) -> dict:
        image_rel = shot["image"]
        image_path = resolve_path(project_dir, image_rel)
        if not image_path.is_file():
            raise FileNotFoundError(f"Shot image missing: {image_path}")

        audio_tracks = []
        cursor_ms = 0
        for line in shot.get("lines", []):
            audio_rel = line.get("audio")
            if not audio_rel:
                raise ValueError(f"Shot {shot_id}: line missing 'audio' path")
            audio_path = resolve_path(project_dir, audio_rel)
            if not audio_path.is_file():
                raise FileNotFoundError(f"Audio missing: {audio_path}")
            dur = ffprobe_duration_ms(audio_path)
            audio_tracks.append(
                {
                    "path": str(audio_path.relative_to(project_dir)),
                    "character_id": line.get("character_id"),
                    "start_ms": cursor_ms,
                    "duration_ms": dur,
                    "volume": float(line.get("volume", 1.0)),
                }
            )
            cursor_ms += dur + scene_gap_ms

        hold_ms = int(shot.get("hold_ms", 0))
        tail = int(shot.get("tail_ms", scene_tail_ms))
        duration_ms = max(cursor_ms - scene_gap_ms, 0) + hold_ms + tail

        ambient = None
        if shot.get("ambient"):
            amb = shot["ambient"]
            amb_path = resolve_path(project_dir, amb["path"])
            if not amb_path.is_file():
                raise FileNotFoundError(f"Ambient missing: {amb_path}")
            ambient = {
                "path": str(amb_path.relative_to(project_dir)),
                "volume": float(amb.get("volume", 0.25)),
                "loop": bool(amb.get("loop", True)),
            }

        entry = {
            "id": shot_id,
            "image": str(image_path.relative_to(project_dir)),
            "duration_ms": duration_ms,
            "motion": normalize_motion(shot.get("motion"), fallback=motion_fallback),
            "audio": audio_tracks,
            "ambient": ambient,
        }
        return entry

    scenes_out = []
    for scene in data.get("scenes", []):
        scene_id = scene["id"]
        shots = scene.get("shots")
        if shots:
            for idx, shot in enumerate(shots):
                shot_id = shot.get("id") or f"{scene_id}_{idx + 1:02d}"
                scenes_out.append(
                    build_shot_entry(
                        shot_id,
                        shot,
                        scene_tail_ms=tail_ms,
                        scene_gap_ms=gap_ms,
                        motion_fallback=motion_default,
                    )
                )
            continue

        # Legacy: single image + lines on scene
        scenes_out.append(
            build_shot_entry(
                scene_id,
                {
                    "image": scene["image"],
                    "lines": scene.get("lines", []),
                    "ambient": scene.get("ambient"),
                    "hold_ms": scene.get("hold_ms", 0),
                    "tail_ms": scene.get("tail_ms"),
                    "motion": scene.get("motion"),
                },
                scene_tail_ms=tail_ms,
                scene_gap_ms=gap_ms,
                motion_fallback=motion_default,
            )
        )

    return {
        "project": data.get("title", project_dir.name),
        "aspect_ratio": aspect_ratio,
        "width": width,
        "height": height,
        "fps": fps,
        "motion_default": motion_default,
        "output": data.get("output", "output/final.mp4"),
        "scenes": scenes_out,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", help="Path to script.json")
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="timeline.json path (default: beside script.json)",
    )
    args = parser.parse_args()

    script_path = Path(args.script).resolve()
    timeline = build_timeline(script_path)
    out_path = Path(args.output) if args.output else script_path.parent / "timeline.json"
    out_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({len(timeline['scenes'])} scenes)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
