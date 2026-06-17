---
name: edit-video-by-frame
description: >-
  Tách video thành các frame ảnh, dùng Gemini Image API để chỉnh sửa từng frame theo yêu cầu của người dùng,
  và lưu các ảnh đã chỉnh sửa vào thư mục output.
---

# Edit Video By Frame (Chỉnh sửa video theo từng frame ảnh)

## Mục tiêu
- Đọc video đầu vào từ thư mục cấu hình (mặc định: `tool-edit-video-by-frame/input/`).
- Tách video thành các frame ảnh theo tần suất chỉ định (ví dụ: 1 frame/giây).
- Gọi Gemini Image API (Vertex AI) để chỉnh sửa từng frame ảnh dựa trên yêu cầu nhập vào (prompt) sử dụng ảnh gốc làm reference (tương tự như `tiktok-mood-image`).
- Tự động nhận diện tỷ lệ khung hình (Aspect Ratio) từ video (ví dụ: 9:16 dọc hoặc 16:9 ngang) nếu không truyền tham số chỉ định.
- Lưu các frame đã được chỉnh sửa vào thư mục `tool-edit-video-by-frame/output/{tên_video}/`.
- **Tái tạo video mới** từ các frame đã sửa có thời lượng bằng video gốc và đồng bộ lại âm thanh (audio) gốc của video.

## Chuẩn bị
1. Đảm bảo đã thiết lập Vertex AI/Application Default Credentials (ADC):
   ```bash
   gcloud auth application-default login
   ```
2. Cài đặt các thư viện cần thiết và đảm bảo `ffmpeg` đã được cài đặt trên hệ thống.

## Lệnh chạy chính
```bash
# Chạy chỉnh sửa video với prompt mong muốn
.venv/bin/python scripts/edit_video_by_frame.py --prompt "Cyberpunk style, neon lights, highly detailed" --fps 1
```

## Các tùy chọn nâng cao
| Flag | Mô tả |
|------|--------|
| `--prompt` | Yêu cầu chỉnh sửa ảnh bằng tiếng Anh |
| `--fps` | Số lượng frame trích xuất trên mỗi giây video (mặc định: 1) |
| `--input-dir` | Thư mục chứa video đầu vào |
| `--output-dir` | Thư mục đầu ra |
| `--aspect-ratio` | Tỷ lệ ảnh gen (mặc định: auto - tự động nhận diện từ frame video) |
| `--model` | Model sử dụng để gen ảnh (mặc định: gemini-3.1-flash-image-preview) |
