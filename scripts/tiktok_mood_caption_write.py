#!/usr/bin/env python3
"""
Ghi caption TikTok cho post ảnh tâm trạng.

Tạm thời: caption cố định #viral (Gemini vision tắt — xem block comment bên dưới).

Usage:
  .venv/bin/python scripts/tiktok_mood_caption_write.py --task-id task-020

  .venv/bin/python scripts/tiktok_mood_caption_write.py \\
    --image projects/task-020/mood-images/variant_01.png \\
    --task-id task-020 --no-sheet
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

# Tạm thời: mọi post mood image dùng caption cố định
DEFAULT_MOOD_CAPTION = "#viral"

# --- Gemini vision caption (tạm comment — bật lại khi cần gen caption theo ảnh) ---
#
# import mimetypes
# import os
# import time
#
# from gcp_adc import adc_user_credentials_context, get_access_token, load_dotenv, resolve_project
# from gemini_script_write import (
#     _configure_vertex_env,
#     _extract_text,
#     _parse_json_loose,
#     resolve_location,
#     resolve_model,
# )
#
#
# def build_mood_caption_prompt(*, topic: str = "") -> str:
#     topic_block = f"\nCHỦ ĐỀ / BỐI CẢNH TASK:\n{topic.strip()}\n" if topic.strip() else ""
#     return f"""Bạn viết **một** caption TikTok tiếng Việt cho post **ảnh tâm trạng** (ảnh dọc có text overlay).
#
# Đọc kỹ text trên ảnh đính kèm.{topic_block}
# YÊU CẦU CAPTION:
# - Ngắn, tự nhiên (1–3 câu), vibe status đêm khuya / tâm sự buồn nhẹ / healing / đơn phương.
# - Khớp cảm xúc text trên ảnh; có thể paraphrase nhẹ hoặc bổ sung cảm xúc — **không** copy nguyên khối text dài trên ảnh.
# - Emoji tối thiểu (0–1 nếu cần).
# - **Cuối caption bắt buộc có hashtag** (4–8 cái, chọn phù hợp): #tamsu #tinhyeu #yeuthuong #tamtrang #quote #chiatay #xuhuong #fyp #viral
# - Không @user, không link.
#
# Trả về JSON (chỉ JSON, không giải thích):
# {{ "caption": "caption hoàn chỉnh gồm nội dung + hashtag" }}
# """
#
#
# def _mime_type(path: Path) -> str:
#     guessed, _ = mimetypes.guess_type(str(path))
#     return guessed or "image/png"
#
#
# def _retryable(err: BaseException) -> bool:
#     msg = str(err).upper()
#     return any(x in msg for x in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE"))
#
#
# def gemini_caption_from_image(
#     *,
#     image_path: Path,
#     topic: str = "",
#     project: str,
#     location: str,
#     model: str,
# ) -> str:
#     from google import genai
#     from google.genai import types
#
#     if not image_path.is_file():
#         raise FileNotFoundError(f"Image not found: {image_path}")
#
#     prompt = build_mood_caption_prompt(topic=topic)
#     image_part = types.Part.from_bytes(
#         data=image_path.read_bytes(),
#         mime_type=_mime_type(image_path),
#     )
#
#     max_attempts = int(os.environ.get("GEMINI_SCRIPT_MAX_RETRIES", "4"))
#     base_delay = float(os.environ.get("GEMINI_SCRIPT_RETRY_DELAY", "15"))
#     last: BaseException | None = None
#
#     for attempt in range(1, max_attempts + 1):
#         try:
#             _configure_vertex_env(project=project, location=location)
#             client = genai.Client(vertexai=True, project=project, location=location)
#             response = client.models.generate_content(
#                 model=model,
#                 contents=[prompt, image_part],
#                 config=types.GenerateContentConfig(
#                     temperature=0.85,
#                     response_mime_type="application/json",
#                 ),
#             )
#             raw = _extract_text(response)
#             data = _parse_json_loose(raw)
#             caption = (data.get("caption") or "").strip()
#             if not caption:
#                 raise RuntimeError("Empty caption from Gemini")
#             return caption
#         except Exception as err:
#             last = err
#             if attempt >= max_attempts or not _retryable(err):
#                 raise
#             wait = base_delay * attempt
#             print(f"  retry {attempt} after {wait:.0f}s ({err})", file=sys.stderr)
#             time.sleep(wait)
#     raise last or RuntimeError("gemini_caption_from_image failed")


def write_caption_artifact(out_dir: Path | None, caption: str) -> Path | None:
    if not out_dir:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "caption.txt"
    path.write_text(caption + "\n", encoding="utf-8")
    return path


def generate_and_write_caption(
    *,
    task_id: str | None,
    out_dir: Path | None = None,
    write_sheet: bool = True,
    caption: str | None = None,
) -> str:
    text = (caption or DEFAULT_MOOD_CAPTION).strip()

    artifact = write_caption_artifact(out_dir, text)
    if artifact:
        print(f"Wrote {artifact}")

    print(f"\n--- caption ---\n{text}\n")

    if task_id and write_sheet:
        from sheets_subprocess import write_caption as write_caption_to_sheet  # noqa: E402

        write_caption_to_sheet(task_id, text)
        print(f"Sheet caption updated: {task_id}")

    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Write TikTok caption for mood image post")
    parser.add_argument(
        "--image",
        default=None,
        help="(Tùy chọn) ảnh variant — hiện không dùng khi caption cố định #viral",
    )
    parser.add_argument("--task-id", default=None, help="Ghi cột caption trên sheet")
    parser.add_argument("--topic", default="", help="(Tạm không dùng)")
    parser.add_argument("-o", "--output", help="Lưu caption.txt (mặc định: cùng thư mục ảnh hoặc projects/<task>/mood-images)")
    parser.add_argument("--no-sheet", action="store_true")
    args = parser.parse_args()

    if args.task_id:
        out_dir = REPO_ROOT / "projects" / args.task_id / "mood-images"
    elif args.image:
        out_dir = Path(args.image).expanduser().resolve().parent
    else:
        out_dir = REPO_ROOT / "output"

    out_file = Path(args.output).expanduser().resolve() if args.output else None
    if out_file:
        out_dir = out_file.parent

    caption = generate_and_write_caption(
        task_id=args.task_id,
        out_dir=out_dir,
        write_sheet=bool(args.task_id) and not args.no_sheet,
    )

    if out_file:
        out_file.write_text(caption + "\n", encoding="utf-8")
        print(f"Wrote {out_file}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
