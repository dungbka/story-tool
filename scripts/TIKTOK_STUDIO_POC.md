# TikTok Studio web — POC Playwright

Kiểm tra khả thi: upload MP4 + caption + **Schedule** (scheduler native TikTok).

URL: `https://www.tiktok.com/tiktokstudio/upload?lang=vi-VN`

## Setup (một lần)

```bash
python3 -m venv .venv-tiktok
.venv-tiktok/bin/pip install -r scripts/requirements-tiktok-studio.txt
.venv-tiktok/bin/playwright install chromium
```

## Bước thử cùng nhau

### 1. Login (bắt buộc)

```bash
.venv-tiktok/bin/python scripts/tiktok_studio_explore.py login
```

- Cửa sổ Chromium mở → đăng nhập (QR / Google / …), vượt captcha nếu có.
- Khi vào được trang Upload Studio, quay terminal → Enter.

Session lưu tại `.tiktok-studio-profile/` (gitignored).

### 2. Probe (map UI)

```bash
.venv-tiktok/bin/python scripts/tiktok_studio_explore.py probe --headed
```

Output: `tasks/.tiktok-studio-probe/probe.json` + `probe.png`

Gửi `probe.json` / screenshot nếu cần chỉnh selector.

### 3. Dry-run (không bấm Schedule cuối)

```bash
.venv-tiktok/bin/python scripts/tiktok_studio_explore.py dry-run --headed \
  --video /đường/dẫn/video.mp4 \
  --caption "Caption thử #tamsu #fyp" \
  --schedule-at "2026-06-02T21:00:00+07:00"
```

- `schedule-at` phải trong khoảng **+30 phút … +10 ngày** (giới hạn scheduler TikTok).
- Mặc định **không** `--confirm` → dừng trước nút Schedule cuối.
- Screenshot: `tasks/.tiktok-studio-probe/dry-run-before-confirm.png`

### 4. Schedule thật (cẩn thận)

Thêm `--confirm` chỉ khi dry-run OK.

## Lỗi thường gặp

- **`tasks/.tiktok-studio-probe/` không tồn tại** — `probe` cũ treo ở `networkidle` (TikTok không bao giờ idle) và crash trước khi ghi file. Đã sửa; chạy lại `probe`.
- **Profile đang mở** — đóng cửa sổ Chromium Playwright rồi chạy lại.

## Kết quả POC (đã login)

- Upload page: `file_inputs: 1`, nút **Chọn video**.
- Nút **Lên lịch / Schedule** chỉ xuất hiện **sau** khi chọn video (màn post) — `probe` trang đầu không thấy là bình thường.

## Bước tiếp sau (nếu POC OK)

- Skill `.cursor/skills/tiktok-studio-publish/`
- Đọc `caption` + `final.mp4` từ `tasks/task-####/`
- Tích hợp sheet: `publish_at`, `publish_status`
