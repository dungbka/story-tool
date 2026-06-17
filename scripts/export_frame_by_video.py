#!/usr/bin/env python3
"""
Extract frames from videos in a folder using ffmpeg.

Usage:
  .venv/bin/python scripts/export_frame_by_video.py --fps 1
"""

from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path

# Setup path to import from current directory (scripts)
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gcp_adc import load_dotenv

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def extract_frames(video_path: Path, output_dir: Path, fps: float) -> list[Path]:
    """Extract frames from video using ffmpeg."""
    output_dir.mkdir(parents=True, exist_ok=True)
    pattern = output_dir / "frame_%04d.png"
    
    # Run ffmpeg command
    cmd = [
        "ffmpeg",
        "-y",
        "-i", str(video_path),
        "-vf", f"fps={fps}",
        str(pattern)
    ]
    logging.info("Extracting frames: %s", " ".join(cmd))
    
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        logging.error("Failed to extract frames: %s", proc.stderr)
        raise RuntimeError(f"ffmpeg failed: {proc.stderr}")
        
    frames = sorted(output_dir.glob("frame_*.png"))
    logging.info("Extracted %d frames to %s", len(frames), output_dir)
    return frames


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract video frames in a folder without any modification."
    )
    parser.add_argument("--fps", type=float, default=1.0, help="Frames per second to extract (default: 1.0)")
    parser.add_argument(
        "--input-dir", 
        default=str(SCRIPT_DIR.parent.parent / "tool-edit-video-by-frame" / "input"),
        help="Input folder containing video files"
    )
    parser.add_argument(
        "--output-dir", 
        default=str(SCRIPT_DIR.parent.parent / "tool-edit-video-by-frame" / "output"),
        help="Output folder for extracted frames"
    )
    parser.add_argument("--video", default=None, help="Specific video file name to process (e.g. 0617-2.mp4)")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose logging")
    
    args = parser.parse_args(argv)
    
    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=log_level, format="%(asctime)s %(levelname)s %(message)s")
    
    load_dotenv()
        
    input_path = Path(args.input_dir).resolve()
    output_path = Path(args.output_dir).resolve()
    
    if not input_path.is_dir():
        logging.error("Input directory not found: %s", input_path)
        return 1
        
    if args.video:
        video_names = [v.strip() for v in args.video.split(",") if v.strip()]
        videos = []
        for name in video_names:
            video_file = input_path / name
            if not video_file.is_file():
                logging.error("Specified video not found: %s", video_file)
                return 1
            videos.append(video_file)
    else:
        videos = sorted(
            p for p in input_path.iterdir()
            if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS and not p.name.startswith(".")
        )
    
    if not videos:
        logging.warning("No video files found in %s", input_path)
        return 0
        
    logging.info("Found %d videos to process", len(videos))
    
    for video in videos:
        video_name = video.stem
        logging.info("Processing video: %s", video.name)
        
        # Save frames directly under output/video_name/
        dest_dir = output_path / video_name
        
        try:
            extract_frames(video, dest_dir, args.fps)
        except Exception as exc:
            logging.error("Failed to extract frames for %s: %s", video.name, exc)
            continue
            
    logging.info("All videos processed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
