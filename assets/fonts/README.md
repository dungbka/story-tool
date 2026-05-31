# Fonts for podcast subtitles

Pipeline podcast burn-in dùng **Nunito** (mặc định cỡ **60**, **bold** trên 1080×1920). Zen Maru Gothic vẫn có trong repo làm fallback.

## Nunito (mặc định podcast)

File: `Nunito-Regular.ttf` (Google Fonts variable build, OFL).

```json
"subtitles": {
  "font_file": "assets/fonts/Nunito-Regular.ttf",
  "font_name": "Nunito",
  "font_size": 60,
  "font_bold": true
}
```

Tuỳ chọn đậm hơn (file TTF thật): tải `Nunito-Bold.ttf` cùng thư mục — pipeline ưu tiên khi `font_bold: true`.

## Zen Maru Gothic

1. Tải từ [Google Fonts — Zen Maru Gothic](https://fonts.google.com/specimen/Zen+Maru+Gothic)  
   hoặc clone [googlefonts/zen-marugothic](https://github.com/googlefonts/zen-marugothic)
2. Đặt file TTF vào thư mục này:

   `ZenMaruGothic-Regular.ttf`

   (tuỳ chọn đậm hơn: `ZenMaruGothic-Medium.ttf`)

3. Trong `podcast.json`:

```json
"subtitles": {
  "font_file": "assets/fonts/ZenMaruGothic-Regular.ttf",
  "font_name": "Zen Maru Gothic",
  "font_size": 60,
  "font_bold": true
}
```

Repo đã có sẵn `ZenMaruGothic-Regular.ttf` (OFL).

## Font thay thế

| File | Ghi chú |
|------|---------|
| `TikTokSans-Regular.ttf` | Sans gọn, fallback |
| `Inter-Regular.ttf` | Sans neutral |
| `NotoSans-Regular.ttf` | Tiếng Việt tốt |

Hoặc chỉnh `subtitles.font_file` / `font_name` trong `podcast.json`.
