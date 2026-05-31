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
    "font_file": "assets/fonts/ZenMaruGothic-Regular.ttf",
    "font_name": "Zen Maru Gothic",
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
    "font_file": "assets/fonts/Nunito-Regular.ttf",
    "font_name": "Nunito",
    "font_size": 60,
    "font_bold": True,
    "max_chars_per_line": 24,
    "max_lines": 4,
    "one_sentence_per_cue": True,
    "subtitle_mode": "karaoke_soft",
    "color": "#B8B8B8",
    "primary_alpha": "00",
    "highlight_color": "#FFFFFF",
    "outline_color": "#000000",
    "outline_width": 2,
    "fade_in_cs": 240,
    "fade_out_cs": 120,
    "min_kf_cs": 10,
    "min_word_ms": 80,
}

_STRAY_BACKSLASH = re.compile(r"\\+")
_DASH_CLAUSE = re.compile(r"\s*[–—]\s*")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])(?:\s+|$)")

FONT_FALLBACKS_BOLD = (
    "assets/fonts/Nunito-Bold.ttf",
    "assets/fonts/Nunito-Regular.ttf",
)

FONT_FALLBACKS = (
    "assets/fonts/Nunito-Regular.ttf",
    "assets/fonts/ZenMaruGothic-Regular.ttf",
    "assets/fonts/ZenMaruGothic-Medium.ttf",
    "assets/fonts/TikTokSans-Regular.ttf",
    "assets/fonts/Inter-Regular.ttf",
    "assets/fonts/NotoSans-Regular.ttf",
)


def font_name_from_path(font_path: Path | None, cfg: dict[str, Any]) -> str:
    explicit = (cfg.get("font_name") or "").strip()
    if explicit:
        return explicit
    if font_path:
        n = font_path.name.lower()
        if "nunito" in n:
            return "Nunito"
        if "zenmaru" in n or "zen-maru" in n:
            return "Zen Maru Gothic"
        if "tiktok" in n:
            return "TikTok Sans"
        if "inter" in n:
            return "Inter"
        if "noto" in n:
            return "Noto Sans"
    return "Nunito"


def subtitle_mode(cfg: dict[str, Any]) -> str:
    return str(cfg.get("subtitle_mode") or "static").strip().lower()


def is_karaoke_mode(cfg: dict[str, Any]) -> bool:
    return subtitle_mode(cfg) in ("karaoke", "karaoke_soft")


def tokenize_display_words(text: str) -> list[str]:
    """Display tokens for karaoke (whitespace-separated after clean)."""
    cleaned = clean_subtitle_display_text(text)
    if not cleaned:
        return []
    return cleaned.split()


def proportional_cue_words(tokens: list[str], duration_ms: int) -> list[dict[str, Any]]:
    duration_ms = max(int(duration_ms), 1)
    if not tokens:
        return []
    weights = [max(len(t), 1) for t in tokens]
    wsum = sum(weights)
    cursor = 0
    rows: list[dict[str, Any]] = []
    for i, tok in enumerate(tokens):
        if i == len(tokens) - 1:
            end = duration_ms
        else:
            end = cursor + max(1, int(round(duration_ms * weights[i] / wsum)))
        rows.append({"word": tok, "start_ms": cursor, "end_ms": end})
        cursor = end
    return rows


