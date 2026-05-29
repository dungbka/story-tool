#!/usr/bin/env python3
"""
Render timeline.json to MP4 (ffmpeg required).

Produces player-friendly output: yuv420p, AAC 48 kHz stereo, faststart moov.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from story_motion import build_motion_filter, resolve_scene_motion  # noqa: E402
from story_subtitles import (  # noqa: E402
    merge_subtitle_config,
    resolve_font_file,
    resolve_scene_subtitle_cues,
    subtitles_filter_path,
    write_scene_ass,
)

# Default: software x264 (mọi máy). macOS: h264_videotoolbox nhanh hơn (GPU).
VIDEO_CODEC_CHOICES = ("libx264", "h264_videotoolbox")

def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"{proc.stderr[-4000:]}"
        )


def resolve_video_codec(explicit: str | None, *, hw_encode: bool) -> str:
    if hw_encode and explicit and explicit != "h264_videotoolbox":
        raise ValueError("Use only one of --hw-encode or --video-codec")
    if hw_encode:
        return "h264_videotoolbox"
    if explicit:
        codec = explicit.strip()
        if codec not in VIDEO_CODEC_CHOICES:
            raise ValueError(
                f"Unknown --video-codec {codec!r}; choose: {', '.join(VIDEO_CODEC_CHOICES)}"
            )
        return codec
    env = os.environ.get("STORY_VIDEO_CODEC", "").strip()
    if env:
        if env not in VIDEO_CODEC_CHOICES:
            raise ValueError(
                f"Invalid STORY_VIDEO_CODEC={env!r}; choose: {', '.join(VIDEO_CODEC_CHOICES)}"
            )
        return env
    return "libx264"


def video_encode_args(codec: str, *, has_motion: bool) -> list[str]:
    """Extra ffmpeg args after ``-c:v <codec>``."""
    if codec == "libx264":
        tune = "film" if has_motion else "stillimage"
        return ["-preset", "medium", "-tune", tune, "-pix_fmt", "yuv420p"]
    if codec == "h264_videotoolbox":
        # VideoToolbox (macOS): no x264 preset/tune; bitrate mode for slideshow-style video
        return ["-b:v", "6M", "-pix_fmt", "yuv420p"]
    raise ValueError(f"Unsupported codec: {codec}")


def render_scene(
    *,
    project_dir: Path,
    assets_dir: Path,
    scene: dict,
    width: int,
    height: int,
    fps: int,
    work_dir: Path,
    video_codec: str,
    motion_default: dict | None = None,
    subtitle_config: dict | None = None,
) -> Path:
    scene_id = scene["id"]
    image = assets_dir / scene["image"]
    if not image.is_file():
        raise FileNotFoundError(f"Missing image: {image}")
    duration_s = scene["duration_ms"] / 1000.0
    segment = work_dir / f"{scene_id}.mp4"
    motion = resolve_scene_motion(scene, timeline_default=motion_default)
    vf = build_motion_filter(
        width=width,
        height=height,
        fps=fps,
        duration_s=duration_s,
        motion=motion,
    )
    sub_cfg = subtitle_config or {}
    cue_rows = resolve_scene_subtitle_cues(scene)
    if sub_cfg.get("enabled", True) and cue_rows:
        font_path = resolve_font_file(assets_dir, sub_cfg)
        timed_cues = [
            (str(row["text"]), int(row["start_ms"]) / 1000.0, int(row["end_ms"]) / 1000.0)
            for row in cue_rows
        ]
        ass_path = write_scene_ass(
            work_dir / f"{scene_id}.ass",
            text="",
            width=width,
            height=height,
            duration_s=duration_s,
            cfg=sub_cfg,
            font_path=font_path,
            cues=timed_cues,
        )
        fonts_dir = font_path.parent if font_path else None
        vf = f"{vf},{subtitles_filter_path(ass_path, fonts_dir)}"
    has_motion = (motion.get("type") or "zoom_in") != "none" and float(
        motion.get("amount", 0.06)
    ) > 0

    mixed_audio = work_dir / f"{scene_id}_mixed.m4a"
    inputs: list[str] = []
    filter_parts: list[str] = []
    input_idx = 0

    for track in scene.get("audio", []):
        path = project_dir / track["path"]
        if not path.is_file():
            raise FileNotFoundError(f"Missing audio: {path}")
        delay_ms = int(track.get("start_ms", 0))
        vol = float(track.get("volume", 1.0))
        inputs.extend(["-i", str(path)])
        filter_parts.append(
            f"[{input_idx}:a]adelay={delay_ms}|{delay_ms},volume={vol}[a{input_idx}]"
        )
        input_idx += 1

    ambient = scene.get("ambient")
    if ambient:
        amb_path = project_dir / ambient["path"]
        inputs.extend(["-i", str(amb_path)])
        vol = float(ambient.get("volume", 0.25))
        filter_parts.append(
            f"[{input_idx}:a]aloop=loop=-1:size=2e+09,atrim=0:{duration_s},"
            f"volume={vol}[a{input_idx}]"
        )
        input_idx += 1

    if not filter_parts:
        raise ValueError(f"Scene {scene_id} has no audio tracks")

    merge_labels = "".join(f"[a{i}]" for i in range(input_idx))
    filter_complex = (
        ";".join(filter_parts)
        + f";{merge_labels}amix=inputs={input_idx}:duration=longest,"
        "aresample=48000,aformat=channel_layouts=stereo[outa]"
    )

    run(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            filter_complex,
            "-map",
            "[outa]",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(mixed_audio),
        ]
    )

    video_input = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(fps),
        "-i",
        str(image),
        "-i",
        str(mixed_audio),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        video_codec,
        *video_encode_args(video_codec, has_motion=has_motion),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-t",
        f"{duration_s:.3f}",
        "-vf",
        vf,
        "-r",
        str(fps),
        "-shortest",
        str(segment),
    ]
    if not has_motion:
        # Static still: loop single frame for full duration.
        video_input[3:3] = ["-loop", "1"]
    run(video_input)
    return segment


def render_timeline(timeline_path: Path, *, video_codec: str) -> Path:
    project_dir = timeline_path.parent.resolve()
    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    assets_rel = timeline.get("assets_root")
    assets_dir = (project_dir / assets_rel).resolve() if assets_rel else project_dir
    width = int(timeline["width"])
    height = int(timeline["height"])
    fps = int(timeline["fps"])
    output_rel = timeline.get("output", "output/final.mp4")
    output_path = (project_dir / output_rel).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    motion_default = timeline.get("motion_default")
    subtitle_config = merge_subtitle_config(timeline)

    with tempfile.TemporaryDirectory(prefix="story_render_") as tmp:
        work = Path(tmp)
        segments: list[Path] = []
        any_motion = False
        for scene in timeline["scenes"]:
            m = resolve_scene_motion(scene, timeline_default=motion_default)
            if (m.get("type") or "zoom_in") != "none" and float(m.get("amount", 0.06)) > 0:
                any_motion = True
            seg = render_scene(
                project_dir=project_dir,
                assets_dir=assets_dir,
                scene=scene,
                width=width,
                height=height,
                fps=fps,
                work_dir=work,
                video_codec=video_codec,
                motion_default=motion_default,
                subtitle_config=subtitle_config,
            )
            segments.append(seg)

        list_file = work / "concat.txt"
        # concat demuxer requires escaped paths on Unix
        lines = []
        for seg in segments:
            p = str(seg).replace("'", "'\\''")
            lines.append(f"file '{p}'")
        list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        # Re-encode on concat for clean timestamps + faststart (IDE/browser friendly)
        run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-c:v",
                video_codec,
                *(
                    video_encode_args(video_codec, has_motion=any_motion)
                    if video_codec == "h264_videotoolbox"
                    else [
                        "-preset",
                        "medium",
                        "-tune",
                        "film" if any_motion else "stillimage",
                        "-pix_fmt",
                        "yuv420p",
                    ]
                ),
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-movflags",
                "+faststart",
                "-fflags",
                "+genpts",
                str(output_path),
            ]
        )

    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", help="Path to timeline.json")
    enc = parser.add_argument_group("video encoder")
    enc.add_argument(
        "--video-codec",
        choices=VIDEO_CODEC_CHOICES,
        default=None,
        help="libx264 (default, portable) or h264_videotoolbox (macOS hardware, faster)",
    )
    enc.add_argument(
        "--hw-encode",
        action="store_true",
        help="Shortcut for --video-codec h264_videotoolbox (macOS only)",
    )
    args = parser.parse_args()

    video_codec = resolve_video_codec(args.video_codec, hw_encode=args.hw_encode)
    timeline_path = Path(args.timeline).resolve()
    out = render_timeline(timeline_path, video_codec=video_codec)
    print(f"Wrote {out} (video codec: {video_codec})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
