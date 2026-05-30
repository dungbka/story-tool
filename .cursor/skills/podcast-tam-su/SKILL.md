---
name: podcast-tam-su
description: >-
  Produces vertical 9:16 podcast tâm sự videos: Shinkai landscape-first anime
  (poetic/melancholic scenery, distant figures — not face close-ups every shot),
  four voice variants (2× Leda + 2× Sulafat), forced alignment, MP4 with motion
  and burn-in subtitles. Sheet tasks: read script1–3; Description must name script; generate one TikTok caption.
  Use when the user asks for video podcast tâm sự, YouTube podcast vertical, or this podcast pipeline.
---

# Video podcast tâm sự YouTube (9:16)

## Mục tiêu bắt buộc

- **1080p dọc**: `aspect_ratio` **9:16**, xuất **1080×1920** (Shorts / Reels / TikTok).
- **Nhân vật đồng nhất**: tạo **character reference** trong `characters/` trước khi gen cảnh; cảnh dùng `character_refs` + `--reference`.
- **Ảnh hoạt hình**: Vertex **Gemini Image API** — Shinkai **landscape-first** (phong cảnh thơ / buồn), không cận mặt mọi cảnh.
- **4 video / chủ đề (voice A/B)**: mỗi topic xuất **4 MP4** — **2 lần TTS `Leda`** + **2 lần `Sulafat`** (cùng ảnh/sub/kịch bản; chọn bản nghe tốt nhất vì chất lượng TTS không đều giữa các lần gọi API).
- **Đồng bộ chính xác**: **forced alignment** (stable-ts / Whisper) map `scenes[].text` → `start_ms` / `end_ms` trên file audio duy nhất.
- **Xuất video**: ghép ảnh + audio qua `story_render_mp4.py` — **macOS: `--hw-encode`** (`h264_videotoolbox`).
- **Motion nhẹ**: Ken Burns + **zoom chậm** + **drift** trên ảnh tĩnh — luân phiên giữa các cảnh; mặc định `zoom_slow` ~4.5%.
- **Phụ đề burn-in**: chữ trắng, **nền trong suốt**, font **Zen Maru Gothic** cỡ ~54, vị trí giữa khung / hơi thấp hơn giữa — mặc định bật khi render MP4.

## Khác pipeline kể chuyện cho bé

| | Kids story | Podcast tâm sự |
|---|------------|----------------|
| TTS | Mỗi line / shot một file | **Một file** narration |
| Timeline | ffprobe từng clip audio | **Forced align** → cắt theo cảnh |
| Nhân vật | Character sheet + ref | Thường **một host** hoặc minh họa cảnh (không bắt buộc ref) |
| Tone | Cổ tích trẻ em | Tâm sự, chia sẻ, podcast ấm |

## Chuẩn bị (một lần)

```bash
cp .env.example .env   # GOOGLE_CLOUD_PROJECT + GEMINI_IMAGE_*
bash scripts/setup_venv.sh
bash scripts/setup_podcast_venv.sh   # stable-ts cho forced alignment
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

`.env` ảnh (Vertex Gemini Image — không Imagen, không `GEMINI_API_KEY` AI Studio):

```env
GOOGLE_CLOUD_PROJECT=your-project-id
GEMINI_IMAGE_LOCATION=global
GEMINI_IMAGE_MODEL=gemini-3.1-flash-image-preview
GEMINI_IMAGE_SIZE=1K
```

Forced alignment (tùy chọn override):

```env
WHISPER_ALIGN_MODEL=small   # small | medium | large-v3 — medium tốt hơn cho tiếng Việt
```

Python: `.venv/bin/python` · Cần **ffmpeg** trên PATH.

## Cấu trúc project

```
projects/<podcast_slug>/
  podcast.json         # kịch bản + visual_style + gemini_tts (nguồn sự thật)
  narration.txt        # (tùy chọn) text gửi TTS
  characters/          # character references — gen **một lần** / topic
  scenes/              # ảnh cảnh — gen **một lần** / topic
  variants/            # audio/timeline trung gian (TTS, align)
    leda-1/audio/ …
  output/              # **folder chung** — 4 MP4 deliverable / chủ đề
    task-010-leda-1.mp4
    task-010-leda-2.mp4
    task-010-sulafat-1.mp4
    task-010-sulafat-2.mp4
    final.mp4          # (legacy) bản Despina đơn — có thể xóa sau khi chọn variant
