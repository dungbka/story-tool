---
name: export-frame-by-video
description: >-
  Tách video thành các frame ảnh thô mà không thực hiện chỉnh sửa hay gọi Gemini API,
  và lưu các ảnh thu được vào thư mục output.
---

# Export Frame By Video (Trích xuất frame ảnh từ video)

## Mục tiêu
- Đọc các video đầu vào trong thư mục nguồn (mặc định: `tool-edit-video-by-frame/input/`).
- Trích xuất đều các frame ảnh từ video dựa trên số lượng frame/giây (FPS) chỉ định.
- Lưu trữ trực tiếp các frame ảnh thô vào thư mục `tool-edit-video-by-frame/output/{tên_video}/` mà không áp dụng bất kỳ chỉnh sửa nào hay gọi API của Gemini.

## Chuẩn bị
1. Đảm bảo `ffmpeg` đã được cài đặt trên hệ thống và có thể thực thi từ dòng lệnh.

## Lệnh chạy chính
```bash
# Trích xuất với tần suất 1 frame/giây (mặc định)
.venv/bin/python scripts/export_frame_by_video.py --fps 1

# Trích xuất với tần suất 3 frame/giây
.venv/bin/python scripts/export_frame_by_video.py --fps 3
```

## Các tùy chọn nâng cao
| Flag | Mô tả |
|------|--------|
| `--fps` | Tần suất trích xuất frame trên mỗi giây video (mặc định: 1.0) |
| `--input-dir` | Đường dẫn thư mục chứa video nguồn |
| `--output-dir` | Đường dẫn thư mục lưu ảnh đầu ra |
