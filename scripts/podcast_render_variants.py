#!/usr/bin/env python3
"""
Render voice-variant MP4s per podcast topic (4× Gemini by default; ElevenLabs optional via variants file).

Shared once per topic: scenes, characters, podcast.json text/images/motion.
Per variant: TTS → align → timeline under variants/<id>/; MP4 deliverable → output/<task-id>-<id>.mp4.

Usage:
  .venv/bin/python scripts/podcast_render_variants.py projects/foo/podcast.json
  .venv/bin/python scripts/podcast_render_variants.py projects/foo/podcast.json --skip-images
  .venv/bin/python scripts/podcast_render_variants.py projects/foo/podcast.json --variant leda-1
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

DEFAULT_VARIANTS_FILE = (
    ROOT / ".cursor/skills/podcast-tam-su/podcast_voice_variants.default.json"
)
TASK_ID_RE = re.compile(r"^task-\d+$", re.I)


def normalize_task_id(raw: str) -> str:
    tid = raw.strip().lower()
    if not TASK_ID_RE.fullmatch(tid):
        raise ValueError(f"task_id must match task-####, got: {raw!r}")
    return tid


def resolve_task_id(
    project_dir: Path,
    podcast_data: dict,
    *,
    cli_task_id: str | None = None,
) -> str | None:
    if cli_task_id:
        return normalize_task_id(cli_task_id)
    from_json = (podcast_data.get("task_id") or "").strip()
    if from_json:
        return normalize_task_id(from_json)

    slug = project_dir.name
    prefix = f"projects/{slug}/"
    tasks_root = ROOT / "tasks"
    if not tasks_root.is_dir():
        return None

    matches: list[str] = []
    for task_dir in sorted(tasks_root.glob("task-*")):
        if not task_dir.is_dir():
            continue
        tid = task_dir.name
        for fname in ("spec.md", "result.json"):
            path = task_dir / fname
            if path.is_file() and prefix in path.read_text(encoding="utf-8"):
                matches.append(tid)
                break
    if not matches:
        return None
    return sorted(matches)[-1]


def variant_output_basename(task_id: str | None, variant_id: str) -> str:
    if task_id:
        return f"{task_id}-{variant_id}"
    return variant_id


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}")


def load_variants(path: Path | None) -> list[dict]:
    cfg_path = path or DEFAULT_VARIANTS_FILE
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    rows = data.get("variants") or []
    if len(rows) < 1:
        raise ValueError(f"No variants in {cfg_path}")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("podcast", type=Path)
    parser.add_argument(
        "--variants-file",
        type=Path,
        default=None,
        help=f"JSON with variants[] (default: {DEFAULT_VARIANTS_FILE.name})",
    )
    parser.add_argument(
        "--variant",
        action="append",
        default=[],
        metavar="ID",
        help="Only render this variant id (repeatable)",
    )
    parser.add_argument(
        "--skip-images",
        action="store_true",
        help="Skip character/scene image generation (reuse existing assets)",
    )
    parser.add_argument(
        "--skip-tts",
        action="store_true",
        help="Reuse variants/<id>/audio/narration.mp3 when present (no TTS API call)",
    )
    parser.add_argument(
        "--task-id",
        metavar="task-####",
        default=None,
        help="Task prefix for output MP4 names (default: podcast.json task_id or auto from tasks/)",
    )
    parser.add_argument("--hw-encode", action="store_true", help="Pass --hw-encode to story_render_mp4")
    parser.add_argument(
        "--polish",
        action="store_true",
        help="Run podcast_polish_narration.py --apply before TTS (once)",
    )
    parser.add_argument(
        "--tts-delay",
        type=float,
        default=15.0,
        help="Seconds to wait before each additional variant TTS call (default: 15, 0=off)",
    )
    args = parser.parse_args()

    py = sys.executable
    podcast_path = args.podcast.resolve()
    project_dir = podcast_path.parent
    podcast_data = json.loads(podcast_path.read_text(encoding="utf-8"))
    task_id = resolve_task_id(project_dir, podcast_data, cli_task_id=args.task_id)
    if task_id:
        print(f"Output prefix: {task_id}-*.mp4", flush=True)
    else:
        print(
            "Warning: no task_id — output files use variant id only "
            "(set podcast.json task_id or pass --task-id task-####)",
            flush=True,
        )
    variants = load_variants(args.variants_file)
    if args.variant:
        allowed = set(args.variant)
        variants = [v for v in variants if v["id"] in allowed]
        if not variants:
            raise SystemExit(f"No variants matched: {args.variant}")

    if args.polish:
        run([py, str(SCRIPT_DIR / "podcast_polish_narration.py"), str(podcast_path), "--apply"])

    if not args.skip_images:
        run(
            [
                py,
                str(SCRIPT_DIR / "podcast_generate_images.py"),
                str(podcast_path),
                "--characters-only",
                "--force",
            ]
        )
        run(
            [
                py,
                str(SCRIPT_DIR / "podcast_generate_images.py"),
                str(podcast_path),
                "--force",
                "--delay",
                "3",
            ]
        )

    for i, row in enumerate(variants):
        if i > 0 and args.tts_delay > 0:
            print(
                f"\nPause {args.tts_delay:.0f}s before next variant TTS (rate limit)...",
                flush=True,
            )
            time.sleep(args.tts_delay)

        vid = row["id"]
        provider = (row.get("provider") or "gemini").strip().lower()
        voice = row.get("voice")
        label = row.get("label") or vid
        work_dir = project_dir / "variants" / vid
        audio_dir = work_dir / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        narration_mp3 = audio_dir / "narration.mp3"
        alignment_json = audio_dir / "alignment.json"
        timeline_json = work_dir / "timeline.json"
        output_dir = project_dir / "output"
        output_dir.mkdir(parents=True, exist_ok=True)
        out_name = variant_output_basename(task_id, vid)
        output_mp4 = output_dir / f"{out_name}.mp4"
        # Relative from variants/<id>/ → project output/
        output_rel = f"../../output/{out_name}.mp4"

        print(f"\n=== {label} ({vid}) provider={provider} voice={voice or '-'} ===", flush=True)
        if args.skip_tts and narration_mp3.is_file() and narration_mp3.stat().st_size > 0:
            print(f"  skip TTS — reuse {narration_mp3}", flush=True)
        else:
            tts_cmd = [
                py,
                str(SCRIPT_DIR / "podcast_tts_synthesize.py"),
                str(podcast_path),
                "-o",
                str(narration_mp3),
                "--provider",
                provider,
            ]
            if provider == "elevenlabs":
                voice_id = (row.get("voice_id") or "").strip()
                if voice_id:
                    tts_cmd.extend(["--voice-id", voice_id])
            elif voice:
                tts_cmd.extend(["--voice", voice])
            run(tts_cmd)
        run(
            [
                py,
                str(SCRIPT_DIR / "podcast_forced_align.py"),
                str(podcast_path),
                "--audio",
                str(narration_mp3),
                "-o",
                str(alignment_json),
            ]
        )
        run(
            [
                py,
                str(SCRIPT_DIR / "podcast_timeline_build.py"),
                str(podcast_path),
                "--alignment",
                str(alignment_json),
                "--work-dir",
                str(work_dir),
                "--output-rel",
                output_rel,
                "-o",
                str(timeline_json),
            ]
        )
        render_cmd = [
            py,
            str(SCRIPT_DIR / "story_render_mp4.py"),
            str(timeline_json),
        ]
        if args.hw_encode:
            render_cmd.append("--hw-encode")
        run(render_cmd)
        print(f"Done: {output_mp4}", flush=True)

    output_dir = project_dir / "output"
    sample = variant_output_basename(task_id, "leda-1")
    print(f"\nAll {len(variants)} variant(s) → {output_dir}/{sample.replace('leda-1', '{variant}')}.mp4")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:
        print(f"Error: {err}", file=sys.stderr)
        sys.exit(1)
