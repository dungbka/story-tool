#!/usr/bin/env python3
"""Generate shot/character images from script.json via vertex_gemini_image_generate.py."""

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
from story_format import (  # noqa: E402
    ASPECT_RATIOS,
    CHARACTER_SHEET_ASPECT_HINT,
    composition_suffix,
    resolve_aspect_ratio,
)

ROOT = SCRIPT_DIR.parent
GEN = SCRIPT_DIR / "vertex_gemini_image_generate.py"
IMAGE_SIZE_CHOICES = ("512", "1K", "2K", "4K")


def default_image_size() -> str:
    load_dotenv()
    val = os.environ.get("GEMINI_IMAGE_SIZE", "1K").strip()
    return val if val in IMAGE_SIZE_CHOICES else "1K"

# Gemini 3.1 Flash Image: up to 4 character refs per shot (see Google docs).
MAX_CHARACTER_REFS = 4

DEFAULT_CHARACTER_SHEET_SUFFIX = (
    "Full-body character reference sheet, neutral standing pose, feet visible, "
    "arms relaxed at sides, friendly neutral expression, facing camera, "
    "plain soft gradient background, no props, no scene, no other characters, no text."
)

DEFAULT_CHARACTER_CONSISTENCY = (
    "Attached reference images are identity guides only (face, hair, skin tone, "
    "costume design and colors). Do NOT copy pose, body angle, limb positions, "
    "facial expression, camera framing, or background from any reference. "
    "Draw a completely new pose and expression that matches the shot directions below."
)

DEFAULT_SHOT_DIRECTION_DEFAULT = (
    "Staging must follow the specified camera, action, and expression — "
    "characters act out the scene; they must not look frozen like the reference stills."
)


def _reference_preamble(character_refs: list[str], char_by_id: dict) -> str:
    if not character_refs:
        return ""
    labels: list[str] = []
    for i, cid in enumerate(character_refs, start=1):
        name = (char_by_id.get(cid) or {}).get("name") or cid
        labels.append(f"Reference image {i} is {name} (identity only).")
    return " ".join(labels)


