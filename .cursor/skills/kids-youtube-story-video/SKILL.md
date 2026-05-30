---
name: kids-youtube-story-video
description: >-
  Produces kids YouTube storytelling videos from a story or brief: detailed
  script, consistent character art (Vertex Gemini image), per-character Gemini
  TTS voices with delivery prompts, scene images with references, scene audio,
  timeline, and MP4 export. Sheet tasks: read script1–3 from Google Sheet;
  Description must name which script to use—ask user if missing.
  Use when the user asks for video kể chuyện cho bé, YouTube story video,
  children's story animation, or this story pipeline.
---

# Video kể chuyện YouTube cho bé

## Mục tiêu bắt buộc

- **Nhân vật đồng nhất**: mỗi nhân vật có **character sheet** trung tính (`characters/`); cảnh dùng `--reference` theo `character_refs` + prompt Gemini (không copy pose từ ref).
- **Pose & biểu cảm theo cảnh**: mỗi shot bắt buộc có `camera`, `action`, `expression` — khác nhau giữa các cảnh; ref chỉ giữ mặt/trang phục.
- **Giọng riêng từng nhân vật**: mỗi `character_id` một **Gemini TTS** voice + **`prompt`** delivery khớp tính cách và tone truyện.
- **Bối cảnh đồng nhất**: `visual_style` + `mood` trong `script.json`; `story_generate_images.py` ghép vào prompt.
- **Tỷ lệ khung hình**: hỗ trợ **16:9** (YouTube ngang) và **9:16** (Shorts / TikTok / Reels); ảnh + video cùng tỷ lệ.

## Tỷ lệ khung hình (16:9 vs 9:16)

Chọn **một** format khi bắt đầu project; ghi vào `script.json`:

| `aspect_ratio` | Video xuất (`width`×`height`) | Nền tảng |
|----------------|-------------------------------|----------|
| `16:9` (mặc định) | 1920×1080 | YouTube ngang |
| `9:16` | 1080×1920 | YouTube Shorts, TikTok, Reels |

```json
{
  "aspect_ratio": "9:16",
  "width": 1080,
  "height": 1920,
  "output": "output/final_vertical.mp4"
}
```

- `story_generate_images.py` đọc `aspect_ratio` → Gemini `--aspect-ratio 9:16` cho **cả character sheet và scene**.
- `story_timeline_build.py` / `story_render_mp4.py` dùng `width`/`height` (tự khớp preset nếu chỉ có `aspect_ratio`).
- Prompt ảnh: dùng **Vertical 9:16** trong `image_prompt` (không viết "Wide 16:9" khi làm dọc).
- `shot_direction_default` / `camera`: ưu tiên bố cục dọc (nhân vật giữa khung, chừa chỗ title phía trên).
- Mẫu dọc: [templates/script.example.vertical.json](../../../templates/script.example.vertical.json)
- Override CLI: `story_generate_images.py … --aspect-ratio 9:16`
- Env fallback: `STORY_ASPECT_RATIO=9:16` trong `.env` (khi `script.json` không có `aspect_ratio`).

## Task Google Sheet — chọn kịch bản (`script1`–`script3`)

Khi làm **task tạo video** trên tab `AI task` (skill `story-sheet-tasks`), sheet có thể đã có **3 kịch bản** ở cột **`script1`**, **`script2`**, **`script3`** (thường sau human duyệt script — Status **`REVIEW_SCRIPT_DONE`**; trước đó `SCRIPT_REVIEW_WAITING` từ `tiktok-script-writer`).

1. `scripts/sheets_client.py get task-####` — đọc `description`, `script1`, `script2`, `script3`.
2. **Chọn biến thể:** cột **Description** phải chỉ định dùng kịch bản nào — ví dụ `script1`, `script 2`, `kịch bản 3`, `dùng script2`.
3. **Description không chỉ định** → **dừng**, hỏi user chọn `script1` / `script2` / `script3` (`ask` trên sheet hoặc hỏi trong chat). **Không** tự chọn.
4. Cột script đã chọn **trống** → báo / `ask` (có thể chưa viết script).
5. Nội dung script đã chọn = đầu vào **Bước 1** (đọc câu chuyện → viết `script.json`).

