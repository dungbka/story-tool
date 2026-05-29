# Fonts for podcast subtitles

Pipeline podcast dùng **TikTok Sans** (hoặc font tương tự) khi burn-in phụ đề.

## TikTok Sans (khuyến nghị)

1. Tải từ [Google Fonts — TikTok Sans](https://fonts.google.com/specimen/TikTok+Sans)
2. Đặt file TTF vào thư mục này với tên:

   `TikTokSans-Regular.ttf`

3. Trong `podcast.json`:

```json
"subtitles": {
  "font_file": "assets/fonts/TikTokSans-Regular.ttf",
  "font_name": "TikTok Sans"
}
```

## Font thay thế (nếu chưa có TikTok Sans)

Đặt một trong các file sau — script tự fallback theo thứ tự:

| File | Ghi chú |
|------|---------|
| `Inter-Regular.ttf` | Gần TikTok Sans, sans gọn |
| `NotoSans-Regular.ttf` | Hỗ trợ tiếng Việt tốt |

Hoặc chỉnh `subtitles.font_file` trong `podcast.json` trỏ tới font trên máy.
