---
name: tiktok-script-writer
description: >-
  Tạo 3 kịch bản TikTok/tâm sự từ chủ đề + script mẫu: Vertex Gemini Flash,
  polish pause cho TTS, ghi script1–3 lên Google Sheet và Status
  SCRIPT_REVIEW_WAITING. Dùng khi user yêu cầu viết kịch bản TikTok, tạo script
  từ mẫu, hoặc pipeline WRITE_SCRIPT.
---

# TikTok script writer (Vertex Gemini)

## Mục tiêu

- Văn phong **ít AI**, gần mẫu TikTok/tâm sự trong `script-mau/`.
- **3 biến thể** khác nhau, mỗi biến thể học một script mẫu riêng.
- Bước polish: thêm `…` / `...`, dấu câu, xuống dòng cho **Gemini TTS**.
- Ghi **script1**, **script2**, **script3** trên tab `AI task` (hoặc tab có các cột đó) và **Status = `SCRIPT_REVIEW_WAITING`**.
- **Caption TikTok** (1 caption / video đã chốt) → skill **`podcast-tam-su`**, không tạo ở bước này.

## Chuẩn bị

```bash
cp .env.example .env   # GOOGLE_CLOUD_PROJECT
bash scripts/setup_venv.sh
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

`.env` (Vertex text — **không** dùng `GEMINI_API_KEY` AI Studio):

```env
GOOGLE_CLOUD_PROJECT=your-project-id
GEMINI_SCRIPT_MODEL=gemini-2.5-flash
GEMINI_SCRIPT_LOCATION=us-central1
```

Model: task gốc ghi *gemini 3.5 flash* — trên Vertex dùng **`gemini-2.5-flash`** (hoặc preview mới hơn nếu project bật, ví dụ `gemini-3-flash-preview`). Override bằng `GEMINI_SCRIPT_MODEL`.

Script mẫu: upload file `.txt` vào **`script-mau/`** (xem `script-mau/README.md`).

## Quy trình 5 bước

| Bước | Việc làm |
|------|-----------|
| 1 | Đọc **chủ đề** (`--topic` hoặc cột `Topic` / `Chủ đề` trên sheet) |
| 2 | Liệt kê `.txt` trong `script-mau/` |
| 3 | Gọi Gemini: chọn 3 mẫu + viết 3 kịch bản → JSON |
| 4 | Gọi Gemini lần 2: polish pause / cảm xúc cho TTS |
| 5 | Ghi `script1`–`script3` + `Status=SCRIPT_REVIEW_WAITING` (nếu có `--task-id`) |

## Lệnh chính

```bash
# Chỉ tạo file JSON (không sheet)
.venv/bin/python scripts/gemini_script_write.py \
  --topic "Người yêu cũ nhắn sau 3 năm im lặng" \
  -o tasks/demo/scripts.json

# Tạo + ghi sheet theo Task_ID
export GOOGLE_APPLICATION_CREDENTIALS="$HOME/Workspace2/mcp/google-sheet/sheet-worker-496808-5276f71faac8.json"
export STORY_SPREADSHEET_ID="1dVMdRlnHmjxBvON_lgAnx2mbk2NkhERnsTAovlW_rbQ"
.venv/bin/python scripts/gemini_script_write.py \
  --topic "..." \
  --task-id task-010

# Kiểm tra thư mục mẫu (không gọi API)
.venv/bin/python scripts/gemini_script_write.py --topic "test" --dry-run

# Ghi tay 3 script lên sheet
.venv-sheets/bin/python scripts/sheets_client.py write-scripts task-010 "..." "..." "..."
```

## Sheet

- Cột: `script1`, `script2`, `script3` (alias typo `scrupt1` vẫn nhận).
- Status sau khi xong: **`SCRIPT_REVIEW_WAITING`** (production — khác `AI_DONE` của task AI).
- Tùy chọn cột **`Topic` / `Chủ đề`** cho chủ đề từng dòng.

## Artifact

Lưu JSON đầy đủ khi cần review:

```
tasks/<slug>/scripts.json   # variants + metadata
```

## Kết thúc skill

Sau bước 5 (`SCRIPT_REVIEW_WAITING`), **dừng** — không tạo ảnh/TTS/video/caption. Human review script trên sheet rồi đổi Status → **`REVIEW_SCRIPT_DONE`**; lúc đó pipeline video + caption (`story-sheet-tasks` + `podcast-tam-su`) mới `start`.

## Liên quan

- Task sheet workflow: `.cursor/skills/story-sheet-tasks/SKILL.md`
- Caption + TTS / podcast: `.cursor/skills/podcast-tam-su/SKILL.md`
