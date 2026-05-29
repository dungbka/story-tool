#!/usr/bin/env python3
"""
Forced-align podcast narration to scene boundaries using stable-ts (Whisper).

Requires: pip install -r scripts/requirements-podcast.txt

Usage:
  .venv/bin/python scripts/podcast_forced_align.py projects/foo/podcast.json \\
    --audio projects/foo/audio/narration.mp3 \\
    -o projects/foo/audio/alignment.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gcp_adc import load_dotenv  # noqa: E402
from podcast_lib import (  # noqa: E402
    build_narration,
    load_podcast,
    normalize_text,
    normalize_words,
    project_dir_from_script,
    scene_texts,
)
from story_subtitles import proportional_cue_words, tokenize_display_words  # noqa: E402


def _collect_aligned_words(result) -> list[dict]:
    words: list[dict] = []
    for seg in result.segments or []:
        seg_words = getattr(seg, "words", None) or []
        for w in seg_words:
            token = getattr(w, "word", None) or getattr(w, "text", "")
            token = str(token).strip()
            if not token:
                continue
            words.append(
                {
                    "word": token,
                    "start": float(w.start),
                    "end": float(w.end),
                }
            )
    return words


def _word_tokens_for_match(word: str) -> str:
    return normalize_text(word).lower()


def map_scenes_to_timestamps(
    scenes: list[tuple[str, str]],
    aligned_words: list[dict],
    *,
    audio_duration_ms: int | None = None,
) -> list[dict]:
    if not aligned_words:
        raise RuntimeError("No aligned words returned — check audio and transcript")

    norm_aligned = [_word_tokens_for_match(w["word"]) for w in aligned_words]
    cursor = 0
    scene_rows: list[dict] = []

    for scene_id, scene_text in scenes:
        scene_tokens = [_word_tokens_for_match(t) for t in normalize_words(scene_text)]
        if not scene_tokens:
            raise ValueError(f"Scene {scene_id!r} has no tokens after normalize")

        start_idx = None
        for i in range(cursor, len(norm_aligned) - len(scene_tokens) + 1):
            window = norm_aligned[i : i + len(scene_tokens)]
            if window == scene_tokens:
                start_idx = i
                break

        if start_idx is None:
            # Fallback: sequential slice by token count
            if cursor + len(scene_tokens) > len(aligned_words):
                raise RuntimeError(
                    f"Cannot align scene {scene_id!r}: not enough aligned words "
                    f"(need {len(scene_tokens)} from index {cursor}, have {len(aligned_words)})"
                )
            start_idx = cursor
            print(
                f"Warning: exact token match failed for {scene_id!r}; "
                f"using sequential fallback at word {cursor}",
                file=sys.stderr,
            )

        end_idx = start_idx + len(scene_tokens) - 1
        start_ms = int(aligned_words[start_idx]["start"] * 1000)
        end_ms = int(aligned_words[end_idx]["end"] * 1000)
        if end_ms <= start_ms:
            end_ms = start_ms + 1

        scene_rows.append(
            {
                "id": scene_id,
                "text": scene_text,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "duration_ms": end_ms - start_ms,
                "word_start_index": start_idx,
                "word_end_index": end_idx,
            }
        )
        cursor = end_idx + 1

    # Extend last scene to audio end if slightly short
    if audio_duration_ms is not None and scene_rows:
        last = scene_rows[-1]
        if last["end_ms"] < audio_duration_ms:
            gap = audio_duration_ms - last["end_ms"]
            if gap <= 1500:
                last["end_ms"] = audio_duration_ms
                last["duration_ms"] = last["end_ms"] - last["start_ms"]

    return scene_rows


def ffprobe_duration_ms(path: Path) -> int:
    import subprocess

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


def aligned_words_to_ms(aligned_words: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for w in aligned_words:
        token = str(w.get("word") or "").strip()
        if not token:
            continue
        start_ms = int(float(w["start"]) * 1000)
        end_ms = int(float(w["end"]) * 1000)
        if end_ms <= start_ms:
            end_ms = start_ms + 1
        rows.append({"word": token, "start_ms": start_ms, "end_ms": end_ms})
    return rows


def proportional_alignment_words(
    scenes: list[tuple[str, str]],
    scene_rows: list[dict],
) -> list[dict]:
    """Per-word timings from proportional scene boundaries (karaoke fallback)."""
    out: list[dict] = []
    for (_, scene_text), row in zip(scenes, scene_rows):
        tokens = tokenize_display_words(scene_text)
        if not tokens:
            continue
        dur = max(int(row["end_ms"]) - int(row["start_ms"]), 1)
        local = proportional_cue_words(tokens, dur)
        base = int(row["start_ms"])
        for w in local:
            out.append(
                {
                    "word": w["word"],
                    "start_ms": base + int(w["start_ms"]),
                    "end_ms": base + int(w["end_ms"]),
                }
            )
    return out


def proportional_align(
    scenes: list[tuple[str, str]],
    audio_duration_ms: int,
) -> list[dict]:
    """Fallback when stable-ts/torch unavailable: split by text length share."""
    weights = [max(len(normalize_text(text)), 1) for _, text in scenes]
    total = sum(weights)
    cursor = 0
    rows: list[dict] = []
    for (scene_id, scene_text), weight in zip(scenes, weights):
        dur = max(int(audio_duration_ms * weight / total), 1)
        end = min(cursor + dur, audio_duration_ms)
        if scene_id == scenes[-1][0]:
            end = audio_duration_ms
        rows.append(
            {
                "id": scene_id,
                "text": scene_text,
                "start_ms": cursor,
                "end_ms": end,
                "duration_ms": end - cursor,
                "method": "proportional",
            }
        )
        cursor = end
    return rows


def run_align(audio_path: Path, narration: str, *, model_name: str, language: str):
    try:
        import stable_whisper
    except ImportError as e:
        raise RuntimeError(
            "stable-ts not installed. Run: bash scripts/setup_podcast_venv.sh"
        ) from e

    model = stable_whisper.load_model(model_name)
    return model.align(str(audio_path), narration, language=language)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("podcast", type=Path, help="Path to podcast.json")
    parser.add_argument("--audio", required=True, help="Path to narration MP3/WAV")
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="alignment.json path (default: audio/alignment.json)",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Whisper model for stable-ts (default: WHISPER_ALIGN_MODEL or small)",
    )
    parser.add_argument("--language", default="vi", help="Alignment language code")
    args = parser.parse_args()

    load_dotenv()
    podcast_path = args.podcast.resolve()
    project_dir = project_dir_from_script(podcast_path)
    data = load_podcast(podcast_path)
    narration = build_narration(data)
    scenes = scene_texts(data)

    audio_path = Path(args.audio).resolve()
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio not found: {audio_path}")

    model_name = (args.model or os.environ.get("WHISPER_ALIGN_MODEL") or "small").strip()
    out_path = (
        Path(args.output)
        if args.output
        else project_dir / "audio" / "alignment.json"
    )

    duration_ms = ffprobe_duration_ms(audio_path)
    align_method = "stable-ts"
    scene_rows: list[dict]
    words_ms: list[dict] = []

    try:
        print(
            f"Aligning {audio_path.name} with model={model_name!r} "
            f"lang={args.language!r}"
        )
        print(f"  narration chars: {len(narration)}, scenes: {len(scenes)}")
        result = run_align(
            audio_path, narration, model_name=model_name, language=args.language
        )
        aligned_words = _collect_aligned_words(result)
        print(f"  aligned words: {len(aligned_words)}")
        scene_rows = map_scenes_to_timestamps(
            scenes, aligned_words, audio_duration_ms=duration_ms
        )
        words_ms = aligned_words_to_ms(aligned_words)
    except (ImportError, RuntimeError) as err:
        print(f"  stable-ts unavailable ({err}); using proportional fallback", file=sys.stderr)
        align_method = "proportional"
        scene_rows = proportional_align(scenes, duration_ms)
        words_ms = proportional_alignment_words(scenes, scene_rows)

    payload = {
        "audio": str(audio_path.relative_to(project_dir))
        if audio_path.is_relative_to(project_dir)
        else str(audio_path),
        "language": args.language,
        "model": model_name if align_method == "stable-ts" else None,
        "align_method": align_method,
        "narration_chars": len(narration),
        "audio_duration_ms": duration_ms,
        "scenes": scene_rows,
        "words": words_ms,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({len(scene_rows)} scenes)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
