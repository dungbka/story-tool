# Podcast tâm sự — reference

## Schema `podcast.json` (tóm tắt)

```json
{
  "title": "Tên episode",
  "language": "vi-VN",
  "aspect_ratio": "9:16",
  "width": 1080,
  "height": 1920,
  "fps": 30,
  "scene_tail_ms": 400,
  "scene_gap_ms": 0,
  "task_id": "task-010",
  "output": "output/final.mp4",
  "scene_join": "\n\n",
  "motion_default": { "type": "zoom_slow", "amount": 0.045 },
  "subtitles": {
    "enabled": true,
    "font_file": "assets/fonts/ZenMaruGothic-Regular.ttf",
    "font_name": "Zen Maru Gothic",
    "font_size": 54,
    "one_sentence_per_cue": true,
    "color": "#FFFFFF",
    "outline_width": 2,
    "position": "center_lower",
    "margin_v_ratio": 0.4
  },
  "visual_style": { "...": "..." },
  "characters": [
    {
      "id": "host",
      "name": "Nữ chính",
      "visual_prompt": "Vietnamese young woman, long dark brown hair, soft eyes, white blouse and navy cardigan, minimalist accessories",
      "image": "characters/host.png"
    }
  ],
  "gemini_tts": {
    "model": "gemini-2.5-pro-tts",
    "voice": "Despina",
    "language": "vi-VN",
    "prompt": "(see podcast_gemini_tts.default.json — Vietnamese female narrator, Hanoi, late-night TikTok tâm sự, close-mic 24-28)",
    "speaking_rate": 0.96,
    "pitch": 0,
    "volume_gain_db": 0
  },
  "narration": "Toàn văn narration — optional nếu ghép từ scenes",
  "scenes": [
    {
      "id": "scene_01",
      "title": "Mở đầu",
      "text": "Đoạn thoại cảnh này...",
      "mood": "cozy_night",
      "image": "scenes/scene_01.png",
      "image_prompt": "Rain on apartment window at night, blurred city lights below, empty room edge, vast twilight sky — no person",
      "camera": "wide interior, window upper third",
      "action": "rain falling outside, curtain slightly open",
      "expression": "lonely quiet atmosphere"
    }
  ]
}
```

## `visual_style` — phong cách hoạt hình podcast

### Makoto Shinkai landscape-first (khuyến nghị kênh)

**Ý tưởng:** *Your Name* / *5 Centimeters Per Second* — **đẹp phong cảnh, thơ mộng, nuối tiếc**. Cảm xúc qua bầu trời, mưa, ga tàu, khoảng cách giữa người — **không** podcast cận mặt mọi shot.

Phim tham chiếu: magic hour & cloudscapes (*Your Name*), mưa + đường ray + hai người lướt qua (*5cm/s*).

```json
"visual_style": {
  "base": "Makoto Shinkai cinematic anime like Your Name and 5 Centimeters Per Second, Vietnamese late-night introspective mood, landscape-first environmental storytelling, same recurring young woman when figures appear (small, distant, or back-turned — not face-focused)",
  "animation_style": "Makoto Shinkai film aesthetic: hyper-detailed luminous skies and cloudscapes, golden hour and blue hour light, soft bloom and subtle lens flare, delicate linework, realistic anime proportions not chibi, cinematic depth of field, rich color gradients, reflective wet surfaces, rain, floating light particles, subtle film grain",
  "character_sheet_suffix": "Full-body character reference sheet, neutral standing pose, plain soft gradient sky background, Shinkai-style soft lighting, no text",
  "character_consistency": "Reference images are for face, hair, and costume identity only. Do not copy pose, expression, or background. Wide shots: small figure, back view, or silhouette — match outfit and hair from reference only.",
  "shot_direction_default": "Vertical 9:16 wide cinematic framing, 60-80% sky or environment, human figure small or absent, emotion through light and place not face close-up, melancholic wistful mood like 5 Centimeters Per Second",
  "shot_composition_suffix": "Vertical 9:16 environmental composition, Makoto Shinkai quality sky and background dominant, hyper-detailed scenery, no portrait framing, no text, no watermark",
  "moods": {
    "cozy_night": "warm interior lamp against deep blue rainy window, vast twilight sky above rooftops, quiet loneliness",
    "reflective": "rain streaks on train window, blurred city lights, muted blue hour, passing platforms like 5cm/s",
    "melancholy": "empty railway at dusk, purple-orange sky, two distant silhouettes crossing paths, wistful regret",
    "hopeful": "golden morning over tree-lined road, brilliant cumulus, small figure walking toward light",
    "cover": "magic hour sky gradient filling frame, tiny silhouette on overpass optional, lens flare, no face close-up"
  }
}
```

### Quy tắc `image_prompt` / `camera` (scene)

**Tránh:** close-up, medium close-up, portrait, face focus, looking at viewer, host centered, podcast mic prominent.

