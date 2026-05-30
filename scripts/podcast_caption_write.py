#!/usr/bin/env python3
"""
Generate one TikTok caption for the approved podcast script (Vertex Gemini).

Reads chosen script from sheet (Description must name script1|2|3) or --script / --script-file.

Usage:
  .venv/bin/python scripts/podcast_caption_write.py --task-id task-010
  .venv/bin/python scripts/podcast_caption_write.py --script-file tasks/task-010/script.txt -o caption.txt
  .venv/bin/python scripts/podcast_caption_write.py --task-id task-010 --no-sheet
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gcp_adc import adc_user_credentials_context, get_access_token, load_dotenv, resolve_project  # noqa: E402
from gemini_script_write import (  # noqa: E402
    _parse_json_loose,
    gemini_generate_resilient,
    resolve_location,
    resolve_model,
)


def build_caption_prompt(*, script: str, topic: str = "") -> str:
    topic_block = f"\nCHỦ ĐỀ / BỐI CẢNH:\n{topic.strip()}\n" if topic.strip() else ""
    return f"""Bạn viết **một** caption TikTok tiếng Việt cho video tâm sự podcast.

KỊCH BẢN ĐÃ CHỐT (caption phải khớp góc cảm xúc, không copy nguyên hook đầu kịch bản):
{script.strip()}
{topic_block}
YÊU CẦU CAPTION:
- Ngắn, tự nhiên, như suy nghĩ thoáng qua lúc đêm muộn; không văn mẫu, không quá dài.
- Cảm xúc: buồn nhẹ, tiếc nuối, cô đơn, healing hoặc yêu đơn phương.
- 1 câu hook relatable; dễ đọc trên điện thoại; chân thật, không dramatic quá; có thể dùng …
- Emoji tối thiểu (0–1 nếu cần). Cuối caption có thể thêm vài hashtag: #podcast #yeuthuong #tamsu #tinhyeu #chiatay #xuhuong #fyp #viral
- Vibe: anime buồn Your Name / 5 Centimeters Per Second; suy nghĩ 2 giờ sáng; nhẹ, thơ, hơi cô đơn.

Trả về JSON (chỉ JSON, không giải thích):
{{ "caption": "caption hoàn chỉnh (hook + hashtag nếu có)" }}
"""


def generate_caption(
    script: str,
    *,
    topic: str = "",
    project: str,
    location: str,
    model: str,
) -> str:
    raw = gemini_generate_resilient(
        prompt=build_caption_prompt(script=script, topic=topic),
        project=project,
        location=location,
        model=model,
        json_mode=True,
    )
    data = _parse_json_loose(raw)
    caption = (data.get("caption") or "").strip()
    if not caption:
        raise RuntimeError("Empty caption from Gemini")
    return caption


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate one TikTok caption for podcast script")
    parser.add_argument("--task-id", help="Read script from sheet; write caption column")
    parser.add_argument("--script", help="Script text (if not using --task-id)")
    parser.add_argument("--script-file", help="Path to script .txt")
    parser.add_argument("--topic", default="", help="Optional topic context for caption")
    parser.add_argument("-o", "--output", help="Save caption to file")
    parser.add_argument("--model", default=None)
    parser.add_argument("--project", default=None)
    parser.add_argument("--location", default=None)
    parser.add_argument("--no-sheet", action="store_true", help="Do not update sheet")
    args = parser.parse_args()

    script_key = ""
    topic = args.topic.strip()

    if args.task_id:
        from sheets_client import get_task, resolve_chosen_script, write_caption_to_sheet  # noqa: E402

        task = get_task(args.task_id)
        script_key, script = resolve_chosen_script(task)
        if not topic:
            topic = (task.get("topic") or task.get("task_name") or "").strip()
        print(f"Using {script_key} ({len(script)} chars)", file=sys.stderr)
    elif args.script_file:
        script = Path(args.script_file).read_text(encoding="utf-8").strip()
        if not script:
            raise SystemExit(f"Empty script file: {args.script_file}")
    elif args.script:
        script = args.script.strip()
        if not script:
            raise SystemExit("--script is empty")
    else:
        parser.error("Provide --task-id, --script, or --script-file")

    load_dotenv()
    model = resolve_model(args.model)
    with adc_user_credentials_context():
        token = get_access_token()
        project = resolve_project(args.project, access_token=token)
        location = resolve_location(args.location)
        print(f"model={model} project={project} location={location}", file=sys.stderr)
        caption = generate_caption(
            script,
            topic=topic,
            project=project,
            location=location,
            model=model,
        )

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(caption + "\n", encoding="utf-8")
        print(f"Wrote {out}", file=sys.stderr)

    print(caption)

    if args.task_id and not args.no_sheet:
        from sheets_client import write_caption_to_sheet  # noqa: E402

        write_caption_to_sheet(args.task_id, caption)
        print(f"Sheet caption updated: {args.task_id}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
