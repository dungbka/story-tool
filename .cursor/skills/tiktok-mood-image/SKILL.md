---
name: tiktok-mood-image
description: >-
  Tạo 4 ảnh tâm trạng TikTok dọc 3:2 từ ảnh viral mẫu: chọn ngẫu nhiên reference trong
  assets/tiktok-mood-refs/, Vertex Gemini Image giữ text + mood, cảnh khác, xóa @user;
  ghi projects/task-####/mood-images/, caption #viral lên cột caption, Status IMAGE_REVIEW_WATTING. Dùng khi user
  yêu cầu ảnh tâm trạng TikTok, mood post, gen ảnh quote tâm sự, hoặc pipeline ảnh TikTok.
---

# TikTok mood image (ảnh tâm trạng dọc 3:2)

## Mục tiêu

- Post **ảnh + text overlay** kiểu tâm trạng viral TikTok (không phải video podcast).
- **Reference:** một ảnh mẫu viral user đã copy vào `assets/tiktok-mood-refs/`.
- **Output:** **4 biến thể** PNG **dọc 3:2** (cao:ngang = 3:2; API Gemini `--aspect-ratio 2:3`) — user chọn 1; human review trên sheet (`IMAGE_REVIEW_WATTING`).
- **Giữ nguyên text nội dung** trên ảnh; **xóa @user...**; **bầu không khí** giống ảnh gốc; **cố gắng giữ font, cỡ chữ, vị trí text**; **cảnh vật khác**.

## Chuẩn bị (một lần)

User tải ảnh viral TikTok → copy vào **`assets/tiktok-mood-refs/`** (xem [README](../../../assets/tiktok-mood-refs/README.md)).

```bash
cp .env.example .env   # GOOGLE_CLOUD_PROJECT + GEMINI_IMAGE_*
bash scripts/setup_venv.sh
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

`.env` (Vertex Gemini Image — **không** dùng `GEMINI_API_KEY` AI Studio):

```env
GOOGLE_CLOUD_PROJECT=your-project-id
GEMINI_IMAGE_LOCATION=global
GEMINI_IMAGE_MODEL=gemini-3.1-flash-image-preview
GEMINI_IMAGE_SIZE=1K

# Caption ảnh mood — tạm thời cố định #viral (tiktok_mood_caption_write.py)
# GEMINI_SCRIPT_MODEL=gemini-2.5-flash
# GEMINI_SCRIPT_LOCATION=us-central1
```

Sheet (khi gắn task):

```bash
export GOOGLE_APPLICATION_CREDENTIALS="$HOME/Workspace2/mcp/google-sheet/sheet-worker-496808-5276f71faac8.json"
export STORY_SPREADSHEET_ID="1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ"
```

## Prompt (bắt buộc — dùng nguyên văn)

```
Tạo ảnh phong cách tương tự, nhưng cảnh vật khác đi, tỷ lệ 3:2 dọc dùng cho post ảnh tâm sự trên tiktok, hãy giữ nguyên text nội dung. Hãy xoá text @user... đi.
Hãy giữ đúng bầu không khí của ảnh gốc.
Cố gắng giữ font chữ, cỡ chữ và vị trí text như ảnh gốc.
```

API: `--aspect-ratio 2:3` (width:height — tương đương ảnh dọc 3:2).

Script tự thêm hint biến thể 1–4 (bối cảnh khác nhau mỗi lần gọi API). **Không** paraphrase prompt gốc.

## Quy trình

| Bước | Việc làm |
|------|-----------|
| 1 | Kiểm tra `assets/tiktok-mood-refs/` có ít nhất 1 ảnh (`.jpg`/`.png`/`.webp`) |
| 2 | `get task-####` nếu làm từ sheet — `start` nếu status cho phép (`TODO`, `AI_WORKING`, …) |
| 3 | Chạy script gen 4 biến thể (reference ngẫu nhiên hoặc chỉ định) |
| 4 | Ghi caption cố định **`#viral`** → cột **`caption`** |
| 5 | Báo user mở `projects/task-####/mood-images/` — chọn `variant_01`…`variant_04` |
| 6 | Sheet → **`IMAGE_REVIEW_WATTING`** (script tự set khi có `--task-id`) |
| 7 | **Dừng** — human duyệt ảnh; AI **không** set `DONE` / `REVIEW_SCRIPT_DONE` |