def build_prompt(
    data: dict,
    shot: dict,
    *,
    for_character: bool = False,
    character_refs: list[str] | None = None,
    char_by_id: dict | None = None,
    aspect_ratio: str = "16:9",
) -> str:
    """Merge visual_style bible + mood + shot prompt for Gemini image generation."""
    style = data.get("visual_style") or {}
    parts: list[str] = []

    base = style.get("base", "").strip()
    if base:
        parts.append(base)

    era = style.get("era", "").strip()
    if era and not for_character:
        parts.append(era)

    anim = style.get("animation_style", "").strip()
    if anim:
        parts.append(anim)

    if for_character:
        sheet = style.get("character_sheet_suffix", "").strip() or DEFAULT_CHARACTER_SHEET_SUFFIX
        parts.append(sheet)
        parts.append(CHARACTER_SHEET_ASPECT_HINT.get(aspect_ratio, ""))
        parts.append(shot.get("visual_prompt") or shot.get("image_prompt", ""))
        return " ".join(p for p in parts if p)

    refs = character_refs or shot.get("character_refs") or []
    if refs and char_by_id:
        parts.append(_reference_preamble(refs, char_by_id))

    mood_key = shot.get("mood", "").strip()
    moods = style.get("moods") or {}
    if mood_key and mood_key in moods:
        parts.append(moods[mood_key].strip())
    elif mood_key:
        parts.append(mood_key)

    if refs:
        consistency = style.get("character_consistency", "").strip()
        parts.append(consistency or DEFAULT_CHARACTER_CONSISTENCY)

    direction: list[str] = []
    if shot.get("camera"):
        direction.append(f"Camera: {shot['camera']}")
    if shot.get("action"):
        direction.append(f"Action (new pose, not from reference): {shot['action']}")
    if shot.get("expression"):
        direction.append(f"Facial expression (must differ from reference still): {shot['expression']}")
    if direction:
        parts.append(". ".join(direction))
    else:
        default_dir = style.get("shot_direction_default", "").strip()
        parts.append(default_dir or DEFAULT_SHOT_DIRECTION_DEFAULT)

    custom_comp = style.get("shot_composition_suffix", "").strip()
    parts.append(custom_comp or composition_suffix(aspect_ratio))
    parts.append(shot.get("image_prompt") or shot.get("visual_prompt", ""))
    return " ".join(p for p in parts if p)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("script", type=Path)
    p.add_argument("--python", default=str(ROOT / ".venv" / "bin" / "python"))
    p.add_argument("--skip-existing", action="store_true", default=True)
    p.add_argument("--force", action="store_true", help="Regenerate even if file exists")
    p.add_argument("--delay", type=float, default=14.0)
    p.add_argument("--characters-only", action="store_true")
    p.add_argument("--shots-only", action="store_true")
    p.add_argument(
        "--image-size",
        default=default_image_size(),
        choices=list(IMAGE_SIZE_CHOICES),
        help="Default 1K or GEMINI_IMAGE_SIZE — enough for 1080p-class export",
    )
    p.add_argument(
        "--aspect-ratio",
        choices=list(ASPECT_RATIOS),
        default=None,
        help="Override script.json aspect_ratio (16:9 landscape or 9:16 vertical)",
    )
    args = p.parse_args()

    project = args.script.parent.resolve()
    data = json.loads(args.script.read_text(encoding="utf-8"))
    aspect_ratio = resolve_aspect_ratio(data, explicit=args.aspect_ratio)
    char_by_id = {c["id"]: c for c in data.get("characters", [])}
    print(f"aspect_ratio={aspect_ratio}")

    jobs: list[tuple[Path, str, list[str]]] = []

    if not args.shots_only:
        for c in data.get("characters", []):
            if not c.get("visual_prompt") or not c.get("image"):
                continue
            out = project / c["image"]
            prompt = build_prompt(
                data, c, for_character=True, char_by_id=char_by_id, aspect_ratio=aspect_ratio
            )
            jobs.append((out, prompt, []))

    if not args.characters_only:
        for scene in data.get("scenes", []):
            scene_mood = scene.get("mood")
            shots = scene.get("shots") or [
                {
                    "image": scene["image"],
                    "image_prompt": scene.get("image_prompt", ""),
                    "character_refs": scene.get("character_refs", []),
                    "mood": scene_mood,
                    "camera": scene.get("camera"),
                    "action": scene.get("action"),
                    "expression": scene.get("expression"),
                }
            ]
            for shot in shots:
                if shot.get("mood") is None and scene_mood:
                    shot = {**shot, "mood": scene_mood}
                img = shot.get("image")
                if not img:
                    continue
                refs_ids = [
                    r for r in shot.get("character_refs", []) if r in char_by_id
                ]
                prompt = build_prompt(
                    data,
                    shot,
                    character_refs=refs_ids,
                    char_by_id=char_by_id,
                    aspect_ratio=aspect_ratio,
                )
                if not prompt.strip():
                    continue
                refs = [
                    str(project / char_by_id[r]["image"])
                    for r in refs_ids
                    if char_by_id[r].get("image")
                ]
                if len(refs) > MAX_CHARACTER_REFS:
                    print(
                        f"warn {img}: max {MAX_CHARACTER_REFS} refs, using {refs[:MAX_CHARACTER_REFS]}",
                        file=sys.stderr,
                    )
                    refs = refs[:MAX_CHARACTER_REFS]
                jobs.append((project / img, prompt, refs))

    ok = fail = skip = 0
    for out, prompt, refs in jobs:
        out.parent.mkdir(parents=True, exist_ok=True)
        if args.skip_existing and not args.force and out.is_file():
            print(f"skip {out.name}")
            skip += 1
            continue
        cmd = [
            args.python,
            str(GEN),
            prompt,
            "-o",
            str(out),
            "--aspect-ratio",
            aspect_ratio,
            "--image-size",
            args.image_size,
        ]
        for r in refs:
            cmd.extend(["--reference", r])
        print(f"gen {out.relative_to(project)} refs={len(refs)}")
        proc = subprocess.run(cmd, cwd=str(ROOT))
        if proc.returncode == 0:
            ok += 1
        else:
            fail += 1
            print(f"FAILED {out}", file=sys.stderr)
        time.sleep(args.delay)

    print(f"done ok={ok} fail={fail} skip={skip}")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