## Chuẩn bị (một lần)

```bash
cp .env.example .env   # GOOGLE_CLOUD_PROJECT + GEMINI_IMAGE_*
bash scripts/setup_venv.sh
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

`.env` cho ảnh — **chỉ Vertex Gemini Image** (không Imagen, không `GEMINI_API_KEY` AI Studio):

```env
GOOGLE_CLOUD_PROJECT=your-project-id
GEMINI_IMAGE_LOCATION=global
GEMINI_IMAGE_MODEL=gemini-3.1-flash-image-preview
GEMINI_IMAGE_SIZE=1K
```

Python: `.venv/bin/python` — cần **ffmpeg** trên PATH.

**Ảnh (bắt buộc Gemini):** mọi character sheet và scene qua `story_generate_images.py` → `vertex_gemini_image_generate.py` (google-genai + ADC). Mặc định `--image-size 1K` (đủ 1080p). **Không** dùng `vertex_imagen_generate.py` / Imagen API.

## Cấu trúc project mỗi câu chuyện

```
projects/<story_slug>/
  script.json          # kịch bản + gemini_tts + voices (nguồn sự thật)
  gemini_tts_batch.jsonl  # sinh từ script, input batch TTS
  characters/          # character sheet (pose trung tính)
  scenes/              # ảnh từng shot
  audio/
  timeline.json
  output/final.mp4
```

Mẫu ngang: [templates/script.example.json](../../../templates/script.example.json) · Mẫu dọc: [templates/script.example.vertical.json](../../../templates/script.example.vertical.json)

---

## Quy trình 9 bước

```
- [ ] 1. Đọc câu chuyện / yêu cầu
- [ ] 2. Viết kịch bản → script.json (+ visual_style, camera/action/expression mỗi shot)
- [ ] 3. Character sheet (Gemini, không ref)
- [ ] 4. Gán Gemini voice + prompt từng nhân vật → `voices` + `gemini_tts` trong script.json
- [ ] 5. Chia cảnh + shots (2 ảnh/cảnh nếu có thể)
- [ ] 6. Ảnh cảnh (Gemini + ref + pose/expression)
- [ ] 7. TTS
- [ ] 8. timeline.json
- [ ] 9. MP4
```

### Bước 1 — Đọc câu chuyện hoặc mô tả yêu cầu

- **Task sheet:** áp dụng mục **Task Google Sheet — chọn kịch bản** ở trên trước khi viết `script.json`.
- Ngôn ngữ, độ dài (~3–10 phút), độ tuổi, tone.
- **Format:** ngang `16:9` hay dọc `9:16` (Shorts/Reels)?
- Tạo `projects/<story_slug>/` (copy mẫu `script.example.json` hoặc `script.example.vertical.json`).

### Bước 2 — Kịch bản chi tiết

Ghi vào `script.json`:

| Trường | Nội dung |
|--------|----------|
| `aspect_ratio` | `16:9` hoặc `9:16` — **bắt buộc** khi khác mặc định |
| `width`, `height` | 1920×1080 (16:9) hoặc 1080×1920 (9:16) |
| `visual_style` | `base`, `era`, `animation_style`, `character_sheet_suffix`, `character_consistency`, `shot_direction_default`, `moods{}` |
| `characters[]` | `id`, `name`, `visual_prompt` (ngoại hình cố định, **không** mô tả pose cảnh) |
| `gemini_tts` | `model`, `default_prompt` (fallback narrator) |
| `voices{}` | Theo `character_id`: `voice`, `model`, **`prompt`**, `speaking_rate`, … (bước 4) |
| `scenes[]` | `id`, `title`, `mood`, `shots[]` |
| Mỗi `shot` | `image`, `image_prompt`, **`camera`**, **`action`**, **`expression`**, `character_refs`, `lines[]` |
| `lines[]` | `character_id`, `text`, `audio` |

**Cover** (`scene_00`): narrator đọc tên truyện; `image_prompt` có title lettering kid-friendly do **Gemini vẽ trong ảnh** (không chèn chữ bằng ffmpeg).

**Mật độ ảnh**: ~**2 shot/cảnh**; mỗi shot **pose/expression khác nhau**.

**Người dẫn** (`narrator`): không có `image` / không trong `character_refs`.

#### `visual_style` — bắt buộc cho đồng bộ + tránh copy ref

| Khóa | Mục đích |
|------|----------|
| `character_sheet_suffix` | Pose **trung tính** khi tạo sheet (đứng, tay thả, mặt bình thường, nền đơn) |
| `character_consistency` | Cảnh có ref: chỉ giữ identity; **cấm** copy pose/expression/nền từ ref |
| `shot_direction_default` | Fallback nếu shot thiếu camera/action/expression |

Ví dụ `character_consistency` (tiếng Anh trong prompt):

> Reference images are for face, hair, and costume identity only. Do not copy pose, expression, or background from references. Use the shot camera, action, and expression for a new performance.

#### Mỗi shot — viết `action` / `expression` cụ thể

| Trường | Ví dụ tốt | Tránh |
|--------|-----------|--------|
| `camera` | `low angle medium shot, hero on right third` | `same as reference` |
| `action` | `running uphill, cloak flowing, arms pumping` | `standing` (mọi cảnh giống sheet) |
| `expression` | `determined frown, eyes forward` | `neutral` (lặp sheet) |

`image_prompt`: bối cảnh + đạo cụ; **không** lặp lại toàn bộ mô tả pose (đã có ở `action`/`expression`).

### Bước 3 — Character sheet (ảnh gốc nhân vật)

Tool: **`scripts/vertex_gemini_image_generate.py`** — **không** `--reference`.

```bash
# Thay AR=16:9 hoặc 9:16 theo script.json
.venv/bin/python scripts/vertex_gemini_image_generate.py \
  "<visual_prompt + character_sheet_suffix từ visual_style>" \
  -o projects/<slug>/characters/<id>.png \
  --aspect-ratio 9:16 --image-size 1K