```

Mẫu variant: [podcast_voice_variants.default.json](podcast_voice_variants.default.json)

Mẫu: [templates/podcast.example.json](../../../templates/podcast.example.json)

### Giọng mặc định kênh (podcast tâm sự)

Copy block `gemini_tts` từ [podcast_gemini_tts.default.json](podcast_gemini_tts.default.json) vào mọi `podcast.json` mới (trừ khi episode cần giọng khác).

| Trường | Giá trị |
|--------|---------|
| `voice` (production) | **`Leda`** ×2 + **`Sulafat`** ×2 — xem **4 video / chủ đề** |
| `voice` (mẫu task-008) | `Despina` — chỉ tham chiếu nghe thử |
| `model` | `gemini-2.5-pro-tts` |
| `speaking_rate` | `0.96` |
| `prompt` | Xem `podcast_gemini_tts.default.json` |

Mẫu tham chiếu đã chọn (task-008): `tasks/task-008/samples_all_voices_regional_pro/female_hanoi_despina.mp3`

## Task Google Sheet — chọn kịch bản (`script1`–`script3`)

Khi làm **task tạo video** trên tab `AI task` (skill `story-sheet-tasks`), sheet có thể đã có **3 kịch bản** ở cột **`script1`**, **`script2`**, **`script3`** (thường sau human duyệt script — Status **`REVIEW_SCRIPT_DONE`**; trước đó `SCRIPT_REVIEW_WAITING` từ `tiktok-script-writer`).

1. `scripts/sheets_client.py get task-####` — đọc `description`, `script1`, `script2`, `script3`.
2. **Chọn biến thể:** cột **Description** phải chỉ định dùng kịch bản nào — ví dụ `script1`, `script 2`, `kịch bản 3`, `dùng script2`.
3. **Description không chỉ định** → **dừng**, hỏi user chọn `script1` / `script2` / `script3` (`ask` trên sheet hoặc hỏi trong chat). **Không** tự chọn.
4. Cột script đã chọn **trống** → báo / `ask` (có thể chưa viết script).
5. Nội dung script đã chọn = đầu vào **Bước 1–2** (đọc kịch bản → chia cảnh → `podcast.json` + `narration`).
6. **Caption TikTok (1 caption)** — sau khi đã chốt script (mục dưới); ghi cột **`caption`** trên sheet.

---

## Caption TikTok (1 caption — sau khi chốt script)

Chỉ tạo **một** caption cho kịch bản đã chọn (`script1` / `script2` / `script3`). Không tạo ở bước viết 3 script (`tiktok-script-writer`).

**Khi nào:** ngay sau mục **Task Google Sheet — chọn kịch bản** (Description đã chỉ định script và cột script không trống). Chạy **trước** chia cảnh / `podcast.json` nếu caption còn trống.

**Phong cách:** ngắn, tự nhiên, tâm sự đêm khuya; buồn nhẹ / tiếc nuối / cô đơn / healing / yêu đơn phương; 1 hook relatable; có thể `…`; emoji tối thiểu; hashtag tham khảo `#podcast #yeuthuong #tamsu #tinhyeu #chiatay #xuhuong #fyp #viral`; vibe *Your Name* / *5cm/s*, suy nghĩ 2h sáng. Không copy hook đầu kịch bản.

```bash
# Đọc script từ sheet (theo Description) + ghi cột caption
.venv/bin/python scripts/podcast_caption_write.py --task-id task-010

# Chỉ in caption (không ghi sheet)
.venv/bin/python scripts/podcast_caption_write.py --task-id task-010 --no-sheet

# Ghi tay
.venv-sheets/bin/python scripts/sheets_client.py write-caption task-010 "Có những người… chỉ phù hợp để gặp vào mùa hè. #tamsu #fyp"
```

