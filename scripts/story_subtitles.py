"""
ASS subtitles for story/podcast MP4 (transparent background, white text).

Used by story_render_mp4.py when timeline scenes include subtitle text.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SUBTITLE_CONFIG: dict[str, Any] = {
    "enabled": True,
    "font_file": "assets/fonts/TikTokSans-Regular.ttf",
    "font_name": "TikTok Sans",
    "font_size": 38,
    "color": "#FFFFFF",
    "outline_width": 2,
    "outline_color": "#000000",
    "shadow": 0,
    "position": "center_lower",
    "margin_v_ratio": 0.40,
    "margin_h": 72,
    "max_chars_per_line": 34,
    "one_sentence_per_cue": True,
}

# Podcast tâm sự 9:16 — burn-in lớn hơn, một câu mỗi lần hiện
PODCAST_SUBTITLE_DEFAULTS: dict[str, Any] = {
    "font_size": 65,
    "max_chars_per_line": 26,
    "max_lines": 4,
    "one_sentence_per_cue": True,
}

_STRAY_BACKSLASH = re.compile(r"\\+")
_DASH_CLAUSE = re.compile(r"\s*[–—]\s*")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])(?:\s+|$)")

FONT_FALLBACKS = (
    "assets/fonts/TikTokSans-Regular.ttf",
    "assets/fonts/Inter-Regular.ttf",
    "assets/fonts/NotoSans-Regular.ttf",
)


def merge_subtitle_config(
    timeline: dict[str, Any] | None,
    podcast: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg: dict[str, Any] = dict(DEFAULT_SUBTITLE_CONFIG)
    for src in (podcast, timeline):
        if not src:
            continue
        if (src.get("aspect_ratio") or "").strip() == "9:16":
            cfg.update(PODCAST_SUBTITLE_DEFAULTS)
        block = src.get("subtitles")
        if isinstance(block, dict):
            cfg.update(block)
    return cfg


def clean_subtitle_display_text(text: str) -> str:
    """Strip stray backslashes and clause dashes for on-screen burn-in."""
    s = text.replace("\r\n", "\n").strip()
    # Polish/JSON artifacts: literal backslash-n or backslash-N (not real newlines)
    s = re.sub(r"\\[nN]", "\n", s)
    s = _STRAY_BACKSLASH.sub("", s)
    s = _DASH_CLAUSE.sub(", ", s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{2,}", "\n", s).strip()
    return s


def split_subtitle_sentences(text: str) -> list[str]:
    """
    Split scene narration into one subtitle per sentence or script line.
    Podcast scripts use \\n between phrases; each becomes its own cue when possible.
    """
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []

    sentences: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        start = 0
        for match in _SENTENCE_SPLIT.finditer(line):
            chunk = line[start : match.end()].strip()
            start = match.end()
            cleaned = clean_subtitle_display_text(chunk)
            if cleaned:
                sentences.append(cleaned)
        remainder = line[start:].strip()
        cleaned = clean_subtitle_display_text(remainder)
        if cleaned:
            sentences.append(cleaned)

    if not sentences:
        cleaned = clean_subtitle_display_text(text)
        return [cleaned] if cleaned else []
    return sentences


def schedule_subtitle_cues_ms(
    sentences: list[str],
    total_ms: int,
) -> list[tuple[str, int, int]]:
    """Map sentences to [start_ms, end_ms) within scene speech duration."""
    if not sentences:
        return []
    total_ms = max(int(total_ms), 1)
    if len(sentences) == 1:
        return [(sentences[0], 0, total_ms)]

    weights = [max(len(s), 1) for s in sentences]
    wsum = sum(weights)
    t = 0
    out: list[tuple[str, int, int]] = []
    for i, sent in enumerate(sentences):
        if i == len(sentences) - 1:
            end = total_ms
        else:
            end = t + max(1, int(round(total_ms * weights[i] / wsum)))
        out.append((sent, t, end))
        t = end
    return out


def _hex_to_ass_bgr(hex_color: str, *, alpha: str = "00") -> str:
    h = hex_color.lstrip("#")
    if len(h) == 8:
        alpha = h[6:8]
        h = h[:6]
    if len(h) != 6:
        raise ValueError(f"Invalid color {hex_color!r}")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"&H{alpha}{b:02X}{g:02X}{r:02X}"


def _format_ass_time(seconds: float) -> str:
    cs = max(int(round(seconds * 100)), 1)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cc = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cc:02d}"


def escape_ass(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("\n", "\\N")
    )


def resolve_max_chars_per_line(cfg: dict[str, Any], width: int) -> int:
    """Estimate safe line length from frame width and font size (1080×1920 podcast)."""
    explicit = cfg.get("max_chars_per_line")
    if explicit is not None and str(explicit).strip() != "":
        return max(8, int(explicit))
    font_size = int(cfg.get("font_size", 38))
    margin_h = int(cfg.get("margin_h", 72))
    usable = max(int(width) - 2 * margin_h, 200)
    # ~0.52× font_size px per glyph (Vietnamese + Latin mixed)
    return max(14, min(36, int(usable / (font_size * 0.52))))


def _break_oversized_chunk(chunk: str, max_chars: int) -> list[str]:
    """Hard-wrap a line that still exceeds max_chars (long word / no spaces)."""
    chunk = chunk.strip()
    if not chunk:
        return []
    if len(chunk) <= max_chars:
        return [chunk]
    parts: list[str] = []
    start = 0
    while start < len(chunk):
        parts.append(chunk[start : start + max_chars].strip())
        start += max_chars
    return [p for p in parts if p]


def wrap_subtitle_text(text: str, max_chars: int, *, max_lines: int = 0) -> str:
    max_chars = max(8, int(max_chars))
    words = re.split(r"(\s+)", text.strip())
    if not words:
        return ""

    lines: list[str] = []
    current: list[str] = []
    length = 0

    def flush_current() -> None:
        nonlocal current, length
        if not current:
            return
        line = "".join(current).strip()
        current = []
        length = 0
        if not line:
            return
        if len(line) <= max_chars:
            lines.append(line)
            return
        wcur: list[str] = []
        wlen = 0
        for word in line.split():
            add = len(word) + (1 if wcur else 0)
            if wlen + add > max_chars and wcur:
                lines.append(" ".join(wcur))
                wcur = [word]
                wlen = len(word)
            else:
                wcur.append(word)
                wlen += add
        if wcur:
            joined = " ".join(wcur)
            if len(joined) > max_chars:
                lines.extend(_break_oversized_chunk(joined, max_chars))
            else:
                lines.append(joined)

    for token in words:
        if not token.strip():
            if current:
                current.append(token)
            continue
        # Token alone longer than one line — flush and split token
        if len(token.strip()) > max_chars:
            flush_current()
            for part in _break_oversized_chunk(token.strip(), max_chars):
                lines.append(part)
            continue
        if length + len(token) > max_chars and current:
            flush_current()
        current.append(token)
        length += len(token)

    flush_current()

    if max_lines > 0 and len(lines) > max_lines:
        lines = lines[:max_lines]
    # Real newlines; escape_ass() converts to ASS \\N once (avoid visible "\\" on screen)
    return "\n".join(lines)


def resolve_font_file(project_dir: Path, cfg: dict[str, Any]) -> Path | None:
    candidates: list[Path] = []
    custom = (cfg.get("font_file") or "").strip()
    if custom:
        candidates.append(project_dir / custom)
        candidates.append(ROOT / custom)
    for rel in FONT_FALLBACKS:
        candidates.append(ROOT / rel)
    for path in candidates:
        if path.is_file():
            return path.resolve()
    return None


def _alignment_and_margin(
    *,
    height: int,
    position: str,
    margin_v_ratio: float,
) -> tuple[int, int]:
    pos = (position or "center_lower").strip().lower()
    if pos == "center":
        return 5, max(int(height * 0.04), 40)
    if pos == "center_lower":
        return 2, max(int(height * margin_v_ratio), 80)
    return 2, max(int(height * margin_v_ratio), 80)


def _ass_header(
    *,
    width: int,
    height: int,
    cfg: dict[str, Any],
    font_path: Path | None,
    font_size: int,
    align: int,
    margin_v: int,
    margin_h: int,
    outline: int,
    shadow: int,
    primary: str,
    outline_col: str,
    back: str,
    font_name: str,
) -> str:
    return (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Podcast,{font_name},{font_size},{primary},{primary},"
        f"{outline_col},{back},0,0,0,0,100,100,0,0,1,{outline},{shadow},"
        f"{align},{margin_h},{margin_h},{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )


def build_scene_ass(
    *,
    text: str,
    width: int,
    height: int,
    duration_s: float,
    cfg: dict[str, Any],
    font_path: Path | None,
) -> str:
    font_name = str(cfg.get("font_name") or "TikTok Sans")
    if font_path and not cfg.get("font_name"):
        if "tiktok" in font_path.name.lower():
            font_name = "TikTok Sans"
        elif "inter" in font_path.name.lower():
            font_name = "Inter"
        elif "noto" in font_path.name.lower():
            font_name = "Noto Sans"

    font_size = int(cfg.get("font_size", 38))
    outline = int(cfg.get("outline_width", 2))
    shadow = int(cfg.get("shadow", 0))
    margin_h = int(cfg.get("margin_h", 72))
    max_chars = resolve_max_chars_per_line(cfg, width)
    max_lines = int(cfg.get("max_lines") or 0)
    primary = _hex_to_ass_bgr(str(cfg.get("color", "#FFFFFF")))
    outline_col = _hex_to_ass_bgr(str(cfg.get("outline_color", "#000000")), alpha="96")
    back = "&H00000000"
    align, margin_v = _alignment_and_margin(
        height=height,
        position=str(cfg.get("position", "center_lower")),
        margin_v_ratio=float(cfg.get("margin_v_ratio", 0.40)),
    )

    one_per_cue = bool(cfg.get("one_sentence_per_cue", True))
    if one_per_cue:
        sentences = split_subtitle_sentences(text)
        cues = [(s, 0.0, max(duration_s, 0.1)) for s in sentences] if sentences else []
        if len(cues) > 1:
            cues = [
                (s, a / 1000.0, b / 1000.0)
                for s, a, b in schedule_subtitle_cues_ms(
                    [c[0] for c in cues],
                    max(int(round(duration_s * 1000)), 1),
                )
            ]
    else:
        body = clean_subtitle_display_text(text)
        cues = [(body, 0.0, max(duration_s, 0.1))] if body else []

    return build_scene_ass_cues(
        cues=cues,
        width=width,
        height=height,
        cfg=cfg,
        font_path=font_path,
        font_name=font_name,
        font_size=font_size,
        outline=outline,
        shadow=shadow,
        margin_h=margin_h,
        max_chars=max_chars,
        align=align,
        margin_v=margin_v,
        primary=primary,
        outline_col=outline_col,
        back=back,
    )


def build_scene_ass_cues(
    *,
    cues: list[tuple[str, float, float]],
    width: int,
    height: int,
    cfg: dict[str, Any],
    font_path: Path | None,
    font_name: str | None = None,
    font_size: int | None = None,
    outline: int | None = None,
    shadow: int | None = None,
    margin_h: int | None = None,
    max_chars: int | None = None,
    align: int | None = None,
    margin_v: int | None = None,
    primary: str | None = None,
    outline_col: str | None = None,
    back: str | None = None,
) -> str:
    font_name = font_name or str(cfg.get("font_name") or "TikTok Sans")
    if font_path and not cfg.get("font_name"):
        if "tiktok" in font_path.name.lower():
            font_name = "TikTok Sans"
        elif "inter" in font_path.name.lower():
            font_name = "Inter"
        elif "noto" in font_path.name.lower():
            font_name = "Noto Sans"

    font_size = int(font_size if font_size is not None else cfg.get("font_size", 38))
    outline = int(outline if outline is not None else cfg.get("outline_width", 2))
    shadow = int(shadow if shadow is not None else cfg.get("shadow", 0))
    margin_h = int(margin_h if margin_h is not None else cfg.get("margin_h", 72))
    if max_chars is None:
        max_chars = resolve_max_chars_per_line(cfg, width)
    else:
        max_chars = int(max_chars)
    max_lines = int(cfg.get("max_lines") or 0)
    primary = primary or _hex_to_ass_bgr(str(cfg.get("color", "#FFFFFF")))
    outline_col = outline_col or _hex_to_ass_bgr(
        str(cfg.get("outline_color", "#000000")), alpha="96"
    )
    back = back or "&H00000000"
    if align is None or margin_v is None:
        align, margin_v = _alignment_and_margin(
            height=height,
            position=str(cfg.get("position", "center_lower")),
            margin_v_ratio=float(cfg.get("margin_v_ratio", 0.40)),
        )

    header = _ass_header(
        width=width,
        height=height,
        cfg=cfg,
        font_path=font_path,
        font_size=font_size,
        align=align,
        margin_v=margin_v,
        margin_h=margin_h,
        outline=outline,
        shadow=shadow,
        primary=primary,
        outline_col=outline_col,
        back=back,
        font_name=font_name,
    )

    events: list[str] = []
    for text, start_s, end_s in cues:
        line = clean_subtitle_display_text(text)
        if not line:
            continue
        body = escape_ass(wrap_subtitle_text(line, max_chars, max_lines=max_lines))
        t0 = max(start_s, 0.0)
        t1 = max(end_s, t0 + 0.08)
        events.append(
            f"Dialogue: 0,{_format_ass_time(t0)},{_format_ass_time(t1)},"
            f"Podcast,,0,0,0,,{body}\n"
        )
    return header + "".join(events)


def write_scene_ass(
    path: Path,
    *,
    text: str,
    width: int,
    height: int,
    duration_s: float,
    cfg: dict[str, Any],
    font_path: Path | None,
    cues: list[tuple[str, float, float]] | None = None,
) -> Path:
    if cues:
        content = build_scene_ass_cues(
            cues=cues,
            width=width,
            height=height,
            cfg=cfg,
            font_path=font_path,
        )
    else:
        content = build_scene_ass(
            text=text,
            width=width,
            height=height,
            duration_s=duration_s,
            cfg=cfg,
            font_path=font_path,
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path.resolve()


def scene_speech_duration_ms(scene: dict[str, Any]) -> int:
    audio = scene.get("audio") or []
    if audio and isinstance(audio[0], dict):
        return max(int(audio[0].get("duration_ms", 0)), 1)
    return max(int(scene.get("duration_ms", 1000)), 1)


def resolve_scene_subtitle_cues(
    scene: dict[str, Any],
    *,
    speech_duration_ms: int | None = None,
) -> list[dict[str, int | str]]:
    """Subtitle burn-in cues: one sentence each, timed within scene speech."""
    raw = scene.get("subtitle_cues")
    if isinstance(raw, list) and raw:
        out: list[dict[str, int | str]] = []
        for row in raw:
            if not isinstance(row, dict):
                continue
            text = clean_subtitle_display_text(str(row.get("text") or ""))
            if not text:
                continue
            out.append(
                {
                    "text": text,
                    "start_ms": int(row.get("start_ms", 0)),
                    "end_ms": int(row.get("end_ms", 0)),
                }
            )
        return out

    sub_text = scene_subtitle_text(scene)
    if not sub_text:
        return []

    dur = speech_duration_ms if speech_duration_ms is not None else scene_speech_duration_ms(scene)
    sentences = split_subtitle_sentences(sub_text)
    return [
        {"text": s, "start_ms": a, "end_ms": b}
        for s, a, b in schedule_subtitle_cues_ms(sentences, dur)
    ]


def subtitles_filter_path(ass_path: Path, fonts_dir: Path | None) -> str:
    """ffmpeg subtitles= filter fragment (path escaped for filter syntax)."""
    p = str(ass_path).replace("\\", "/").replace(":", "\\:")
    p = p.replace("'", "\\'")
    if fonts_dir and fonts_dir.is_dir():
        d = str(fonts_dir).replace("\\", "/").replace(":", "\\:")
        d = d.replace("'", "\\'")
        return f"subtitles='{p}':fontsdir='{d}'"
    return f"subtitles='{p}'"


def scene_subtitle_text(scene: dict[str, Any]) -> str | None:
    sub = scene.get("subtitle")
    if isinstance(sub, dict):
        text = (sub.get("text") or "").strip()
        return text or None
    if isinstance(sub, str):
        text = sub.strip()
        return text or None
    return None
