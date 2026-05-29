#!/usr/bin/env python3
"""
Prompt → PNG via Vertex AI Gemini image models (google-genai SDK + ADC).

Uses Application Default Credentials (gcloud auth application-default login).
Do not use GEMINI_API_KEY here — that targets AI Studio, not Vertex.
Do not use Vertex Imagen — this script is the only image path for the story pipeline.

Setup:
  gcloud auth application-default login
  bash scripts/setup_venv.sh

Usage:
  .venv/bin/python scripts/vertex_gemini_image_generate.py \\
    "Vietnamese children's book scene, warm colors, no text" -o out.png

  .venv/bin/python scripts/vertex_gemini_image_generate.py \\
    "Keep faces from references. Scene: two heroes in a forest, 16:9" \\
    --reference characters/a.png --reference characters/b.png \\
    -o scenes/scene_01.png --aspect-ratio 16:9 --image-size 1K
"""

from __future__ import annotations

import argparse
import mimetypes
import os
import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from gcp_adc import (  # noqa: E402
    adc_user_credentials_context,
    get_access_token,
    load_dotenv,
    resolve_project,
)

DEFAULT_MODEL = "gemini-3.1-flash-image-preview"
DEFAULT_LOCATION = "global"
ROOT = os.path.dirname(SCRIPT_DIR)
DEFAULT_OUT_DIR = os.path.join(ROOT, "output", "_gen_test")

ASPECT_RATIOS = (
    "1:1",
    "1:4",
    "1:8",
    "2:3",
    "3:2",
    "3:4",
    "4:1",
    "4:3",
    "4:5",
    "5:4",
    "8:1",
    "9:16",
    "16:9",
    "21:9",
)
IMAGE_SIZES = ("512", "1K", "2K", "4K")