Lưu artifact (tùy chọn): `tasks/task-####/caption.txt`

---

## Quy trình (mỗi chủ đề)

```
- [ ] 0. Sheet: chọn script1|2|3 (Description) → caption TikTok (1) → cột caption
- [ ] 1. Đọc kịch bản / brief tâm sự
- [ ] 2. Chia cảnh + viết podcast.json (+ motion luân phiên)
- [ ] 3. Character references (một lần / topic)
- [ ] 4. Ảnh cảnh (một lần / topic)
- [ ] 4b. Polish pause: podcast_polish_narration.py --apply
- [ ] 5–8. Voice variants → MP4: podcast_render_variants.py --hw-encode --polish
      (4× Gemini; hoặc thủ công TTS → align → timeline → render)
- [ ] 9. Human chọn 1 trong các variant (hoặc mix) trước khi upload
```

### Voice variants — Gemini ×4

**Vì sao nhiều bản:** Gemini TTS mỗi lần gọi có thể khác nhau (nhịp, cảm xúc, độ “tự nhiên”) dù cùng prompt — gen **2 take / voice** để reviewer chọn bản tốt nhất.

| Variant ID | Provider | Voice | Output (folder chung) |
|------------|----------|-------|------------------------|
| `leda-1` | Gemini | Leda | `output/task-010-leda-1.mp4` |
| `leda-2` | Gemini | Leda | `output/task-010-leda-2.mp4` |
| `sulafat-1` | Gemini | Sulafat | `output/task-010-sulafat-1.mp4` |
| `sulafat-2` | Gemini | Sulafat | `output/task-010-sulafat-2.mp4` |

Prefix **`task-####-`** lấy từ (theo thứ tự): `--task-id`, field `task_id` trong `podcast.json`, hoặc auto quét `tasks/task-*/spec.md|result.json` khớp `projects/<slug>/`.

**Một lần / topic:** ảnh (`characters/`, `scenes/`), `podcast.json` text, polish, motion, sub.  
**Mỗi variant:** TTS + align + timeline + render (`gemini_tts.voice` theo variant).  
**Rate limit TTS:** mặc định nghỉ **15s** trước mỗi variant thứ 2+ (`--tts-delay 15`; `0` = tắt).

> **ElevenLabs (tạm ẩn):** không nằm trong `podcast_voice_variants.default.json`. Script vẫn có (`podcast_tts_synthesize.py --provider elevenlabs`, `elevenlabs_tts_synthesize.py`). Bật lại: thêm variant từ [podcast_voice_variants.with_elevenlabs.json](podcast_voice_variants.with_elevenlabs.json) vào default, hoặc `--variants-file` / `--variant elevenlabs-1`. Chi tiết key/proxy: xem `.env.example` và mục cũ trong git history skill.

```bash
# Sau khi có podcast.json + (tuỳ chọn) đã polish
.venv/bin/python scripts/podcast_render_variants.py projects/<slug>/podcast.json \
  --polish --hw-encode

# Chỉ render lại voice (ảnh có sẵn):
.venv/bin/python scripts/podcast_render_variants.py projects/<slug>/podcast.json \
  --skip-images --hw-encode

# Một variant:
.venv/bin/python scripts/podcast_render_variants.py projects/<slug>/podcast.json \
  --variant leda-1 --skip-images --hw-encode
```

Cấu hình variant: [podcast_voice_variants.default.json](podcast_voice_variants.default.json) (4 Gemini). ElevenLabs (khi bật): [podcast_voice_variants.with_elevenlabs.json](podcast_voice_variants.with_elevenlabs.json).

**Sheet `Task_Result`:** ghi đủ đường dẫn MP4 các variant (hoặc variant được chọn sau review).

---

## Quy trình chi tiết 8 bước (assets chung)

### Bước 1 — Đọc kịch bản hoặc yêu cầu