**Ưu tiên:** wide / establishing shot, back view, silhouette, figures passing on platform, small figure on bridge, rain window without person, railway tracks vanishing point.

**Ví dụ theo tone thoại:**

| Thoại (ý) | `image_prompt` gợi ý |
|-----------|----------------------|
| Im lặng, mưa | Rain on apartment window, city bokeh below, empty room edge — no face |
| Nuối tiếc, chia tay | Two anime silhouettes walk past each other on wet platform, sunset rail sky |
| Suy nghĩ một mình | Single small figure back-turned on seawall, vast orange-blue Shinkai sky |
| Hy vọng nhẹ | Empty staircase to sky, wind in grass, distant figure ascending |

**`character_refs`:** tùy chọn — cảnh thuần landscape để `[]`; khi có figure nhỏ/lưng vẫn có thể `["host"]` để khóa outfit.

Mỗi cảnh: `mood` + `image_prompt` mô tả **địa điểm & ánh sáng** — không chèn chữ vào ảnh.

### Mẫu cozy 2D (nhẹ, ít chi tiết nền)

```json
"animation_style": "Soft cel-shaded 2D, rounded shapes, warm pastel palette, gentle gradients, clean outlines, no photorealism"
```

### Mẫu flat illustration

> Flat vector 2D illustration, minimal shadows, bold friendly colors, editorial podcast aesthetic.

## Ghép prompt ảnh (logic `podcast_generate_images.py`)

Thứ tự scene: `base` → `animation_style` → `moods[mood]` → `character_refs` preamble + `character_consistency` → camera/action/expression → `shot_composition_suffix` → `image_prompt`.

Character sheet: `base` → `animation_style` → `character_sheet_suffix` → `visual_prompt`.

Luôn có **Vertical 9:16** trong composition suffix khi `aspect_ratio` là 9:16.

### Character reference — mỗi task một bộ

- File lưu tại `projects/<slug>/characters/host.png` (hoặc `id` khác), **không** chia sẻ giữa slug.
- `visual_prompt` trong `characters[]` mô tả **identity cho ref sheet** (tuổi, tóc, outfit) — **không** quyết định framing cảnh; cảnh vẫn landscape-first, figure nhỏ/lưng nếu có.
- Ví dụ tách nhau (ref sheet only):

```json
// task-010 — nên tiếp tục hay dừng lại
"visual_prompt": "Vietnamese woman age 27, black hair low ponytail, olive green knit sweater, introspective tired eyes"

// task-011 — có nên yêu bạn thân
"visual_prompt": "Vietnamese woman age 24, wavy chestnut hair loose, denim jacket over white tee, youthful friendly face"

// task-012 — mối quan hệ không tên
"visual_prompt": "Vietnamese woman age 28, straight dark hair with bangs, dusty-blue blouse, wistful distant gaze"
```

## TTS — giọng production (4 variant / topic)

File prompt: [podcast_gemini_tts.default.json](podcast_gemini_tts.default.json)  
File variant roster: [podcast_voice_variants.default.json](podcast_voice_variants.default.json)

| Variant | Voice | Output |
|---------|-------|--------|
| `leda-1`, `leda-2` | **Leda** | `output/task-####-leda-1.mp4`, `…-leda-2.mp4` |
| `sulafat-1`, `sulafat-2` | **Sulafat** | `output/task-####-sulafat-1.mp4`, `…-sulafat-2.mp4` |

Prefix `task-####-` từ `podcast.json` → `task_id`, CLI `--task-id`, hoặc auto khớp `tasks/task-*/` với `projects/<slug>/`.

- Model: `gemini-2.5-pro-tts` · `speaking_rate`: `0.96`
- **Lý do 4 bản:** chất lượng/nhịp TTS không đều giữa các lần gọi API — gen 2 take/voice để chọn bản hay.
- Orchestrator: `scripts/podcast_render_variants.py --hw-encode`
- Tham chiếu Despina (task-008): `tasks/task-008/samples_all_voices_regional_pro/female_hanoi_despina.mp3` — không dùng cho production mới.

**Prompt (mặc định — tiếng Anh, canonical trong `podcast_gemini_tts.default.json`):**

> Vietnamese female narrator. Northern Vietnamese accent (Hanoi). Warm, intimate, emotional late-night storytelling tone. Soft feminine voice with a close-mic feeling. Age around 24–28. Speak naturally like a young woman sharing personal thoughts on TikTok at night. Calm, sincere, slightly melancholic, comforting, and reflective. Medium-slow pace. Pause gently at line breaks or ellipses. Restrained, sincere, warm; not theatrical or overly polished. Maintain consistent tone across all segments.

## TTS prompt podcast (thay thế — gửi API)

**Nữ tâm sự (EN, legacy):**

> Warm, intimate Vietnamese female podcast host. Speak like confiding in a close friend — gentle, empathetic, reflective. Natural pauses between thoughts. Clear Vietnamese pronunciation. Medium-slow pace. Not overly dramatic.