def resolve_model(explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    load_dotenv()
    for key in ("GEMINI_IMAGE_MODEL", "VERTEX_GEMINI_IMAGE_MODEL"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    return DEFAULT_MODEL


def resolve_image_size(explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    load_dotenv()
    val = os.environ.get("GEMINI_IMAGE_SIZE", "").strip()
    return val if val in IMAGE_SIZES else "1K"


def resolve_location(explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    load_dotenv()
    for key in ("GEMINI_IMAGE_LOCATION", "VERTEX_GEMINI_IMAGE_LOCATION"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    return DEFAULT_LOCATION


def default_output_path() -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(DEFAULT_OUT_DIR, f"gemini_{stamp}.png")


def _mime_type(path: str) -> str:
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "image/png"


def _configure_vertex_env(*, project: str, location: str) -> None:
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "true"
    os.environ["GOOGLE_CLOUD_PROJECT"] = project
    os.environ["GOOGLE_CLOUD_LOCATION"] = location


def _reference_part(path: str):
    from google.genai import types

    data = Path(path).read_bytes()
    return types.Part.from_bytes(data=data, mime_type=_mime_type(path))


def generate_png(
    *,
    prompt: str,
    project: str,
    location: str,
    model: str,
    aspect_ratio: str = "16:9",
    image_size: str = "1K",
    reference_paths: list[str] | None = None,
    image_only: bool = False,
    thinking_level: str | None = None,
) -> bytes:
    with adc_user_credentials_context():
        return _generate_png_impl(
            prompt=prompt,
            project=project,
            location=location,
            model=model,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            reference_paths=reference_paths,
            image_only=image_only,
            thinking_level=thinking_level,
        )


def _generate_png_impl(
    *,
    prompt: str,
    project: str,
    location: str,
    model: str,
    aspect_ratio: str = "16:9",
    image_size: str = "1K",
    reference_paths: list[str] | None = None,
    image_only: bool = False,
    thinking_level: str | None = None,
) -> bytes:
    from google import genai
    from google.genai import types

    _configure_vertex_env(project=project, location=location)
    client = genai.Client(vertexai=True, project=project, location=location)

    contents: list = [prompt]
    for ref_path in reference_paths or []:
        if not os.path.isfile(ref_path):
            raise FileNotFoundError(f"Reference not found: {ref_path}")
        contents.append(_reference_part(ref_path))

    modalities = ["IMAGE"] if image_only else ["TEXT", "IMAGE"]
    config_kwargs: dict = {
        "response_modalities": modalities,
        "image_config": types.ImageConfig(
            aspect_ratio=aspect_ratio,
            image_size=image_size,
        ),
    }
    if thinking_level:
        level = {"minimal": "MINIMAL", "high": "HIGH"}[thinking_level.lower()]
        config_kwargs["thinking_config"] = types.ThinkingConfig(
            thinking_level=level,
        )

    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(**config_kwargs),
    )

    candidates = response.candidates or []
    if not candidates or not candidates[0].content:
        raise RuntimeError("No candidates in Gemini image response")

    for part in candidates[0].content.parts or []:
        if getattr(part, "thought", False):
            continue
        inline = part.inline_data
        if inline and inline.data:
            return inline.data

    raise RuntimeError("Response has no image bytes (check safety block or prompt)")


def _retryable_error(err: BaseException) -> bool:
    msg = str(err).upper()
    return any(code in msg for code in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE"))


def generate_png_resilient(**kwargs) -> bytes:
    max_attempts = int(os.environ.get("GEMINI_IMAGE_MAX_RETRIES", "4"))
    base_delay = float(os.environ.get("GEMINI_IMAGE_RETRY_DELAY", "20"))
    last_err: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return generate_png(**kwargs)
        except Exception as err:
            last_err = err
            if attempt >= max_attempts or not _retryable_error(err):
                raise
            wait = base_delay * attempt
            print(
                f"  retry {attempt}/{max_attempts - 1} after {wait:.0f}s "
                f"({err})",
                file=sys.stderr,
            )
            time.sleep(wait)
    raise last_err or RuntimeError("generate_png_resilient failed")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prompt in → PNG out (Vertex Gemini image + ADC).",
    )
    parser.add_argument("prompt", help="Image prompt (English works best)")
    parser.add_argument("-o", "--output", default=None, help="Output PNG path")
    parser.add_argument(
        "--reference",
        action="append",
        default=[],
        metavar="IMAGE",
        help="Reference image(s) for character/object consistency (repeatable)",
    )
    adv = parser.add_argument_group("optional overrides")
    adv.add_argument("--project", default=None)
    adv.add_argument("--location", default=None, help=f"Default: {DEFAULT_LOCATION}")
    adv.add_argument("--model", default=None, help=f"Default: {DEFAULT_MODEL}")
    adv.add_argument(
        "--aspect-ratio",
        default="16:9",
        choices=ASPECT_RATIOS,
    )
    adv.add_argument(
        "--image-size",
        default=None,
        choices=IMAGE_SIZES,
        help="Default 1K or GEMINI_IMAGE_SIZE in .env (enough for Full HD 1920x1080 video)",
    )
    adv.add_argument(
        "--image-only",
        action="store_true",
        help="Request IMAGE modality only (smaller response; may fail on some prompts)",
    )
    adv.add_argument(
        "--thinking-level",
        choices=["minimal", "high"],
        default=None,
        help="Gemini 3.1 Flash Image thinking level (default: model default)",
    )
    args = parser.parse_args()

    load_dotenv()
    with adc_user_credentials_context():
        token = get_access_token()
        project = resolve_project(args.project, access_token=token)
        location = resolve_location(args.location)
        model = resolve_model(args.model)
        image_size = resolve_image_size(args.image_size)
        out = args.output or default_output_path()
        refs = list(args.reference or [])

        print(f"prompt → {out}")
        print(f"  project={project} location={location} model={model}")
        print(f"  aspect_ratio={args.aspect_ratio} image_size={image_size}")
        if refs:
            print(f"  references={len(refs)}")

        png = generate_png_resilient(
            prompt=args.prompt,
            project=project,
            location=location,
            model=model,
            aspect_ratio=args.aspect_ratio,
            image_size=image_size,
            reference_paths=refs,
            image_only=args.image_only,
            thinking_level=args.thinking_level,
        )
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "wb") as f:
        f.write(png)
    print(f"Done ({len(png)} bytes)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
