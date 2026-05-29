#!/usr/bin/env python3
"""Generate scene images from podcast.json via vertex_gemini_image_generate.py."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gcp_adc import load_dotenv  # noqa: E402
from story_format import ASPECT_RATIOS, composition_suffix, resolve_aspect_ratio  # noqa: E402

ROOT = SCRIPT_DIR.parent
GEN = SCRIPT_DIR / "vertex_gemini_image_generate.py"
IMAGE_SIZE_CHOICES = ("512", "1K", "2K", "4K")
MAX_CHARACTER_REFS = 4

DEFAULT_SHOT_DIRECTION = (
    "Vertical 9:16 cinematic landscape-first framing like Makoto Shinkai: "
    "generous sky and environment, small or distant human figure optional, "
    "emotion through place and light not face close-up, no portrait podcast framing."
)
DEFAULT_CHARACTER_SHEET_SUFFIX = (
    "Full-body character reference sheet, neutral standing pose, feet visible, "
    "arms relaxed at sides, friendly neutral expression, facing camera, "
    "plain soft gradient background, no props, no scene, no other characters, no text."
)
DEFAULT_CHARACTER_CONSISTENCY = (
    "Attached reference images are identity guides only (face, hair, skin tone, "
    "costume design and colors). Do NOT copy pose, body angle, limb positions, "
    "facial expression, camera framing, or background from any reference. "
    "In wide shots the figure may be small, back-turned, or silhouette — "
    "match outfit and hair color from reference only. "
    "Draw a completely new pose and composition that matches the shot directions below."
)


def default_image_size() -> str:
    load_dotenv()
    val = os.environ.get("GEMINI_IMAGE_SIZE", "1K").strip()
    return val if val in IMAGE_SIZE_CHOICES else "1K"


def _reference_preamble(character_refs: list[str], char_by_id: dict) -> str:
    if not character_refs:
        return ""
    labels: list[str] = []
    for i, cid in enumerate(character_refs, start=1):
        name = (char_by_id.get(cid) or {}).get("name") or cid
        labels.append(f"Reference image {i} is {name} (identity only).")
    return " ".join(labels)


def build_character_prompt(data: dict, character: dict, *, aspect_ratio: str) -> str:
    style = data.get("visual_style") or {}
    parts: list[str] = []
    for key in ("base", "animation_style"):
        val = style.get(key, "").strip()
        if val:
            parts.append(val)
    sheet = style.get("character_sheet_suffix", "").strip() or DEFAULT_CHARACTER_SHEET_SUFFIX
    parts.append(sheet)
    if aspect_ratio == "9:16":
        parts.append("tall 9:16 vertical character sheet framing, full body centered")
    else:
        parts.append("wide 16:9 character sheet framing")
    parts.append(character.get("visual_prompt") or "")
    return " ".join(p for p in parts if p)


def build_prompt(data: dict, scene: dict, *, aspect_ratio: str) -> str:
    style = data.get("visual_style") or {}
    parts: list[str] = []
    char_by_id = {c.get("id"): c for c in data.get("characters", []) if c.get("id")}

    for key in ("base", "animation_style"):
        val = style.get(key, "").strip()
        if val:
            parts.append(val)

    mood_key = (scene.get("mood") or "").strip()
    moods = style.get("moods") or {}
    if mood_key and mood_key in moods:
        parts.append(moods[mood_key].strip())
    elif mood_key:
        parts.append(mood_key)

    refs = list(scene.get("character_refs") or [])
    if refs:
        if len(refs) > MAX_CHARACTER_REFS:
            refs = refs[:MAX_CHARACTER_REFS]
        parts.append(_reference_preamble(refs, char_by_id))
        consistency = style.get("character_consistency", "").strip()
        parts.append(consistency or DEFAULT_CHARACTER_CONSISTENCY)

    direction: list[str] = []
    if scene.get("camera"):
        direction.append(f"Camera: {scene['camera']}")
    if scene.get("action"):
        direction.append(f"Action (new pose, not from reference): {scene['action']}")
    if scene.get("expression"):
        direction.append(f"Expression (must differ from reference still): {scene['expression']}")
    if direction:
        parts.append(". ".join(direction))
    else:
        default_dir = style.get("shot_direction_default", "").strip()
        parts.append(default_dir or DEFAULT_SHOT_DIRECTION)

    custom_comp = style.get("shot_composition_suffix", "").strip()
    parts.append(custom_comp or composition_suffix(aspect_ratio))
    parts.append(scene.get("image_prompt") or scene.get("visual_prompt", ""))
    return " ".join(p for p in parts if p)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("podcast", type=Path)
    p.add_argument("--python", default=str(ROOT / ".venv" / "bin" / "python"))
    p.add_argument("--force", action="store_true")
    p.add_argument("--delay", type=float, default=14.0)
    p.add_argument("--characters-only", action="store_true")
    p.add_argument("--shots-only", action="store_true")
    p.add_argument(
        "--image-size",
        default=default_image_size(),
        choices=list(IMAGE_SIZE_CHOICES),
    )
    p.add_argument(
        "--aspect-ratio",
        choices=list(ASPECT_RATIOS),
        default=None,
        help="Override podcast.json aspect_ratio",
    )
    args = p.parse_args()

    podcast_path = args.podcast.resolve()
    project_dir = podcast_path.parent
    data = json.loads(podcast_path.read_text(encoding="utf-8"))
    aspect_ratio = args.aspect_ratio or resolve_aspect_ratio(data)

    if aspect_ratio != "9:16":
        print(
            f"Warning: podcast pipeline expects 9:16; got {aspect_ratio!r}",
            file=sys.stderr,
        )

    py = args.python
    if not Path(py).is_file():
        raise FileNotFoundError(f"Python not found: {py}")

    generated = 0
    char_by_id = {c.get("id"): c for c in data.get("characters", []) if c.get("id")}

    if not args.shots_only:
        for character in data.get("characters", []):
            cid = character.get("id")
            img_rel = character.get("image")
            if not cid or not img_rel:
                continue
            out_path = (project_dir / img_rel).resolve()
            if out_path.is_file() and not args.force:
                print(f"  skip character {cid}: exists {img_rel}")
                continue
            prompt = build_character_prompt(data, character, aspect_ratio=aspect_ratio)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            cmd = [
                py,
                str(GEN),
                prompt,
                "-o",
                str(out_path),
                "--aspect-ratio",
                aspect_ratio,
                "--image-size",
                args.image_size,
            ]
            print(f"  gen character {cid} → {img_rel}")
            subprocess.run(cmd, check=True)
            generated += 1
            if args.delay > 0:
                time.sleep(args.delay)

    if args.characters_only:
        print(f"Done. Generated {generated} image(s).")
        return 0

    for scene in data.get("scenes", []):
        sid = scene["id"]
        out_rel = scene.get("image")
        if not out_rel:
            print(f"  skip {sid}: no image path")
            continue
        out_path = (project_dir / out_rel).resolve()
        if out_path.is_file() and not args.force:
            print(f"  skip {sid}: exists {out_rel}")
            continue

        prompt = build_prompt(data, scene, aspect_ratio=aspect_ratio)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            py,
            str(GEN),
            prompt,
            "-o",
            str(out_path),
            "--aspect-ratio",
            aspect_ratio,
            "--image-size",
            args.image_size,
        ]
        refs = list(scene.get("character_refs") or [])
        if len(refs) > MAX_CHARACTER_REFS:
            refs = refs[:MAX_CHARACTER_REFS]
        for cid in refs:
            c = char_by_id.get(cid)
            if not c or not c.get("image"):
                print(f"  warn {sid}: missing character image for ref {cid!r}")
                continue
            ref_path = (project_dir / c["image"]).resolve()
            if not ref_path.is_file():
                print(f"  warn {sid}: ref image not found {c['image']}")
                continue
            cmd.extend(["--reference", str(ref_path)])
        print(f"  gen {sid} → {out_rel}")
        subprocess.run(cmd, check=True)
        generated += 1
        if args.delay > 0:
            time.sleep(args.delay)

    print(f"Done. Generated {generated} image(s).")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