def match_cue_words(
    sentence: str,
    abs_start_ms: int,
    abs_end_ms: int,
    all_words: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    """Map global aligned words to cue-local timings; None if match too weak."""
    from podcast_lib import normalize_text

    tokens = tokenize_display_words(sentence)
    if not tokens:
        return None

    pool = [
        w
        for w in all_words
        if int(w.get("end_ms", 0)) > abs_start_ms and int(w.get("start_ms", 0)) < abs_end_ms
    ]
    if not pool:
        return None

    def norm_token(s: str) -> str:
        return normalize_text(s).lower()

    matched: list[dict[str, Any]] = []
    cursor = 0
    for tok in tokens:
        target = norm_token(tok)
        found: dict[str, Any] | None = None
        for j in range(cursor, len(pool)):
            if norm_token(str(pool[j].get("word") or "")) == target:
                found = pool[j]
                cursor = j + 1
                break
        if not found:
            return None
        matched.append(
            {
                "word": tok,
                "start_ms": max(int(found["start_ms"]) - abs_start_ms, 0),
                "end_ms": max(int(found["end_ms"]) - abs_start_ms, 1),
            }
        )
    return matched


def build_subtitle_cues_for_scene(
    sub_text: str,
    speech_ms: int,
    *,
    scene_start_ms: int = 0,
    all_words: list[dict[str, Any]] | None = None,
    subtitle_config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """One sentence per cue; optional per-word timings for karaoke."""
    cfg = subtitle_config or {}
    sentences = split_subtitle_sentences(sub_text)
    if not sentences:
        return []

    schedule = schedule_subtitle_cues_ms(sentences, speech_ms)
    karaoke = is_karaoke_mode(cfg)
    cues: list[dict[str, Any]] = []

    for sent, local_start, local_end in schedule:
        cue: dict[str, Any] = {
            "text": sent,
            "start_ms": local_start,
            "end_ms": local_end,
        }
        if karaoke:
            abs_a = scene_start_ms + local_start
            abs_b = scene_start_ms + local_end
            words = None
            if all_words:
                words = match_cue_words(sent, abs_a, abs_b, all_words)
            if not words:
                words = proportional_cue_words(
                    tokenize_display_words(sent),
                    local_end - local_start,
                )
            cue["words"] = words
        cues.append(cue)
    return cues


def _karaoke_fad_tag(cfg: dict[str, Any]) -> str:
    fade_in = max(int(cfg.get("fade_in_cs", 0)), 0)
    fade_out = max(int(cfg.get("fade_out_cs", 0)), 0)
    if fade_in == 0 and fade_out == 0:
        return ""
    return f"{{\\fad({fade_in},{fade_out})}}"


def _resolve_karaoke_colours(cfg: dict[str, Any]) -> tuple[str, str, str]:
    """Map podcast config to ASS karaoke colours.

    ASS \\kf: PrimaryColour = already read; SecondaryColour = not yet read.
    Config: ``color`` (+ ``primary_alpha``) = unread; ``highlight_color`` = read.
    """
    primary_alpha = str(cfg.get("primary_alpha") or "40").strip()
    if len(primary_alpha) == 2:
        alpha = primary_alpha.upper()
    else:
        alpha = "40"
    unread = _hex_to_ass_bgr(str(cfg.get("color", "#FFFFFF")), alpha=alpha)
    read = _hex_to_ass_bgr(str(cfg.get("highlight_color", "#FFF8E7")))
    outline_col = _hex_to_ass_bgr(str(cfg.get("outline_color", "#333333")), alpha="00")
    return read, unread, outline_col


def _word_durations_cs(
    tokens: list[str],
    words: list[dict[str, Any]] | None,
    cue_duration_ms: int,
    cfg: dict[str, Any],
) -> list[int]:
    min_word_ms = max(int(cfg.get("min_word_ms", 80)), 1)
    min_kf_cs = max(int(cfg.get("min_kf_cs", 10)), 1)
    cue_duration_ms = max(int(cue_duration_ms), 1)

    if words and len(words) >= len(tokens):
        durs_ms: list[int] = []
        for i, _tok in enumerate(tokens):
            if i < len(words):
                w = words[i]
                dur = int(w.get("end_ms", 0)) - int(w.get("start_ms", 0))
                dur = max(dur, min_word_ms)
            else:
                dur = min_word_ms
            durs_ms.append(dur)
    else:
        weights = [max(len(t), 1) for t in tokens]
        wsum = sum(weights)
        durs_ms = [
            max(min_word_ms, int(round(cue_duration_ms * weights[i] / wsum)))
            for i in range(len(tokens))
        ]

    return [max(min_kf_cs, int(round(ms / 10))) for ms in durs_ms]


def _token_start_ms_list(
    tokens: list[str],
    words: list[dict[str, Any]] | None,
    cue_duration_ms: int,
) -> list[int]:
    """Per-token cue-local start_ms (when the word should turn highlight colour)."""
    if words and len(words) >= len(tokens):
        return [max(int(words[i].get("start_ms", 0)), 0) for i in range(len(tokens))]
    schedule = proportional_cue_words(tokens, cue_duration_ms)
    return [int(w["start_ms"]) for w in schedule]


def _karaoke_outline_bord(cfg: dict[str, Any]) -> int:
    return max(int(cfg.get("outline_width", 2)), 0)


def _karaoke_outline_colour(cfg: dict[str, Any]) -> str:
    return _hex_to_ass_bgr(str(cfg.get("outline_color", "#000000")), alpha="00")


def _karaoke_hidden_tag(cfg: dict[str, Any]) -> str:
    """Unread token: invisible fill and no border (style outline would ghost otherwise)."""
    hidden = _hex_to_ass_bgr(str(cfg.get("color", "#FFFFFF")), alpha="FF")
    return f"{{\\1c{hidden}\\1a&HFF&\\3a&HFF&\\4a&HFF&\\bord0\\shad0}}"


def _karaoke_read_word_tag(
    read: str, cfg: dict[str, Any], *, fade_in_cs: int, is_new_word: bool
) -> str:
    """Highlighted token; fade-in only on the word that just appeared (outline fades with fill)."""
    bord = _karaoke_outline_bord(cfg)
    oc = _karaoke_outline_colour(cfg)
    if is_new_word and fade_in_cs > 0:
        fade_ms = fade_in_cs * 10
        if bord > 0:
            return (
                f"{{\\1c{read}\\3c{oc}\\1a&HFF&\\3a&HFF&\\bord0\\shad0"
                f"\\t(0,{fade_ms},\\1a&H00&\\3a&H00&\\bord{bord})}}"
            )
        return f"{{\\1c{read}\\1a&HFF&\\t(0,{fade_ms},\\1a&H00&)}}"
    if bord > 0:
        return f"{{\\1c{read}\\3c{oc}\\bord{bord}}}"
    return f"{{\\1c{read}}}"


def _format_fixed_layout_karaoke_body(
    tokens: list[str],
    *,
    white_count: int,
    cfg: dict[str, Any],
    max_chars: int,
    max_lines: int,
) -> str:
    """Full sentence layout always; first ``white_count`` tokens white, rest transparent."""
    if not tokens:
        return ""

    read = _hex_to_ass_bgr(str(cfg.get("highlight_color", "#FFFFFF")))
    hidden_tag = _karaoke_hidden_tag(cfg)
    fade_in_cs = max(int(cfg.get("fade_in_cs", 0)), 0)
    plain = " ".join(tokens)
    wrapped = wrap_subtitle_text(plain, max_chars, max_lines=max_lines)
    line_texts = wrapped.split("\n") if wrapped else [plain]

    lines_out: list[str] = []
    idx = 0
    for line in line_texts:
        line_tokens = line.split()
        parts: list[str] = []
        for j, tok in enumerate(line_tokens):
            suffix = " " if j < len(line_tokens) - 1 else ""
            if idx < white_count:
                tag = _karaoke_read_word_tag(
                    read,
                    cfg,
                    fade_in_cs=fade_in_cs,
                    is_new_word=(idx == white_count - 1),
                )
                parts.append(f"{tag}{escape_ass(tok + suffix)}")
            else:
                parts.append(f"{hidden_tag}{escape_ass(tok + suffix)}")
            idx += 1
        lines_out.append("".join(parts))
    return "\\N".join(lines_out)


def build_karaoke_cumulative_segments(
    sentence: str,
    words: list[dict[str, Any]] | None,
    *,
    cue_duration_ms: int,
    cfg: dict[str, Any],
    max_chars: int,
    max_lines: int,
) -> list[tuple[int, int, str]]:
    """Fixed-layout karaoke: cả câu giữ chỗ; chưa đọc = trong suốt, đọc tới = trắng.

    Uses inline ``\\1c`` / ``\\1a`` (ffmpeg ``\\k``/``\\kf`` burn-in is unreliable).
    """
    tokens = tokenize_display_words(sentence)
    if not tokens:
        return []

    cue_duration_ms = max(int(cue_duration_ms), 1)
    starts = _token_start_ms_list(tokens, words, cue_duration_ms)
    segments: list[tuple[int, int, str]] = []

    for white_count in range(len(tokens) + 1):
        if white_count == 0:
            seg_start = 0
            seg_end = starts[0]
            if seg_end <= 0:
                continue
        else:
            seg_start = starts[white_count - 1]
            seg_end = (
                cue_duration_ms if white_count == len(tokens) else starts[white_count]
            )
        seg_start = max(int(seg_start), 0)
        seg_end = max(int(seg_end), seg_start + 1)
        if seg_start >= seg_end:
            continue
        body = _format_fixed_layout_karaoke_body(
            tokens,
            white_count=white_count,
            cfg=cfg,
            max_chars=max_chars,
            max_lines=max_lines,
        )
        if body:
            segments.append((seg_start, seg_end, body))
    return segments


def build_karaoke_dialogue_text(
    sentence: str,
    words: list[dict[str, Any]] | None,
    *,
    cue_duration_ms: int,
    cfg: dict[str, Any],
    max_chars: int,
    max_lines: int,
) -> str:
    """Single dialogue line (last cumulative segment). Prefer ``build_karaoke_cumulative_segments``."""
    segs = build_karaoke_cumulative_segments(
        sentence,
        words,
        cue_duration_ms=cue_duration_ms,
        cfg=cfg,
        max_chars=max_chars,
        max_lines=max_lines,
    )
    return segs[-1][2] if segs else ""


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


def _bold_font_path(rel: str) -> str | None:
    for old, new in (
        ("Regular", "Bold"),
        ("-regular", "-bold"),
        ("regular", "bold"),
    ):
        if old in rel:
            return rel.replace(old, new, 1)
    return None


def ass_bold_flag(cfg: dict[str, Any]) -> int:
    """ASS Style Bold: 0 = normal, -1 = bold."""
    return -1 if cfg.get("font_bold") else 0


def resolve_font_file(project_dir: Path, cfg: dict[str, Any]) -> Path | None:
    candidates: list[Path] = []
    custom = (cfg.get("font_file") or "").strip()
    bold = bool(cfg.get("font_bold", False))
    if custom:
        if bold:
            bold_rel = _bold_font_path(custom)
            if bold_rel:
                candidates.append(project_dir / bold_rel)
                candidates.append(ROOT / bold_rel)
        candidates.append(project_dir / custom)
        candidates.append(ROOT / custom)
    fallbacks = FONT_FALLBACKS_BOLD if bold else FONT_FALLBACKS
    for rel in fallbacks:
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
    secondary: str,
    outline_col: str,
    back: str,
    font_name: str,
    bold: int = 0,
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
        f"Style: Podcast,{font_name},{font_size},{primary},{secondary},"
        f"{outline_col},{back},{bold},0,0,0,100,100,0,0,1,{outline},{shadow},"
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
    font_name = font_name_from_path(font_path, cfg)
    font_size = int(cfg.get("font_size", 38))
    outline = int(cfg.get("outline_width", 2))
    shadow = int(cfg.get("shadow", 0))
    margin_h = int(cfg.get("margin_h", 72))
    max_chars = resolve_max_chars_per_line(cfg, width)
    max_lines = int(cfg.get("max_lines") or 0)
    karaoke = is_karaoke_mode(cfg)
    if karaoke:
        primary, secondary, outline_col = _resolve_karaoke_colours(cfg)
        outline = 0
        shadow = 0
    else:
        primary = _hex_to_ass_bgr(str(cfg.get("color", "#FFFFFF")))
        secondary = primary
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
        secondary=secondary,
        outline_col=outline_col,
        back=back,
    )


def build_scene_ass_cues(
    *,
    cues: list[tuple[str, float, float]] | list[dict[str, Any]],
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
    secondary: str | None = None,
    outline_col: str | None = None,
    back: str | None = None,
) -> str:
    font_name = font_name or font_name_from_path(font_path, cfg)
    font_size = int(font_size if font_size is not None else cfg.get("font_size", 38))
    outline = int(outline if outline is not None else cfg.get("outline_width", 2))
    shadow = int(shadow if shadow is not None else cfg.get("shadow", 0))
    margin_h = int(margin_h if margin_h is not None else cfg.get("margin_h", 72))
    if max_chars is None:
        max_chars = resolve_max_chars_per_line(cfg, width)
    else:
        max_chars = int(max_chars)
    max_lines = int(cfg.get("max_lines") or 0)
    karaoke = is_karaoke_mode(cfg)
    if karaoke:
        primary, secondary, outline_col = _resolve_karaoke_colours(cfg)
        # Outline per visible token only — global outline draws black ghosts on hidden text.
        outline = 0
        shadow = 0
    else:
        primary = primary or _hex_to_ass_bgr(str(cfg.get("color", "#FFFFFF")))
        secondary = secondary or primary
        outline_col = outline_col or _hex_to_ass_bgr(
            str(cfg.get("outline_color", "#000000")), alpha="96"
        )
    back = back or "&H00000000"
    fad_tag = _karaoke_fad_tag(cfg) if karaoke else ""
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
        secondary=secondary,
        outline_col=outline_col,
        back=back,
        font_name=font_name,
        bold=ass_bold_flag(cfg),
    )

    events: list[str] = []
    for raw in cues:
        if isinstance(raw, dict):
            line = clean_subtitle_display_text(str(raw.get("text") or ""))
            start_s = int(raw.get("start_ms", 0)) / 1000.0
            end_s = int(raw.get("end_ms", 0)) / 1000.0
            words = raw.get("words")
        else:
            line = clean_subtitle_display_text(raw[0])
            start_s, end_s = raw[1], raw[2]
            words = None
        if not line:
            continue
        cue_ms = max(int(round((end_s - start_s) * 1000)), 1)
        t0_base = max(start_s, 0.0)
        t1_cue = max(end_s, t0_base + 0.08)
        if karaoke:
            segments = build_karaoke_cumulative_segments(
                line,
                words if isinstance(words, list) else None,
                cue_duration_ms=cue_ms,
                cfg=cfg,
                max_chars=max_chars,
                max_lines=max_lines,
            )
            for rel_start, rel_end, body in segments:
                t0 = t0_base + rel_start / 1000.0
                t1 = t0_base + rel_end / 1000.0
                t1 = min(max(t1, t0 + 0.04), t1_cue)
                events.append(
                    f"Dialogue: 0,{_format_ass_time(t0)},{_format_ass_time(t1)},"
                    f"Podcast,,0,0,0,,{body}\n"
                )
        else:
            body = escape_ass(wrap_subtitle_text(line, max_chars, max_lines=max_lines))
            events.append(
                f"Dialogue: 0,{_format_ass_time(t0_base)},{_format_ass_time(t1_cue)},"
                f"Podcast,,0,0,0,,{fad_tag}{body}\n"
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
    cues: list[tuple[str, float, float]] | list[dict[str, Any]] | None = None,
    cue_rows: list[dict[str, Any]] | None = None,
) -> Path:
    if cue_rows is not None:
        content = build_scene_ass_cues(
            cues=cue_rows,
            width=width,
            height=height,
            cfg=cfg,
            font_path=font_path,
        )
    elif cues:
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
            entry: dict[str, Any] = {
                "text": text,
                "start_ms": int(row.get("start_ms", 0)),
                "end_ms": int(row.get("end_ms", 0)),
            }
            if isinstance(row.get("words"), list):
                entry["words"] = row["words"]
            out.append(entry)
        return out

    sub_text = scene_subtitle_text(scene)
    if not sub_text:
        return []

    dur = speech_duration_ms if speech_duration_ms is not None else scene_speech_duration_ms(scene)
    return build_subtitle_cues_for_scene(sub_text, dur)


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
