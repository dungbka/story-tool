#!/usr/bin/env python3
"""
Tạo 4 ảnh tâm trạng TikTok dọc 3:2 từ ảnh mẫu viral (Vertex Gemini Image + reference).

Chọn ngẫu nhiên 1 ảnh trong assets/tiktok-mood-refs/ (hoặc --reference), gen 4 biến thể,
lưu projects/<task_id>/mood-images/, tạo caption + hashtag → cột caption,
tùy chọn ghi sheet Status = IMAGE_REVIEW_WATTING.

Usage:
  .venv/bin/python scripts/tiktok_mood_image_generate.py --task-id task-020

  .venv/bin/python scripts/tiktok_mood_image_generate.py \\
    --reference assets/tiktok-mood-refs/sample.jpg \\
    -o tasks/demo/mood-images

  .venv/bin/python scripts/tiktok_mood_image_generate.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sys
import time
from datetime import datetime, timezone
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
from vertex_gemini_image_generate import (  # noqa: E402
    generate_png_resilient,
    resolve_image_size,
    resolve_location,
    resolve_model,
)

REFS_DIR = REPO_ROOT / "assets" / "tiktok-mood-refs"
REF_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}

# Ảnh dọc 3:2 (cao:ngang = 3:2) → Gemini Image API dùng width:height = 2:3
ASPECT_RATIO = "2:3"

DEFAULT_PROMPT = (
    "Tạo ảnh phong cách tương tự, nhưng cảnh vật khác đi, tỷ lệ 3:2 dọc dùng cho post ảnh tâm sự trên tiktok, "
    "hãy giữ nguyên text nội dung. Hãy xoá text @user... đi.\n"
    "Hãy giữ đúng bầu không khí của ảnh gốc.\n"
    "Cố gắng giữ font chữ, cỡ chữ và vị trí text như ảnh gốc."
)

VARIATION_HINTS = (
    "Phiên bản 1/4: đổi bối cảnh hoàn toàn so với ảnh gốc (ví dụ đường phố đêm mưa).",
    "Phiên bản 2/4: đổi bối cảnh khác (ví dụ bãi biển hoàng hôn hoặc cửa sổ nhìn ra thành phố).",
    "Phiên bản 3/4: đổi bối cảnh khác (ví dụ quán cà phê ấm hoặc cầu thang chung cư).",
    "Phiên bản 4/4: đổi bối cảnh khác (ví dụ đồi cỏ, tàu điện ngầm, hoặc ban công nhìn mưa).",
)


def list_reference_images(refs_dir: Path) -> list[Path]:
    if not refs_dir.is_dir():
        raise FileNotFoundError(f"Reference folder not found: {refs_dir}")
    refs = sorted(
        p for p in refs_dir.iterdir()
        if p.is_file() and p.suffix.lower() in REF_EXTENSIONS and not p.name.startswith(".")
    )
    if not refs:
        raise RuntimeError(
            f"No reference images in {refs_dir}. "
            "Add viral TikTok mood images (.jpg/.png/.webp) — see assets/tiktok-mood-refs/README.md."
        )
    return refs


def pick_reference(refs_dir: Path, explicit: str | None, seed: int | None) -> Path:
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"Reference not found: {path}")
        return path.resolve()
    refs = list_reference_images(refs_dir)
    rng = random.Random(seed)
    return rng.choice(refs).resolve()


def resolve_output_dir(task_id: str | None, output: str | None) -> Path:
    if output:
        return Path(output).expanduser().resolve()
    if task_id:
        return (REPO_ROOT / "projects" / task_id / "mood-images").resolve()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return (REPO_ROOT / "output" / f"mood-images_{stamp}").resolve()


def build_prompt(base: str, variation_hint: str) -> str:
    return f"{base.strip()}\n\n{variation_hint}"


def generate_variants(
    *,
    ref_path: Path,
    out_dir: Path,
    prompt: str,
    count: int,
    project: str,
    location: str,
    model: str,
    image_size: str,
    delay: float,
) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ref_copy = out_dir / f"reference{ref_path.suffix.lower()}"
    if not ref_copy.is_file():
        shutil.copy2(ref_path, ref_copy)

    variants: list[dict] = []
    for i in range(count):
        hint = VARIATION_HINTS[i] if i < len(VARIATION_HINTS) else f"Phiên bản {i + 1}/{count}: bối cảnh khác các bản trước."
        full_prompt = build_prompt(prompt, hint)
        out_path = out_dir / f"variant_{i + 1:02d}.png"
        print(f"\n[{i + 1}/{count}] → {out_path.name}")
        print(f"  hint: {hint[:80]}...")
        png = generate_png_resilient(
            prompt=full_prompt,
            project=project,
            location=location,
            model=model,
            aspect_ratio=ASPECT_RATIO,
            image_size=image_size,
            reference_paths=[str(ref_path)],
        )
        out_path.write_bytes(png)
        variants.append(
            {
                "index": i + 1,
                "file": out_path.name,
                "path": str(out_path.relative_to(REPO_ROOT)),
                "variation_hint": hint,
            }
        )
        if delay > 0 and i + 1 < count:
            time.sleep(delay)
    return variants


def _relative_to_repo(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def write_manifest(
    *,
    out_dir: Path,
    ref_path: Path,
    ref_copy: Path,
    prompt: str,
    variants: list[dict],
    task_id: str | None,
    model: str,
    image_size: str,
    caption: str | None = None,
) -> Path:
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task_id": task_id,
        "reference_source": _relative_to_repo(ref_path),
        "reference_copy": ref_copy.name,
        "prompt": prompt,
        "aspect_ratio": ASPECT_RATIO,
        "aspect_ratio_label": "3:2 dọc",
        "model": model,
        "image_size": image_size,
        "variants": variants,
    }
    if caption:
        manifest["caption"] = caption
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def update_sheet_status(task_id: str, status: str = "IMAGE_REVIEW_WATTING") -> None:
    from sheets_subprocess import set_status  # noqa: E402

    set_status(task_id, status)
    print(f"\nSheet updated: {task_id} → {status}")


def generate_caption_for_task(
    *,
    task_id: str,
    out_dir: Path,
) -> str:
    from tiktok_mood_caption_write import generate_and_write_caption  # noqa: E402

    return generate_and_write_caption(
        task_id=task_id,
        out_dir=out_dir,
        write_sheet=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate 4 TikTok mood image variants (Gemini Image + ref)")
    parser.add_argument("--task-id", default=None, help="Lưu projects/<task_id>/mood-images/ và cập nhật sheet")
    parser.add_argument(
        "--reference",
        default=None,
        help="Ảnh mẫu cụ thể (mặc định: chọn ngẫu nhiên trong assets/tiktok-mood-refs/)",
    )
    parser.add_argument(
        "--refs-dir",
        default=str(REFS_DIR),
        help=f"Thư mục ảnh mẫu viral (default: {REFS_DIR})",
    )
    parser.add_argument("-o", "--output", default=None, help="Thư mục output (override projects/<task_id>/...)")
    parser.add_argument("--count", type=int, default=4, help="Số biến thể (default: 4)")
    parser.add_argument(
        "--prompt",
        default=DEFAULT_PROMPT,
        help="Prompt gửi Gemini (mặc định: prompt chuẩn skill tiktok-mood-image)",
    )
    parser.add_argument("--seed", type=int, default=None, help="Seed chọn ảnh mẫu ngẫu nhiên")
    parser.add_argument("--model", default=None)
    parser.add_argument("--project", default=None)
    parser.add_argument("--location", default=None)
    parser.add_argument("--image-size", default=None, choices=("512", "1K", "2K", "4K"))
    parser.add_argument("--delay", type=float, default=2.0, help="Giây chờ giữa các lần gọi API")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ liệt kê ảnh mẫu, không gọi API")
    parser.add_argument("--no-sheet", action="store_true", help="Không cập nhật Google Sheet")
    parser.add_argument("--no-caption", action="store_true", help="Không ghi caption lên sheet")
    args = parser.parse_args()

    refs_dir = Path(args.refs_dir).expanduser().resolve()
    ref_path = pick_reference(refs_dir, args.reference, args.seed)
    out_dir = resolve_output_dir(args.task_id, args.output)

    print(f"Reference: {ref_path}")
    print(f"Output:    {out_dir}")

    if args.dry_run:
        all_refs = list_reference_images(refs_dir)
        print(json.dumps({
            "picked": ref_path.name,
            "refs_dir": str(refs_dir),
            "available": [p.name for p in all_refs],
            "output_dir": str(out_dir),
            "count": args.count,
        }, indent=2, ensure_ascii=False))
        return 0

    load_dotenv()
    model = resolve_model(args.model)
    image_size = resolve_image_size(args.image_size)

    with adc_user_credentials_context():
        token = get_access_token()
        project = resolve_project(args.project, access_token=token)
        location = resolve_location(args.location)
        print(f"model={model} project={project} location={location} image_size={image_size}")

        variants = generate_variants(
            ref_path=ref_path,
            out_dir=out_dir,
            prompt=args.prompt,
            count=max(1, args.count),
            project=project,
            location=location,
            model=model,
            image_size=image_size,
            delay=args.delay,
        )

    ref_copy = out_dir / f"reference{ref_path.suffix.lower()}"
    caption_text: str | None = None

    if args.task_id and not args.no_sheet and not args.no_caption:
        print("\nGhi caption cố định #viral...")
        caption_text = generate_caption_for_task(
            task_id=args.task_id,
            out_dir=out_dir,
        )

    manifest_path = write_manifest(
        out_dir=out_dir,
        ref_path=ref_path,
        ref_copy=ref_copy,
        prompt=args.prompt,
        variants=variants,
        task_id=args.task_id,
        model=model,
        image_size=image_size,
        caption=caption_text,
    )
    print(f"\nWrote manifest: {manifest_path}")

    if args.task_id and not args.no_sheet:
        update_sheet_status(args.task_id)

    print(f"\nDone. {len(variants)} variant(s) in {out_dir}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
