#!/usr/bin/env python3
"""
Build timeline.json for podcast from podcast.json + alignment.json.

Slices narration audio per scene (ffmpeg) for story_render_mp4.py compatibility.

Usage:
  .venv/bin/python scripts/podcast_timeline_build.py projects/foo/podcast.json
  .venv/bin/python scripts/podcast_timeline_build.py projects/foo/podcast.json \\
    --alignment projects/foo/audio/alignment.json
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

from podcast_lib import load_podcast, project_dir_from_script, resolve_path  # noqa: E402
from story_format import resolve_aspect_ratio, resolve_dimensions  # noqa: E402
from story_motion import normalize_motion  # noqa: E402
from story_subtitles import (  # noqa: E402
    build_subtitle_cues_for_scene,
    merge_subtitle_config,
)


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr[-3000:]}"
        )


def slice_audio(
    *,
    source: Path,
    dest: Path,
    start_ms: int,
    end_ms: int,
) -> None:
    start_s = max(start_ms, 0) / 1000.0
    duration_s = max(end_ms - start_ms, 1) / 1000.0
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start_s:.3f}",
            "-i",
            str(source),
            "-t",
            f"{duration_s:.3f}",
            "-c:a",
            "libmp3lame",
            "-q:a",
            "2",
            str(dest),
        ]
    )


def load_alignment(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def scene_by_id(data: dict) -> dict[str, dict]:
    return {s["id"]: s for s in data.get("scenes", [])}


def build_timeline(
    podcast_path: Path,
    alignment_path: Path,
    *,
    work_dir: Path | None = None,
    output_rel: str | None = None,
) -> dict:
    project_dir = project_dir_from_script(podcast_path)
    variant_dir = work_dir.resolve() if work_dir else project_dir
    data = load_podcast(podcast_path)
    alignment = load_alignment(alignment_path)

    aspect_ratio = resolve_aspect_ratio(data)
    width, height = resolve_dimensions(data, aspect_ratio)
    fps = int(data.get("fps", 30))
    tail_ms = int(data.get("scene_tail_ms", 400))
    gap_ms = int(data.get("scene_gap_ms", 0))
    motion_default = normalize_motion(data.get("motion_default"))
    subtitle_config = merge_subtitle_config(None, data)
    subtitles_on = bool(subtitle_config.get("enabled", True))
    all_words = alignment.get("words") or []

    audio_rel = alignment.get("audio") or "audio/narration.mp3"
    source_audio = resolve_path(project_dir, audio_rel)
    if not source_audio.is_file():
        source_audio = variant_dir / audio_rel
    if not source_audio.is_file():
        raise FileNotFoundError(f"Narration audio missing: {source_audio}")

    scenes_meta = scene_by_id(data)
    scenes_out = []

    for row in alignment.get("scenes", []):
        sid = row["id"]
        meta = scenes_meta.get(sid)
        if not meta:
            raise KeyError(f"alignment scene {sid!r} not in podcast.json")

        image_rel = meta.get("image")
        if not image_rel:
            raise ValueError(f"Scene {sid!r} missing image path")
        image_path = resolve_path(project_dir, image_rel)
        if not image_path.is_file():
            raise FileNotFoundError(f"Scene image missing: {image_path}")

        start_ms = int(row["start_ms"])
        end_ms = int(row["end_ms"])
        speech_ms = max(end_ms - start_ms, 1)
        duration_ms = speech_ms + tail_ms + gap_ms

        slice_rel = f"audio/{sid}.mp3"
        slice_path = variant_dir / slice_rel
        slice_audio(
            source=source_audio,
            dest=slice_path,
            start_ms=start_ms,
            end_ms=end_ms,
        )

        scene_entry: dict = {
                "id": sid,
                "image": image_rel,
                "duration_ms": duration_ms,
                "motion": normalize_motion(meta.get("motion"), fallback=motion_default),
                "audio": [
                    {
                        "path": slice_rel,
                        "character_id": "narrator",
                        "start_ms": 0,
                        "duration_ms": speech_ms,
                        "volume": 1.0,
                    }
                ],
                "ambient": None,
            }
        if subtitles_on:
            sub_text = (meta.get("subtitle") or meta.get("text") or "").strip()
            if sub_text:
                scene_entry["subtitle_cues"] = build_subtitle_cues_for_scene(
                    sub_text,
                    speech_ms,
                    scene_start_ms=start_ms,
                    all_words=all_words if isinstance(all_words, list) else None,
                    subtitle_config=subtitle_config,
                )
        scenes_out.append(scene_entry)

    timeline: dict = {
        "project": data.get("title", project_dir.name),
        "aspect_ratio": aspect_ratio,
        "width": width,
        "height": height,
        "fps": fps,
        "motion_default": motion_default,
        "output": output_rel or data.get("output", "output/final.mp4"),
        "scenes": scenes_out,
    }
    if variant_dir != project_dir:
        timeline["assets_root"] = os.path.relpath(project_dir, variant_dir)
    if data.get("subtitles") is not None:
        timeline["subtitles"] = data["subtitles"]
    elif subtitles_on:
        timeline["subtitles"] = subtitle_config
    return timeline


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("podcast", type=Path, help="Path to podcast.json")
    parser.add_argument(
        "--alignment",
        default=None,
        help="alignment.json (default: audio/alignment.json beside podcast)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="timeline.json output path",
    )
    parser.add_argument(
        "--work-dir",
        default=None,
        help="Variant work dir (e.g. variants/leda-1) — audio slices + timeline live here; images from podcast project root",
    )
    parser.add_argument(
        "--output-rel",
        default=None,
        help="MP4 path relative to work-dir (default: output/final.mp4)",
    )
    args = parser.parse_args()

    podcast_path = args.podcast.resolve()
    project_dir = project_dir_from_script(podcast_path)
    work_dir = Path(args.work_dir).resolve() if args.work_dir else project_dir
    if not work_dir.is_dir() and args.work_dir:
        work_dir.mkdir(parents=True, exist_ok=True)
    alignment_path = (
        Path(args.alignment).resolve()
        if args.alignment
        else work_dir / "audio" / "alignment.json"
    )
    if not alignment_path.is_file() and not args.alignment:
        alignment_path = project_dir / "audio" / "alignment.json"
    if not alignment_path.is_file():
        raise FileNotFoundError(f"Alignment missing: {alignment_path}")

    timeline = build_timeline(
        podcast_path,
        alignment_path,
        work_dir=work_dir if work_dir != project_dir else None,
        output_rel=args.output_rel,
    )
    out_path = Path(args.output) if args.output else work_dir / "timeline.json"
    out_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({len(timeline['scenes'])} scenes)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