- **Task sheet:** áp dụng mục **Task Google Sheet — chọn kịch bản** + **Caption TikTok** ở trên trước khi chia cảnh / `podcast.json`.
- Chủ đề tâm sự, độ dài (~3–15 phút), tone (ấm, trầm, vui…).
- **Format cố định**: dọc **9:16**, 1080×1920.
- Phong cách hoạt hình user yêu cầu → ghi vào `visual_style`.
- Tạo `projects/<podcast_slug>/`.

### Bước 2 — Chia cảnh + `podcast.json`

Đọc toàn bộ kịch bản, chia **cảnh** (~5–15 giây thoại / cảnh; đổi ảnh khi ý chuyển):

| Trường | Nội dung |
|--------|----------|
| `aspect_ratio` | `"9:16"` (bắt buộc pipeline này) |
| `width`, `height` | `1080`, `1920` |
| `visual_style` | `base`, `animation_style`, `moods{}`, `shot_direction_default` |
| `gemini_tts` | `model`, `voice`, `prompt`, `speaking_rate`, … |
| `narration` | Toàn văn gửi TTS — **phải khớp** ghép `scenes[].text` (hoặc để trống để tool tự ghép) |
| `scene_join` | Khoảng nối giữa cảnh khi ghép text: `" "` hoặc `"\n\n"` (mặc định một dòng trống) |
| `motion_default` | Motion mặc định mọi cảnh — xem **Motion nhẹ** bên dưới |
| `characters[]` | `id`, `name`, `visual_prompt`, `image` (vd `characters/host.png`) |
| `scenes[]` | `id`, `title`, `text`, `mood`, `image`, `image_prompt`, tùy chọn `camera`, `action`, `expression`, `character_refs`, **`motion`** |

**Quy tắc `text` mỗi cảnh**

- Là đoạn thoại **liên tục** trong narration — không tóm tắt, không thêm/bớt từ so với TTS.
- Dùng dấu câu tự nhiên; cảnh cuối có thể kết thúc bằng `...` hoặc `.`.
- Mỗi cảnh một `image_prompt` — **minh họa cảm xúc qua phong cảnh** (xem **Framing Shinkai landscape-first**); không chèn chữ bằng ffmpeg.

**Framing Shinkai — landscape-first (bắt buộc kênh)**

Phong cách *Your Name* / *5 Centimeters Per Second* nhưng **ưu tiên đẹp phong cảnh, thơ mộng, nuối tiếc** — không phải podcast cận mặt host.

| Tỷ lệ gợi ý | Kiểu shot | Ví dụ |
|-------------|-----------|--------|
| **~50%** | Pure environment — không người hoặc chỉ bóng rất nhỏ | Cửa sổ mưa, ga tàu trống, đường ray hoàng hôn, cầu treo trong sương |
| **~35%** | Figure xa / lưng / silhouette / hai người lướt qua | Quay lưng trên đê, hai silhouette đi ngược chiều, đứng nhìn skyline |
| **~15%** tối đa | Medium xa — thấy người nhưng **không** close-up mặt | Toàn thân nhỏ giữa khung, nhìn ngang / xuống, không nhìn camera |

**Luôn tránh trong `image_prompt` / `camera`:** `close-up`, `medium close-up`, `portrait`, `face focus`, `looking at viewer`, `host centered`, `podcast thumbnail`.

**Ưu tiên:** `wide shot`, `extreme wide`, `establishing shot`, `back view`, `silhouette`, `figures passing`, `small figure in vast sky`, `environmental storytelling`, `melancholic`, `wistful`, `5 Centimeters Per Second railway mood`.

**`character_refs`:** dùng khi cần khóa outfit/tóc trên figure nhỏ hoặc lưng — **không** bắt buộc mọi cảnh. Cảnh thuần phong cảnh → bỏ `character_refs` hoặc `[]`.

**`camera` / `action` / `expression`:** mô tả bối cảnh & chuyển động (mưa, gió, tàu đi qua); `expression` có thể là mood không gian (`lonely dusk`) thay vì nét mặt.

**`visual_style` cho podcast tâm sự** — **Makoto Shinkai landscape-first** (*Your Name*, *5cm/s*): bầu trời chi tiết, magic hour, mưa, ga/cầu/đường phố — **cảm xúc qua không gian**. Xem [reference.md](reference.md).

