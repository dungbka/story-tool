#!/usr/bin/env python3
"""
Tạo 3 kịch bản TikTok/tâm sự từ chủ đề + script mẫu (Vertex Gemini + ADC).

Bước 1: Gemini chọn 3 mẫu phù hợp và viết 3 bản mới (JSON).
Bước 2: Gemini thêm pause/hesitation cho TTS (…, dấu câu).
Tùy chọn: ghi script1–3 lên sheet và Status = SCRIPT_REVIEW_WAITING.

Usage:
  .venv/bin/python scripts/gemini_script_write.py \\
    --topic "Người yêu cũ nhắn sau 3 năm im lặng" \\
    --dry-run -o tasks/demo/scripts.json

  .venv/bin/python scripts/gemini_script_write.py --task-id task-010 --topic "..."
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gcp_adc import (  # noqa: E402
    adc_user_credentials_context,
    get_access_token,
    load_dotenv,
    resolve_project,
)

DEFAULT_MODEL = "gemini-2.5-flash"
DEFAULT_LOCATION = "us-central1"
SAMPLES_DIR = REPO_ROOT / "script-mau"

GENERATE_SCHEMA = """
{
  "topic": "string",
  "variants": [
    {
      "sample_file": "filename from catalog",
      "sample_reason": "why this sample fits the topic",
      "script": "full Vietnamese script, plain text, no markdown"
    }
  ]
}
""".strip()


def resolve_model(explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    load_dotenv()
    for key in ("GEMINI_SCRIPT_MODEL", "VERTEX_GEMINI_SCRIPT_MODEL"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    return DEFAULT_MODEL


def resolve_location(explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    load_dotenv()
    val = os.environ.get("GEMINI_SCRIPT_LOCATION", "").strip()
    return val or DEFAULT_LOCATION


def load_sample_scripts(samples_dir: Path) -> list[dict[str, str]]:
    if not samples_dir.is_dir():
        raise FileNotFoundError(f"Sample folder not found: {samples_dir}")
    samples: list[dict[str, str]] = []
    for path in sorted(samples_dir.glob("*.txt")):
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        samples.append({"file": path.name, "content": text})
    if not samples:
        raise RuntimeError(
            f"No .txt samples in {samples_dir}. Add scripts per script-mau/README.md."
        )
    return samples


def _configure_vertex_env(*, project: str, location: str) -> None:
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
    os.environ["GOOGLE_CLOUD_PROJECT"] = project
    os.environ["GOOGLE_CLOUD_LOCATION"] = location


def _extract_text(response) -> str:
    candidates = response.candidates or []
    if not candidates or not candidates[0].content:
        raise RuntimeError("Empty Gemini response (no candidates)")
    parts = candidates[0].content.parts or []
    chunks: list[str] = []
    for part in parts:
        if getattr(part, "thought", False):
            continue
        text = getattr(part, "text", None)
        if text:
            chunks.append(text)
    body = "".join(chunks).strip()
    if not body:
        raise RuntimeError("Gemini response has no text")
    return body


def _parse_json_loose(raw: str) -> dict:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    return json.loads(text)


def gemini_generate(
    *,
    prompt: str,
    project: str,
    location: str,
    model: str,
    json_mode: bool = True,
) -> str:
    with adc_user_credentials_context():
        return _gemini_generate_impl(
            prompt=prompt,
            project=project,
            location=location,
            model=model,
            json_mode=json_mode,
        )


def _gemini_generate_impl(
    *,
    prompt: str,
    project: str,
    location: str,
    model: str,
    json_mode: bool = True,
) -> str:
    from google import genai
    from google.genai import types

    _configure_vertex_env(project=project, location=location)
    client = genai.Client(vertexai=True, project=project, location=location)
    config_kwargs: dict = {"temperature": 0.9}
    if json_mode:
        config_kwargs["response_mime_type"] = "application/json"
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(**config_kwargs),
    )
    return _extract_text(response)


def _retryable(err: BaseException) -> bool:
    msg = str(err).upper()
    return any(x in msg for x in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE"))


def gemini_generate_resilient(**kwargs) -> str:
    max_attempts = int(os.environ.get("GEMINI_SCRIPT_MAX_RETRIES", "4"))
    base_delay = float(os.environ.get("GEMINI_SCRIPT_RETRY_DELAY", "15"))
    last: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return gemini_generate(**kwargs)
        except Exception as err:
            last = err
            if attempt >= max_attempts or not _retryable(err):
                raise
            wait = base_delay * attempt
            print(f"  retry {attempt} after {wait:.0f}s ({err})", file=sys.stderr)
            time.sleep(wait)
    raise last or RuntimeError("gemini_generate_resilient failed")


def build_generate_prompt(topic: str, samples: list[dict[str, str]]) -> str:
    catalog_lines = []
    for i, s in enumerate(samples, 1):
        catalog_lines.append(
            f"### Mẫu {i}: {s['file']}\n{s['content']}\n"
        )
    catalog = "\n".join(catalog_lines)
    return f"""Bạn là biên kịch video TikTok tiếng Việt (thể loại tâm sự, kể chuyện ngắn).

