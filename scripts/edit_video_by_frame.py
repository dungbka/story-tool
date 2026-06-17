#!/usr/bin/env python3
"""
Extract frames from videos in a folder, edit each frame using Gemini Image API (Vertex AI),
and save the edited frames to the output folder.

Usage:
  .venv/bin/python scripts/edit_video_by_frame.py --prompt "cyberpunk style, neon lights" --fps 1
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Setup path to import from current directory (scripts)
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gcp_adc import (
    adc_user_credentials_context,
    get_access_token,
    load_dotenv,
    resolve_project,
)
from vertex_gemini_image_generate import (
    generate_png_resilient,
    resolve_image_size,
    resolve_location,
    resolve_model,
)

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


import struct


def get_image_size(file_path: Path) -> tuple[int, int] | None:
    try:
        with open(file_path, "rb") as f:
            data = f.read(24)
            if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
                w, h = struct.unpack(">II", data[16:24])
                return w, h
    except Exception:
        pass
    return None


def detect_aspect_ratio(frame_path: Path) -> str:
    size = get_image_size(frame_path)
    if not size:
        return "16:9"
    w, h = size
    target_ratio = w / h
    
    supported_ratios = [
        "1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9"
    ]
    
    best_ratio = "16:9"
    min_diff = float("inf")
    
    for r_str in supported_ratios:
        num, den = map(float, r_str.split(":"))
        ratio_val = num / den
        diff = abs(target_ratio - ratio_val)
        if diff < min_diff:
            min_diff = diff
            best_ratio = r_str
            
    return best_ratio


def edit_frames(
    frames: list[Path],
    output_dir: Path,
    prompt: str,
    *,
    project: str,
    location: str,
    model: str,
    image_size: str,
    aspect_ratio: str,
) -> None:
    """Send each frame to Gemini Image API for editing."""
    output_dir.mkdir(parents=True, exist_ok=True)
    
    total = len(frames)
    for idx, frame_path in enumerate(frames):
        dest_path = output_dir / frame_path.name
        if dest_path.exists():
            logging.info("[%d/%d] Skipping existing output %s", idx + 1, total, dest_path.name)
            continue
            
        logging.info("[%d/%d] Modifying %s using Gemini Image API...", idx + 1, total, frame_path.name)
        
        try:
            with adc_user_credentials_context():
                png_bytes = generate_png_resilient(
                    prompt=prompt,
                    project=project,
                    location=location,
                    model=model,
                    aspect_ratio=aspect_ratio,
                    image_size=image_size,
                    reference_paths=[str(frame_path)],
                )
            
            dest_path.write_bytes(png_bytes)
            logging.info("Saved edited frame to %s", dest_path)
        except Exception as exc:
            logging.error("Failed to edit frame %s: %s", frame_path.name, exc)


def reconstruct_video(
    edited_dir: Path,
    original_video_path: Path,
    output_video_path: Path,
    fps: float,
) -> None:
    """Reconstruct video from edited frames and merge original audio."""
    pattern = edited_dir / "frame_%04d.png"
    
    # We read images at 'fps' framerate, output at 30 fps, and merge original audio if present
    cmd = [
        "ffmpeg",
        "-y",
        "-framerate", str(fps),
        "-i", str(pattern),
        "-i", str(original_video_path),
        "-r", "30",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-map", "0:v:0",
        "-map", "1:a?",
        "-shortest",
        str(output_video_path)
    ]
    logging.info("Reconstructing video: %s", " ".join(cmd))
    
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        logging.error("Failed to reconstruct video: %s", proc.stderr)
        raise RuntimeError(f"ffmpeg failed: {proc.stderr}")
        
    logging.info("Successfully reconstructed video at %s", output_video_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract video frames, edit them with Gemini Image API, and output results."
    )
    parser.add_argument("--prompt", required=True, help="Image modification prompt (English works best)")
    parser.add_argument("--fps", type=float, default=1.0, help="Frames per second to extract (default: 1.0)")
    parser.add_argument(
        "--input-dir", 
        default=str(SCRIPT_DIR.parent.parent / "tool-edit-video-by-frame" / "input"),
        help="Input folder containing video files"
    )
    parser.add_argument(
        "--output-dir", 
        default=str(SCRIPT_DIR.parent.parent / "tool-edit-video-by-frame" / "output"),
        help="Output folder for frames and processed results"
    )
    parser.add_argument("--aspect-ratio", default="auto", help="Aspect ratio for generated images (default: auto)")
    parser.add_argument("--image-size", default="1K", help="Output image size (e.g. 512, 1K, 2K, 4K)")
    parser.add_argument("--model", default=None, help="Vertex Gemini image model ID")
    parser.add_argument("--location", default=None, help="Vertex AI location")
    parser.add_argument("--project", default=None, help="Vertex AI project ID")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose logging")
    
    args = parser.parse_args(argv)
    
    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=log_level, format="%(asctime)s %(levelname)s %(message)s")
    
    # Load env & setup Vertex AI
    load_dotenv()
    try:
        with adc_user_credentials_context():
            token = get_access_token()
            project = resolve_project(args.project, access_token=token)
            location = resolve_location(args.location)
            model = resolve_model(args.model)
            image_size = resolve_image_size(args.image_size)
    except Exception as exc:
        logging.error("Vertex AI auth initialization failed. Make sure you ran 'gcloud auth application-default login'. Error: %s", exc)
        return 1
        
    input_path = Path(args.input_dir).resolve()
    output_path = Path(args.output_dir).resolve()
    
    if not input_path.is_dir():
        logging.error("Input directory not found: %s", input_path)
        return 1
        
    videos = sorted(
        p for p in input_path.iterdir()
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS and not p.name.startswith(".")
    )
    
    if not videos:
        logging.warning("No video files found in %s", input_path)
        return 0
        
    logging.info("Found %d videos in %s", len(videos), input_path)
    
    for video in videos:
        video_name = video.stem
        logging.info("Processing video: %s", video.name)
        
        # Paths
        frame_dir = output_path / "frame" / video_name
        edited_dir = output_path / video_name
        
        # Step 1: Extract frames
        try:
            frames = extract_frames(video, frame_dir, args.fps)
        except Exception as exc:
            logging.error("Failed to extract frames for %s: %s", video.name, exc)
            continue
            
        if not frames:
            logging.warning("No frames extracted from video %s", video.name)
            continue
            
        # Step 2: Edit frames using Gemini
        aspect_ratio = args.aspect_ratio
        if aspect_ratio.lower() == "auto" and frames:
            aspect_ratio = detect_aspect_ratio(frames[0])
            logging.info("Auto-detected aspect ratio from first frame: %s", aspect_ratio)

        edit_frames(
            frames=frames,
            output_dir=edited_dir,
            prompt=args.prompt,
            project=project,
            location=location,
            model=model,
            image_size=image_size,
            aspect_ratio=aspect_ratio,
        )

        # Step 3: Reconstruct video
        output_video_path = output_path / f"{video_name}_edited.mp4"
        try:
            reconstruct_video(edited_dir, video, output_video_path, args.fps)
        except Exception as exc:
            logging.error("Failed to reconstruct video for %s: %s", video.name, exc)
        
    logging.info("All videos processed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