**Cover** (`scene_00`, tùy chọn): ảnh title + vài giây mở đầu; `text` ngắn giới thiệu chủ đề.

### Bước 3 — Character references (Gemini)

Tạo ảnh reference nhân vật trung tính để khóa face/hair/costume — **riêng từng project / task**, không dùng chung file giữa các câu chuyện.

```bash
.venv/bin/python scripts/podcast_generate_images.py projects/<slug>/podcast.json --characters-only
```

**Ánh xạ task → project (ví dụ):**

| Task | Project |
|------|---------|
| task-010 | `projects/nen-tiep-tuc-hay-dung-lai/` |
| task-011 | `projects/co-nen-yeu-ban-than/` |
| task-012 | `projects/moi-quan-he-khong-ten/` |
| task-013 | `projects/tinh-yeu-tuoi-hoc-tro/` |

Quy tắc:

- Mỗi `characters[i]` cần có `id`, `visual_prompt`, `image` path trong **cùng** `projects/<slug>/characters/`.
- **`visual_prompt` khác nhau theo chủ đề episode** (tuổi, tóc, trang phục, vibe) — cùng một mô tả chung cho mọi task → mọi video trông một người.
- **Không** copy `host.png` (hay ref khác) từ project A sang project B.
- `visual_prompt` mô tả ngoại hình cố định, **không** mô tả hành động.
- `visual_style.character_sheet_suffix` (nếu có) nên nhấn mạnh pose trung tính.
- Sau khi đổi `visual_prompt` hoặc style: `--characters-only --force` rồi gen lại cảnh `--force`.

### Bước 4 — Ảnh cảnh (Gemini + refs)

Batch từ `podcast.json`:

```bash
.venv/bin/python scripts/podcast_generate_images.py projects/<slug>/podcast.json
# ép tạo lại: --force
# override: --aspect-ratio 9:16 --image-size 1K
# chỉ cảnh: --shots-only
```

Một ảnh thử:

```bash
.venv/bin/python scripts/vertex_gemini_image_generate.py \
  "Vertical 9:16 cozy 2D animated illustration, warm podcast mood, ..." \
  -o projects/<slug>/scenes/scene_01.png \
  --aspect-ratio 9:16 --image-size 1K
```

Checklist prompt ảnh:

1. Có **Vertical 9:16** / composition suffix từ `visual_style`.
2. `animation_style` nhất quán mọi cảnh.
3. **Landscape-first:** ≥1 cảnh thuần phong cảnh (không người); không quá 1 cảnh có mặt rõ / cận.
4. Không yêu cầu text trong ảnh (trừ cover nếu Gemini vẽ title).
5. `mood` khớp tone — thơ / buồn / nuối tiếc qua ánh sáng và không gian.
6. `character_refs` chỉ khi figure cần khóa costume; wide/back/silhouette vẫn được ref identity-only.

#### Tips giảm cảm giác "AI" cho hình/video

- **Shinkai landscape-first:** bầu trời và nền chiếm 60–80% khung; người nhỏ hoặc lưng quay — giống *5cm/s* hơn avatar podcast.
- Ưu tiên anime cinematic; giữ phong cách đồng nhất toàn video.
- Consistency qua **outfit / màu áo / silhouette**, không cần mặt mọi cảnh.
- Ánh sáng cinematic (sunset, rain, backlight, lens flare nhẹ), tránh HDR gắt.
- Framing phim: **wide**, **back shot**, **silhouette**, **figures crossing paths** — hạn chế nhìn thẳng camera.
- Chi tiết đời thường trong cảnh: ga tàu, vé, ô, xe đạp, ly trà trên lan can — không cần cầm mic podcast.
- Motion: `zoom_slow`, `drift`, `pan_*` — xem **Motion nhẹ**.
- Mục tiêu: **ký ức / nỗi nhớ anime**, không thumbnail TikTok cận mặt.

### Bước 5 — Voice (×4 variant / topic)

**Một API call / variant** — giữ consistency *trong* một file MP4; gen 4 file để chọn bản hay nhất.