```

Quy tắc sheet:

- **Một nhân vật / một ảnh**, full body, **pose trung tính** (đứng, tay thả, mặt hiền).
- **Không** hành động cảnh (không chạy, không đánh nhau) — pose cảnh để bước 6.
- Cùng `visual_style.base` + `animation_style` cho mọi nhân vật.

Batch:

```bash
.venv/bin/python scripts/story_generate_images.py projects/<slug>/script.json --characters-only
# aspect_ratio lấy từ script.json; override: --aspect-ratio 9:16
```

### Bước 4 — Gemini voice + prompt từng nhân vật

**Bắt buộc dùng Gemini TTS** (`scripts/gemini_tts_synthesize.py`). **Không** dùng Chirp3 / `gcp_tts_synthesize.py` cho pipeline story.

Sau khi có `characters[]` (bước 2), với **mỗi** `character_id` có thoại trong `lines[]`:

1. Chọn **voice** (tên ngắn, không prefix `vi-VN-Chirp3-HD-`).
2. Viết **`prompt`** tiếng Anh (hoặc Việt): cách đọc, cảm xúc, nhịp — **bám tính nhân vật + mood truyện** (cổ tích Việt, trẻ em 4–10 tuổi).
3. Gán `speaking_rate`, `volume_gain_db` (và `pitch` nếu API chấp nhận; thường để `0`).

```bash
.venv/bin/python scripts/gemini_tts_synthesize.py list-voices
.venv/bin/python scripts/gemini_tts_synthesize.py list-models
```

| Vai | Voice gợi ý | Gợi ý prompt (rút gọn) |
|-----|-------------|-------------------------|
| Người dẫn | `Leda` (nữ) | **Mặc định project** — xem prompt chuẩn bên dưới |
| Nữ hiền / công chúa | `Kore` | Soft, kind young woman; hopeful and gentle |
| Nữ năng động | `Zephyr` | Lively, bright female; playful but child-safe |
| Nam trẻ / anh hùng | `Orus` | Brave young man; sincere and steady |
| Nam trầm / vua | `Charon` | Dignified mature man; calm authority |
| Nam gian xảo | `Schedar` | Sly adult man; smooth tone, not scary for kids |
| Phản diện / quái | `Fenrir` | Deep fantasy creature; dramatic but not graphic horror |

**Khối `gemini_tts`** (cấp project — model mặc định + prompt fallback cho narrator):

```json
"gemini_tts": {
  "model": "gemini-2.5-pro-tts",
  "default_prompt": "Sweet, warm, and expressive Vietnamese female voice. Fairy tale narrator style, gentle, kind, and enthusiastic. The tone should be magical and whimsical, with clear pronunciation and natural emotional shifts to capture a child's imagination. Medium-slow pace."
}
```

**Mỗi entry trong `voices`** (bắt buộc có `prompt` nếu nhân vật có thoại):

```json
"voices": {
  "narrator": {
    "language": "vi-VN",
    "voice": "Leda",
    "model": "gemini-2.5-pro-tts",
    "prompt": "Sweet, warm, and expressive Vietnamese female voice. Fairy tale narrator style, gentle, kind, and enthusiastic. The tone should be magical and whimsical, with clear pronunciation and natural emotional shifts to capture a child's imagination. Medium-slow pace.",
    "speaking_rate": 0.88,
    "pitch": 0,
    "volume_gain_db": 1,
    "notes": "Nu dan chuyen co tich — copy prompt tu gemini_tts.default_prompt"
  },
  "hero": {
    "language": "vi-VN",
    "voice": "Orus",
    "model": "gemini-2.5-pro-tts",
    "prompt": "Brave honest young Vietnamese hero in a fairy tale. Speak with quiet confidence and kindness.",
    "speaking_rate": 0.93,
    "pitch": 0,
    "volume_gain_db": 1.1
  }
}
```

- `model`: mặc định `gemini-2.5-pro-tts` (chất lượng kể chuyện). Nhiều shot / cần nhanh: `gemini-2.5-flash-tts`.
- Nếu `voices.{id}.prompt` trống → `story_script_to_gemini_tts_batch.py` dùng `gemini_tts.default_prompt`.
- `notes`: ghi chú nội bộ cho AI/human; **không** gửi API (chỉ `prompt` đi vào Gemini TTS).
- Mỗi `character_id` có thoại phải có **voice khác** hoặc **prompt khác** rõ ràng (tránh hai vai nghe giống nhau).

Docs: [Gemini-TTS](https://cloud.google.com/text-to-speech/docs/gemini-tts)

### Bước 5 — Chia cảnh

- `character_refs`: thứ tự = thứ tự `--reference` (tối đa **4** nhân vật / shot với Gemini 3.1).
- `lines` + `ambient` như trước.
- Mỗi shot: **camera + action + expression khác shot trước** nếu cùng nhân vật.

### Bước 6 — Ảnh cảnh (Gemini + reference)

Tool: **`scripts/vertex_gemini_image_generate.py`** với `--reference`.

```bash
.venv/bin/python scripts/vertex_gemini_image_generate.py \
  "Reference image 1 is Son Tinh (identity only). ... Camera: ... Action: ... Expression: ..." \
  --reference projects/<slug>/characters/son_tinh.png \
  --reference projects/<slug>/characters/thuy_tinh.png \
  -o projects/<slug>/scenes/scene_01_shot_a.png \
  --aspect-ratio 9:16 --image-size 1K