## Caption TikTok (ảnh mood)

**Tạm thời:** mọi post ghi caption cố định **`#viral`** (không gọi Gemini).

- Ghi cột **`caption`** trên sheet + lưu `projects/task-####/mood-images/caption.txt`.
- Logic Gemini vision (gen caption theo ảnh) đã comment trong `scripts/tiktok_mood_caption_write.py` — bật lại khi cần.

```bash
# Ghi caption #viral lên sheet
.venv/bin/python scripts/tiktok_mood_caption_write.py --task-id task-020

# Bỏ qua caption khi gen ảnh
.venv/bin/python scripts/tiktok_mood_image_generate.py --task-id task-020 --no-caption
```

## Lệnh chính

```bash
# Dry-run: liệt kê ảnh mẫu + ảnh sẽ chọn
.venv/bin/python scripts/tiktok_mood_image_generate.py --dry-run

# Gen 4 biến thể + caption + ghi sheet (task folder)
.venv/bin/python scripts/tiktok_mood_image_generate.py --task-id task-020

# Chọn ảnh mẫu cụ thể
.venv/bin/python scripts/tiktok_mood_image_generate.py \
  --task-id task-020 \
  --reference assets/tiktok-mood-refs/mau-01.jpg

# Không sheet — output tùy chỉnh
.venv/bin/python scripts/tiktok_mood_image_generate.py \
  -o tasks/demo/mood-images \
  --no-sheet

# Ghi status tay (nếu đã gen xong mà chưa cập nhật sheet)
.venv-sheets/bin/python scripts/sheets_client.py status task-020 IMAGE_REVIEW_WATTING
```

## Output

```
projects/task-####/mood-images/
  reference.jpg          # bản copy ảnh mẫu đã dùng
  variant_01.png … variant_04.png
  caption.txt            # caption + hashtag (mirror cột sheet)
  manifest.json          # ref, prompt, model, caption, đường dẫn biến thể
```

## Task Google Sheet

Skill **`story-sheet-tasks`**: tab `AI task`, `Task_ID` = `task-####`.

- Sau khi gen xong → **`IMAGE_REVIEW_WATTING`** (production — giống `SCRIPT_REVIEW_WAITING`).
- Ở status này agent **STOP** — chờ human chọn ảnh và đổi status tiếp theo trên sheet.
- Fetch task chờ duyệt ảnh: `fetch IMAGE_REVIEW_WATTING --brief`

## Gọi Gemini trực tiếp (fallback 1 ảnh)

```bash
.venv/bin/python scripts/vertex_gemini_image_generate.py \
  "Tạo ảnh phong cách tương tự, nhưng cảnh vật khác đi, tỷ lệ 3:2 dọc dùng cho post ảnh tâm sự trên tiktok, hãy giữ nguyên text nội dung. Hãy xoá text @user... đi. Hãy giữ đúng bầu không khí của ảnh gốc. Cố gắng giữ font chữ, cỡ chữ và vị trí text như ảnh gốc." \
  --reference assets/tiktok-mood-refs/MAU.png \
  -o projects/task-020/mood-images/variant_01.png \
  --aspect-ratio 2:3
```

## Khác podcast / video

| | Podcast tâm sự | Mood image TikTok |
|---|----------------|-------------------|
| Output | MP4 9:16 + TTS | **1 PNG** post ảnh |
| Text | Phụ đề burn-in | **Text trong ảnh** (giữ từ ref) |
| Reference | Shinkai scene bible | **Ảnh viral** trong `tiktok-mood-refs/` |
| Sheet sau gen | `WATTING_PUBLISH` / `AI_DONE` | **`IMAGE_REVIEW_WATTING`** |