```bash
.venv/bin/python scripts/podcast_render_variants.py projects/<slug>/podcast.json --hw-encode
```

Hoặc từng variant:

```bash
.venv/bin/python scripts/podcast_tts_synthesize.py projects/<slug>/podcast.json \
  --voice Leda -o projects/<slug>/variants/leda-1/audio/narration.mp3
```

| Vai podcast | Voice production | Ghi chú |
|-------------|------------------|---------|
| Nữ tâm sự (kênh) | **`Leda`** ×2, **`Sulafat`** ×2 | Bắt buộc 4 variant / topic |
| Tham chiếu nghe | `Despina` | task-008 sample only |
| Nữ ấm khác | `Kore` | Chỉ khi user yêu cầu đổi roster |
| Nam trầm | `Charon`, `Orus` | Episode nam |

Model: **`gemini-2.5-pro-tts`** (user: “2.5 pro preview tts”). Nhanh hơn: `gemini-2.5-flash-tts` (chất lượng thấp hơn).

#### Kịch bản + giọng bớt đều đều (bớt cảm giác AI)

**Hai lớp:** (1) chữ trong `scenes[].text` / `narration` — Gemini TTS đọc đúng ký tự đó; (2) `gemini_tts.prompt` — hướng dẫn cách đọc.

**1. Chỉnh kịch bản (quan trọng nhất)**

| Kỹ thuật | Ví dụ |
|----------|--------|
| `…` hoặc `...` | `Rồi tự dưng… mình có cảm giác lạ.` |
| Xuống dòng `\n` | Cụm ngắn một nhịp thở (TTS + sub đều dùng cùng text) |
| Câu ngắn, hỏi nhẹ | `Liệu có nên không…?` thay vì câu dài một mạch |
| Tránh văn viết | Không "Do đó", "Tuy nhiên" liên tục — nói như chat |

Ví dụ **trước / sau**:

```
Trước: Đôi khi câu trả lời không cần phải quá phức tạp đâu. Chỉ cần lắng nghe thật kỹ tiếng lòng mình thôi.

Sau:  Đôi khi… câu trả lời không cần phức tạp đâu.
Chỉ cần lắng nghe…
tiếng lòng mình thôi.
```

**Polish tự động (Gemini):** sau khi có `podcast.json`, trước TTS:

```bash
.venv/bin/python scripts/podcast_polish_narration.py projects/<slug>/podcast.json --dry-run
.venv/bin/python scripts/podcast_polish_narration.py projects/<slug>/podcast.json --apply
```

Rồi TTS lại: `podcast_tts_synthesize.py` → align → timeline → render.

**2. `gemini_tts.prompt`** — copy từ `podcast_gemini_tts.default.json` (nữ Hà Nội, tâm sự đêm TikTok, close-mic 24–28, medium-slow, dừng ở `…`/xuống dòng, không theatrical).

**3. Thông số**

- `speaking_rate` **0.92–0.96** (chậm hơn = dễ có nhịp; mặc định **0.96**).
- Model **`gemini-2.5-pro-tts`** (expressive hơn flash).

**Không** tách text TTS khác text sub — `scenes[].text` ghép = narration = sub burn-in (một nguồn sự thật).

#### Tips khác

- Emotion tiết chế; không lạm dụng `!`.
- Không clean audio quá mức; ambience nền nhẹ giúp bớt cảm giác slideshow.

### Bước 6 — Forced alignment

Map từng `scenes[].text` → timestamp trên `audio/narration.mp3`:

```bash
.venv/bin/python scripts/podcast_forced_align.py projects/<slug>/podcast.json \
  --audio projects/<slug>/audio/narration.mp3 \
  -o projects/<slug>/audio/alignment.json
```

Tool dùng **stable-ts** (`model.align(audio, narration_text, language='vi')`), sau đó tìm ranh giới từng cảnh theo chuỗi từ đã align.

Nếu lệch cảnh: kiểm tra `scenes[].text` có khớp 100% narration; thử `WHISPER_ALIGN_MODEL=medium`; chỉnh `scene_join`.

### Bước 7 — Timeline