```

Batch (khuyến nghị — tự ghép prompt + `--aspect-ratio` từ `script.json`):

```bash
.venv/bin/python scripts/story_generate_images.py projects/<slug>/script.json
# chỉ cảnh:  --shots-only
# ép tạo lại: --force
```

**Checklist trước khi gen cảnh:**

1. Sheet nhân vật đã là pose trung tính?
2. Mỗi shot có `camera`, `action`, `expression` **cụ thể**?
3. `character_consistency` trong `visual_style` đã nói rõ “identity only, new pose”?
4. `action`/`expression` **không** trùng sheet (đứng/neutral mọi cảnh)?

**Nếu ảnh vẫn giống ref:** viết `action`/`expression` mạnh hơn; thử `--thinking-level high`; chỉnh lại sheet cho trung tính hơn.

### Bước 7 — Âm thanh (Gemini TTS)

Đảm bảo bước 4 đã có `gemini_tts` + `voices.*.prompt`.

**Một câu thử:**

```bash
.venv/bin/python scripts/gemini_tts_synthesize.py synthesize \
  --text "Ngày xưa, trong khu rừng xanh có một chú thỏ rất hiền." \
  --prompt "Warm Vietnamese children's storyteller, clear and gentle." \
  --voice Leda --language vi-VN \
  --model gemini-2.5-pro-tts \
  --output projects/<slug>/audio/scene_01_a_narrator.mp3