CHỦ ĐỀ CẦN VIẾT:
{topic.strip()}

DANH SÁCH KỊCH BẢN MẪU (học văn phong, không copy nguyên văn):
{catalog}

YÊU CẦU:
1. Chọn đúng 3 mẫu KHÁC NHAU phù hợp nhất với chủ đề (mỗi variant gắn một sample_file).
2. Viết 3 kịch bản MỚI, khác nhau về góc kể và chi tiết, nhưng cùng chủ đề.
3. Văn phong: gần gũi, ít văn AI, câu ngắn, hook mạnh ở đầu, phù hợp voice-over TikTok (~45–90 giây đọc).
4. Không emoji, không hashtag, không markdown trong script.
5. Trả về JSON đúng schema (chỉ JSON, không giải thích thêm):

{GENERATE_SCHEMA}
"""


def build_polish_prompt(variants: list[dict]) -> str:
    payload = json.dumps({"variants": variants}, ensure_ascii=False, indent=2)
    return f"""Bạn là editor lời thoại cho TTS tiếng Việt (Gemini voice).

Dưới đây là 3 kịch bản (field script). Hãy chỉnh từng script:
- Thêm pause tự nhiên: dấu … hoặc ... ở chỗ ngập ngừng, suy nghĩ.
- Dùng dấu phẩy, gạch ngang, xuống dòng để tạo nhịp cảm xúc khi đọc.
- Giữ nguyên nội dung và ý; không thêm emoji/hashtag.
- Vẫn tiếng Việt, văn nói TikTok/tâm sự.

INPUT:
{payload}

Trả về JSON:
{{
  "variants": [
    {{
      "sample_file": "giữ nguyên từ input",
      "sample_reason": "giữ nguyên hoặc rút gọn",
      "script": "bản đã polish cho TTS"
    }}
  ]
}}
"""


def generate_scripts(
    topic: str,
    samples: list[dict[str, str]],
    *,
    project: str,
    location: str,
    model: str,
) -> dict:
    raw = gemini_generate_resilient(
        prompt=build_generate_prompt(topic, samples),
        project=project,
        location=location,
        model=model,
        json_mode=True,
    )
    draft = _parse_json_loose(raw)
    variants = draft.get("variants") or []
    if len(variants) < 3:
        raise RuntimeError(f"Expected 3 variants, got {len(variants)}")
    polish_raw = gemini_generate_resilient(
        prompt=build_polish_prompt(variants[:3]),
        project=project,
        location=location,
        model=model,
        json_mode=True,
    )
    polished = _parse_json_loose(polish_raw)
    final_variants = polished.get("variants") or variants[:3]
    scripts = [(v.get("script") or "").strip() for v in final_variants[:3]]
    if not all(scripts):
        raise RuntimeError("One or more polished scripts are empty")
    return {
        "topic": topic.strip(),
        "model": model,
        "location": location,
        "variants": final_variants[:3],
        "scripts": scripts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate 3 TikTok scripts via Vertex Gemini")
    parser.add_argument("--topic", required=True, help="Chủ đề / đề bài kịch bản")
    parser.add_argument(
        "--task-id",
        default=None,
        help="Ghi script1–3 lên sheet cho task_id (cột AI task)",
    )
    parser.add_argument(
        "--samples-dir",
        default=str(SAMPLES_DIR),
        help=f"Folder script mẫu (default: {SAMPLES_DIR})",
    )
    parser.add_argument("-o", "--output", help="Save full JSON result to path")
    parser.add_argument("--model", default=None)
    parser.add_argument("--project", default=None)
    parser.add_argument("--location", default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip Gemini API and sheet write (validate samples only)",
    )
    parser.add_argument(
        "--no-sheet",
        action="store_true",
        help="Do not update Google Sheet even if --task-id is set",
    )
    args = parser.parse_args()

    samples = load_sample_scripts(Path(args.samples_dir))
    print(f"Loaded {len(samples)} sample(s) from {args.samples_dir}")

    if args.dry_run:
        print(json.dumps({"topic": args.topic, "sample_files": [s["file"] for s in samples]}, indent=2))
        return 0

    load_dotenv()
    model = resolve_model(args.model)
    with adc_user_credentials_context():
        token = get_access_token()
        project = resolve_project(args.project, access_token=token)
        location = resolve_location(args.location)
        print(f"model={model} project={project} location={location}")
        result = generate_scripts(
            args.topic,
            samples,
            project=project,
            location=location,
            model=model,
        )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {out_path}")

    for i, script in enumerate(result["scripts"], 1):
        print(f"\n--- script{i} ({len(script)} chars) ---\n{script[:400]}{'...' if len(script) > 400 else ''}")

    if args.task_id and not args.no_sheet:
        from sheets_client import write_scripts_to_sheet  # noqa: E402

        write_scripts_to_sheet(args.task_id, result["scripts"])
        print(f"\nSheet updated: {args.task_id} → SCRIPT_REVIEW_WAITING")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