```bash
.venv/bin/python scripts/podcast_timeline_build.py projects/<slug>/podcast.json
```

Đọc `alignment.json`, cắt slice audio từng cảnh (ffmpeg), ghi `timeline.json` tương thích `story_render_mp4.py`.

Tùy chọn: `scene_tail_ms` (pad cuối cảnh, mặc định 400), `scene_gap_ms` (mặc định 0 — podcast liền mạch).

### Bước 8 — Xuất MP4 (+ motion nhẹ)

```bash
.venv/bin/python scripts/story_render_mp4.py projects/<slug>/timeline.json --hw-encode
```

macOS: **`--hw-encode`** → `h264_videotoolbox`. Linux/Windows: bỏ flag (dùng `libx264`) hoặc `STORY_VIDEO_CODEC=libx264`.

#### Motion nhẹ trên ảnh (Ken Burns + zoom chậm + drift)

Ảnh tĩnh animate bằng ffmpeg **zoompan**. **Luân phiên** `type` giữa các cảnh liên tiếp — tránh lặp cùng một chuyển động.

**Cấp project** (`podcast.json`):

```json
"motion_default": { "type": "zoom_slow", "amount": 0.045 }
```

**Per scene** (override):

```json
"motion": { "type": "drift", "amount": 0.04 }
```

| `type` | Hiệu ứng | Gợi ý dùng |
|--------|----------|------------|
| `zoom_in` | Ken Burns — phóng to chậm vào giữa | Chi tiết nền / điểm nhấn trong khung rộng |
| `zoom_slow` | Zoom **chậm hơn** `zoom_in` (~55% biên độ) | **Mặc định** podcast tâm sự |
| `drift` | Zoom nhẹ + **trôi** chéo (Drift Motion) | Cảnh suy tư, đêm khuya, Shinkai sky |
| `zoom_out` | Thu nhỏ từ gần | Kết cảnh, mở rộng không gian |
| `pan_left` / `pan_right` | Trượt ngang nhẹ | Ga tàu, đường phố, cầu |
| `pan_up` / `pan_down` | Trượt dọc nhẹ | Bầu trời Shinkai |
| `none` | Ảnh đứng yên | Cover hoặc motion gây mỏi mắt |

- `amount`: 0.04–0.08 podcast. `zoom_slow` / `drift`: **0.04–0.05**. Trên 0.10 dễ lộ viền đen.
- **Luân phiên gợi ý** 5 cảnh landscape: `zoom_slow` → `drift` → `pan_up` → `drift` → `zoom_slow`.
- Timeline variant: `podcast_timeline_build.py --work-dir variants/leda-1` (ảnh vẫn từ project root qua `assets_root`).

Tắt motion: `"motion_default": { "type": "none" }`.

#### Phụ đề (subtitle burn-in)

Mặc định **bật** khi render. Nguồn: `scenes[].text` (hoặc `scenes[].subtitle` nếu override).

**Chế độ mặc định 9:16:** `subtitle_mode: "karaoke_soft"` — cả câu hiện ngay, highlight từ trái sang phải (`\kf`), fade `\fad(120,120)`, không bounce/scale.

1. **Một câu / cue** — `one_sentence_per_cue: true`.
2. **Không ký tự thừa** — bỏ `\` lạ; gạch ngang câu → `, ` trên màn hình.
3. Timing từng từ: `alignment.json` → `words[]` (stable-ts) hoặc chia đều trong cue (proportional).

`podcast_forced_align.py` → `podcast_timeline_build.py` (ghi `subtitle_cues` + `words`) → `story_render_mp4.py`.

**Style mặc định (podcast tâm sự)**

| Thuộc tính | Giá trị |
|------------|---------|
| Mode | `karaoke_soft` (`static` = sub tĩnh) |
| Font / cỡ | Zen Maru Gothic **54** |
| Chưa đọc / đã đọc | Trắng ~75% / kem `#FFF8E7` |
| Viền | `#333333`, width **1** |