```

**Batch từ script (khuyến nghị):**

```bash
.venv/bin/python scripts/story_script_to_gemini_tts_batch.py projects/<slug>/script.json
.venv/bin/python scripts/gemini_tts_synthesize.py batch \
  --manifest projects/<slug>/gemini_tts_batch.jsonl
```

Env override: `GEMINI_TTS_MODEL`, `GEMINI_TTS_VOICE`, `GEMINI_TTS_PROMPT`, `GEMINI_TTS_SPEAKING_RATE`.

### Bước 8 — Timeline

```bash
.venv/bin/python scripts/story_timeline_build.py projects/<slug>/script.json
```

### Bước 9 — Xuất MP4 (+ motion nhẹ)

```bash
.venv/bin/python scripts/story_render_mp4.py projects/<slug>/timeline.json
# macOS nhanh: --hw-encode
```

**Motion nhẹ (Ken Burns)** — zoom/pan chậm trên ảnh tĩnh, mặc định `zoom_in` 6%:

```json
"motion_default": { "type": "zoom_in", "amount": 0.06 }
```

Per shot trong `script.json`: `"motion": { "type": "pan_right", "amount": 0.05 }` hoặc `"motion": "none"`.

Types: `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `pan_up`, `pan_down`, `none`. Chi tiết: skill `podcast-tam-su` · `scripts/story_motion.py`.

---

## Hard stops (TTS)

- **Không** dùng `gcp_tts_synthesize.py`, `story_script_to_tts_batch.py`, hay voice `vi-VN-Chirp3-HD-*` trong project story mới.
- Mỗi nhân vật có thoại phải có `voices.{id}.prompt` (hoặc narrator dùng `gemini_tts.default_prompt`).
- Chạy TTS chỉ qua `story_script_to_gemini_tts_batch.py` + `gemini_tts_synthesize.py batch`.

## Kiểm tra chất lượng

1. Sheet vs cảnh: **cùng mặt/trang phục**, **khác pose/biểu cảm**.
2. Voice + **prompt** khác nhau theo `character_id`; narrator ấm, phản diện khác hero.
3. `timeline.json` đủ dài cho thoại.

## Xử lý lỗi

| Lỗi | Cách xử lý |
|-----|------------|
| ADC / quota | `gcloud auth application-default login` + quota project |
| Nhân vật đứng y như sheet | Bổ sung `action`/`expression`; kiểm tra `character_consistency`; sheet trung tính hơn |
| Mặt lệch giữa cảnh | Thêm ref góc khác (nếu có); đổi `GEMINI_IMAGE_MODEL` sang `gemini-3-pro-image-preview`; giữ mô tả costume cố định trong `visual_prompt` |
| Gemini 429 / chậm | Tăng `--delay` trong `story_generate_images.py`; đã dùng `1K` mặc định (đủ Full HD) |
| Preview MP4 đen | `story_render_mp4.py` + VLC/QuickTime |

## Tools

| Việc | Script |
|------|--------|
| Ảnh Gemini (Vertex) | `scripts/vertex_gemini_image_generate.py` |
| Ảnh batch từ script | `scripts/story_generate_images.py` |
| Tỷ lệ / kích thước xuất | `scripts/story_format.py` |
| TTS (Gemini) | `scripts/gemini_tts_synthesize.py` |
| TTS batch từ script | `scripts/story_script_to_gemini_tts_batch.py` |
| Timeline | `scripts/story_timeline_build.py` |
| MP4 + motion | `scripts/story_render_mp4.py` |
| Motion presets | `scripts/story_motion.py` |