**Nam tâm sự:**

> Calm, sincere Vietnamese male voice for a late-night podcast. Thoughtful and honest, slightly low energy, reassuring. Clear pronunciation, natural rhythm, medium-slow pace.

**Chia sẻ tuổi trẻ:**

> Friendly young Vietnamese voice, casual but sincere podcast tone. Light warmth, conversational, like talking over coffee. Clear and relaxed pace.

## Forced alignment

- **Lib**: [stable-ts](https://github.com/jianfch/stable-ts) (`stable_whisper.load_model` + `model.align`).
- **Input**: `narration.mp3` + exact transcript (`narration` field).
- **Output**: `alignment.json` — mỗi scene `{ id, start_ms, end_ms, duration_ms, text }`.
- **Model**: `small` (nhanh), `medium` (khuyến nghị VI), `large-v3` (chính xác, nặng).

Normalize trước khi so khớp: gộp whitespace, giữ dấu câu tiếng Việt.

## Motion (Ken Burns + zoom chậm + drift)

```json
"motion_default": { "type": "zoom_slow", "amount": 0.045 }
```

Per scene: `"motion": { "type": "drift", "amount": 0.04 }` hoặc `"motion": "none"`.

| `type` | Mô tả |
|--------|--------|
| `zoom_in` | Ken Burns — zoom vào giữa |
| `zoom_slow` | Zoom chậm hơn (~55% biên độ so với `zoom_in`) — **mặc định** |
| `drift` | Zoom nhẹ + trôi chéo (Drift Motion) |
| `zoom_out`, `pan_*`, `none` | Như trước |

Luân phiên giữa cảnh: `zoom_slow` → `drift` → `zoom_in` → `drift` → `zoom_slow`.

Variant timeline: `podcast_timeline_build.py --work-dir variants/leda-1` — field `assets_root` trỏ về project root cho ảnh.

Render: `story_render_mp4.py` · `scripts/story_motion.py`.

## Character reference workflow

1. Khai báo `characters[]` trong `podcast.json`.
2. Gen refs:
   - `.venv/bin/python scripts/podcast_generate_images.py projects/<slug>/podcast.json --characters-only`
3. Gắn `character_refs` cho từng scene cần đồng nhất.
4. Gen cảnh:
   - `.venv/bin/python scripts/podcast_generate_images.py projects/<slug>/podcast.json --shots-only --force`

## Mật độ cảnh

| Độ dài episode | Số cảnh gợi ý |
|----------------|---------------|
| 3–5 phút | 15–25 |
| 5–10 phút | 25–45 |
| 10–15 phút | 45–70 |

~1 cảnh mỗi 8–12 giây thoại hoặc khi ý / bối cảnh chuyển.

## `alignment.json` ví dụ

```json
{
  "audio": "audio/narration.mp3",
  "language": "vi",
  "model": "small",
  "narration_chars": 4520,
  "scenes": [
    {
      "id": "scene_01",
      "text": "Chào các bạn...",
      "start_ms": 0,
      "end_ms": 8420,
      "duration_ms": 8420
    }
  ]
}
```

## Phụ đề (`subtitles`)

Burn-in khi render MP4 — không vẽ chữ trong ảnh Gemini.

| Khóa | Mặc định | Ý nghĩa |
|------|----------|---------|
| `enabled` | `true` | Bật/tắt sub |
| `font_file` | `assets/fonts/ZenMaruGothic-Regular.ttf` | TTF trong repo hoặc project |
| `font_name` | `Zen Maru Gothic` | Tên font trong ASS |
| `font_size` | `54` | Cỡ chữ burn-in (1080×1920) |
| `subtitle_mode` | `karaoke_soft` | Cả câu + `\kf` highlight; `static` = sub tĩnh |
| `highlight_color` | `#FFF8E7` | Màu từ đã đọc (ASS Secondary) |
| `primary_alpha` | `40` | ~75% opacity chữ chưa đọc |
| `one_sentence_per_cue` | `true` | Mỗi lần chỉ hiện **một câu** |
| `max_chars_per_line` | `26` | Xuống dòng trong cue — tránh tràn ngang |
| `max_lines` | `4` | Tối đa 4 dòng mỗi cue |
| `color` | `#FFFFFF` | Chữ trắng |
| `outline_width` | `2` | Viền mỏng (không hộp nền) |
| `position` | `center_lower` | Giữa-hơi-thấp |
| `margin_v_ratio` | `0.4` | Từ đáy khung (9:16) |

**Pipeline:** `scenes[].text` → `split_subtitle_sentences()` → `subtitle_cues[]` trong `timeline.json` (thời gian theo `speech_ms` cảnh) → nhiều dòng `Dialogue` ASS.

**Làm sạch hiển thị:** bỏ `\`; `–`/`—`/`-` giữa cụm → `, ` (không đổi text gửi TTS).

Cảnh: `text` → sub; override bằng `subtitle` nếu khác thoại TTS.