```json
"subtitles": {
  "subtitle_mode": "karaoke_soft",
  "font_size": 54,
  "primary_alpha": "40",
  "highlight_color": "#FFF8E7",
  "outline_color": "#333333",
  "fade_in_cs": 120,
  "fade_out_cs": 120,
  "min_kf_cs": 10,
  "one_sentence_per_cue": true
}
```

Tắt sub: `"enabled": false`. Sub tĩnh: `"subtitle_mode": "static"`.

---

## Hard stops

- **Không** cận mặt / portrait mọi cảnh — **landscape-first Shinkai**: ~50% thuần phong cảnh, ~35% lưng/silhouette/xa, tối đa ~15% medium xa; tránh `close-up`, `looking at viewer`, mic podcast nổi bật trong `image_prompt`/`camera`.
- **Không** dùng chung file `characters/*.png` giữa các project/task — mỗi episode gen ref riêng trong `projects/<slug>/characters/`.
- **Không** TTS từng cảnh riêng — phá consistency *trong* một variant.
- **Bắt buộc** 4 variant voice (`leda-1`, `leda-2`, `sulafat-1`, `sulafat-2`) / chủ đề mới — trừ user yêu cầu bản đơn.
- **Không** Imagen / `GEMINI_API_KEY` AI Studio cho ảnh — chỉ Vertex Gemini Image.
- `scenes[].text` ghép lại **phải bằng** text đã gửi TTS (sau normalize khoảng trắng).
- Ảnh + video cùng **9:16** 1080×1920.

## Kiểm tra chất lượng

1. Nghe full `narration.mp3` — giọng đều, không đứt tone giữa cảnh.
2. Preview vài điểm chuyển cảnh — ảnh đổi đúng lúc câu bắt đầu.
3. **Ảnh landscape-first:** phong cảnh / bầu trời chiếm đa số khung; không cận mặt liên tục; có cảnh không người hoặc lưng/silhouette.
4. `alignment.json`: không overlap âm, không gap > 500ms giữa cảnh (trừ khi cố ý).
5. MP4: 1080×1920, không viền đen sai tỷ lệ.
6. Motion: chuyển cảnh mượt, không giật; zoom không lộ viền đen.
7. Sub: karaoke_soft — một câu/cue, `\kf` mượt, Zen Maru 54; không `\` lạ.

## Xử lý lỗi

| Lỗi | Cách xử lý |
|-----|------------|
| ADC / quota | `gcloud auth application-default login` + quota project |
| TTS quá dài / timeout | Chia kịch bản thành episode ngắn hơn (~10 phút); tăng timeout trong script nếu cần |
| Align lệch cảnh | So khớp `narration` vs scenes; `WHISPER_ALIGN_MODEL=medium`; kiểm tra dấu câu |
| stable-ts chưa cài | `bash scripts/setup_podcast_venv.sh` |
| Gemini 429 ảnh | Tăng `--delay` trong `podcast_generate_images.py` |
| Preview MP4 đen | VLC/QuickTime; kiểm tra `timeline.json` duration > 0 |

## Tools

| Việc | Script |
|------|--------|
| Ảnh Gemini (Vertex) | `scripts/vertex_gemini_image_generate.py` |
| Ảnh batch podcast | `scripts/podcast_generate_images.py` |
| Polish pause | `scripts/podcast_polish_narration.py` |
| Caption TikTok (1) | `scripts/podcast_caption_write.py` |
| **4 voice variants** | `scripts/podcast_render_variants.py` |
| TTS (một variant) | `scripts/podcast_tts_synthesize.py` (`--voice`) |
| TTS low-level | `scripts/gemini_tts_synthesize.py` |
| Forced alignment | `scripts/podcast_forced_align.py` |
| Timeline | `scripts/podcast_timeline_build.py` |
| MP4 + motion + sub | `scripts/story_render_mp4.py` |
| Phụ đề ASS | `scripts/story_subtitles.py` |
| Motion presets | `scripts/story_motion.py` |
| Font Zen Maru Gothic | `assets/fonts/README.md` |
| Tỷ lệ / kích thước | `scripts/story_format.py` |

Chi tiết prompt & schema: [reference.md](reference.md)
