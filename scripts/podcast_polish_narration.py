#!/usr/bin/env python3
"""
Polish podcast scene text for natural Gemini TTS (pauses, rhythm, less monotone).

Updates scenes[].text in podcast.json (and clears top-level narration if present
so build_narration() re-joins polished scenes).

Usage:
  .venv/bin/python scripts/podcast_polish_narration.py projects/foo/podcast.json --dry-run
  .venv/bin/python scripts/podcast_polish_narration.py projects/foo/podcast.json --apply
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

from gcp_adc import adc_user_credentials_context, get_access_token, load_dotenv, resolve_project  # noqa: E402
from gemini_script_write import (  # noqa: E402
    _parse_json_loose,
    gemini_generate_resilient,
    resolve_location,
    resolve_model,
)
from podcast_lib import load_podcast, rule_polish_text_for_tts, scene_texts  # noqa: E402


def build_polish_prompt(scenes: list[tuple[str, str]], title: str) -> str:
    payload = {
        "title": title,
        "scenes": [{"id": sid, "text": text} for sid, text in scenes],
    }
    body = json.dumps(payload, ensure_ascii=False, indent=2)
    return f"""Bạn là editor lời thoại podcast tâm sự tiếng Việt cho Gemini TTS.

Chỉnh field "text" của TỪNG scene để giọng AI đọc PHẲNG, trầm, bớt nhấn nhá (understated):
- BỎ BỚT dấu … và ... thừa; mỗi scene tối đa 0–1 chỗ … thật cần (hoặc không dùng).
- Ưu tiên nối câu bằng dấu phẩy/chấm; tránh cắt quá ngắn từng cụm một dòng.
- Tối đa 1–2 xuống dòng \\n mỗi scene (nhịp thở nhẹ), không sau mọi cụm từ.
- Văn nói đời thường, không kịch, không quảng cáo, không diễn xuất.
- Giữ nguyên ý và số câu nội dung; không thêm hashtag/emoji.
- Không đổi id scene; trả đủ scene như input.

INPUT:
{body}

Trả về JSON:
{{
  "scenes": [
    {{ "id": "scene_01", "text": "..." }}
  ]
}}
"""


def polish_scenes(
    data: dict,
    *,
    project: str,
    location: str,
    model: str,
) -> list[tuple[str, str]]:
    scenes = scene_texts(data)
    title = str(data.get("title") or "")
    raw = gemini_generate_resilient(
        prompt=build_polish_prompt(scenes, title),
        project=project,
        location=location,
        model=model,
        json_mode=True,
    )
    parsed = _parse_json_loose(raw)
    rows = parsed.get("scenes") or []
    by_id = {str(r["id"]): str(r.get("text") or "").strip() for r in rows if r.get("id")}
    out: list[tuple[str, str]] = []
    for sid, _ in scenes:
        text = by_id.get(sid, "").strip()
        if not text:
            raise RuntimeError(f"Polish missing text for scene {sid!r}")
        out.append((sid, text))
    return out


def apply_polished(data: dict, polished: list[tuple[str, str]]) -> None:
    by_id = dict(polished)
    for scene in data.get("scenes", []):
        sid = scene["id"]
        if sid in by_id:
            scene["text"] = by_id[sid]
    if data.get("narration"):
        data["narration"] = ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("podcast", type=Path)
    parser.add_argument("--apply", action="store_true", help="Write polished text to podcast.json")
    parser.add_argument("--dry-run", action="store_true", help="Print JSON only, do not write")
    parser.add_argument(
        "--rules-only",
        action="store_true",
        help="Rule-based polish only (no Gemini API)",
    )
    parser.add_argument("--model", default=None)
    parser.add_argument("--location", default=None)
    args = parser.parse_args()

    load_dotenv()
    podcast_path = args.podcast.resolve()
    data = load_podcast(podcast_path)

    if args.rules_only:
        polished = [
            (sid, rule_polish_text_for_tts(text))
            for sid, text in scene_texts(data)
        ]
    else:
        location = resolve_location(args.location)
        model = resolve_model(args.model)
        try:
            with adc_user_credentials_context():
                token = get_access_token()
                project = resolve_project(None, access_token=token)
                polished = polish_scenes(
                    data, project=project, location=location, model=model
                )
        except Exception as err:
            print(f"Gemini polish failed ({err}); using --rules-only fallback", file=sys.stderr)
            polished = [
                (sid, rule_polish_text_for_tts(text))
                for sid, text in scene_texts(data)
            ]

    if args.dry_run or not args.apply:
        print(json.dumps({"scenes": [{"id": s, "text": t} for s, t in polished]}, ensure_ascii=False, indent=2))
        if not args.apply:
            print("\n(dry-run — use --apply to update podcast.json)", file=sys.stderr)
        return 0

    apply_polished(data, polished)
    podcast_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {podcast_path} ({len(polished)} scenes)")
    print("Next: podcast_tts_synthesize.py → forced_align → timeline → render")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
