#!/usr/bin/env python3
"""Transcribe video-script-mau MP4s, analyze style, export TTS-polished .txt to script-mau/."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gcp_adc import adc_user_credentials_context, get_access_token, load_dotenv, resolve_project  # noqa: E402

VIDEO_DIR = REPO_ROOT / "video-script-mau"
AUDIO_DIR = VIDEO_DIR / "_audio"
OUT_DIR = REPO_ROOT / "script-mau"
ANALYSIS_PATH = VIDEO_DIR / "_analysis.json"
MANIFEST_PATH = VIDEO_DIR / "_manifest.json"

PROMPT = """Nghe audio video TikTok tâm sự tiếng Việt.

1) Phiên âm sát lời nói (transcript_raw).
2) Phân tích: theme (tiếng Việt ngắn), hook_style, tone, structure (hook/body/twist/close), duration_estimate_sec.
3) Viết script_tts: cùng nội dung nhưng chỉnh cho Gemini TTS:
   - Thêm … hoặc ... ở chỗ ngập ngừng, suy nghĩ
   - Dấu phẩy, gạch ngang, xuống dòng tạo nhịp cảm xúc
   - Giữ văn nói tự nhiên TikTok, không emoji/hashtag
4) suggested_filename: tên file mẫu dạng mau-xxx.txt (chữ thường, không dấu, gạch ngang)

Trả về JSON:
{
  "transcript_raw": "...",
  "script_tts": "...",
  "theme": "...",
  "hook_style": "...",
  "tone": "...",
  "structure": "...",
  "duration_estimate_sec": 0,
  "suggested_filename": "mau-....txt"
}
"""


def slugify(name: str) -> str:
    name = name.lower().strip()
    name = re.sub(r"[^a-z0-9]+", "-", name)
    return name.strip("-") or "mau-video"


def process_audio(
    audio_path: Path,
    *,
    client,
    types,
    model: str,
) -> dict:
    from google.genai import types as genai_types

    data = audio_path.read_bytes()
    response = client.models.generate_content(
        model=model,
        contents=[
            genai_types.Part.from_bytes(data=data, mime_type="audio/mpeg"),
            PROMPT,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.25,
        ),
    )
    text = response.candidates[0].content.parts[0].text
    return json.loads(text)


def main() -> int:
    import os

    load_dotenv()
    model = os.environ.get("GEMINI_SCRIPT_MODEL", "gemini-2.5-flash").strip()
    audios = sorted(AUDIO_DIR.glob("*.mp3"))
    if not audios:
        print(f"No MP3 in {AUDIO_DIR}. Run ffmpeg extract first.", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    with adc_user_credentials_context():
        token = get_access_token()
        project = resolve_project(None, access_token=token)
        location = os.environ.get("GEMINI_SCRIPT_LOCATION", "us-central1").strip()
        os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
        os.environ["GOOGLE_CLOUD_PROJECT"] = project
        os.environ["GOOGLE_CLOUD_LOCATION"] = location
        from google import genai
        from google.genai import types

        client = genai.Client(vertexai=True, project=project, location=location)

        for i, audio in enumerate(audios, 1):
            vid_id = audio.stem
            print(f"[{i}/{len(audios)}] {vid_id} …", flush=True)
            try:
                parsed = process_audio(audio, client=client, types=types, model=model)
            except Exception as exc:
                print(f"  FAILED: {exc}", file=sys.stderr)
                results.append({"source_id": vid_id, "error": str(exc)})
                continue

            fname = parsed.get("suggested_filename") or f"mau-{vid_id[:8]}.txt"
            if not fname.endswith(".txt"):
                fname += ".txt"
            fname = slugify(fname.replace(".txt", "")) + ".txt"
            # avoid overwrite
            out_path = OUT_DIR / fname
            n = 2
            while out_path.exists() and out_path.read_text(encoding="utf-8").strip() != (
                parsed.get("script_tts") or ""
            ).strip():
                stem = fname[:-4]
                out_path = OUT_DIR / f"{stem}-{n}.txt"
                n += 1

            script_tts = (parsed.get("script_tts") or "").strip()
            out_path.write_text(script_tts + "\n", encoding="utf-8")

            entry = {
                "source_id": vid_id,
                "source_mp4": f"{vid_id}.mp4",
                "output_file": str(out_path.relative_to(REPO_ROOT)),
                **{k: parsed.get(k) for k in (
                    "theme",
                    "hook_style",
                    "tone",
                    "structure",
                    "duration_estimate_sec",
                    "transcript_raw",
                )},
            }
            results.append(entry)
            print(f"  → {out_path.name} ({entry.get('theme', '?')})")

    ANALYSIS_PATH.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    MANIFEST_PATH.write_text(
        json.dumps(
            {"count": len(results), "outputs": [r.get("output_file") for r in results if r.get("output_file")]},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"\nWrote {ANALYSIS_PATH} ({len(results)} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
