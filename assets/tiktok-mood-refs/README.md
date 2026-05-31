# Ảnh mẫu tâm trạng TikTok (reference)

Thư mục chứa **ảnh tâm trạng viral** tải từ TikTok — dùng làm reference khi gen ảnh mới (skill `tiktok-mood-image`).

## Cách thêm ảnh

1. Download ảnh tâm trạng viral trên TikTok (post dạng ảnh + text overlay).
2. Copy file vào thư mục này (`.jpg`, `.jpeg`, `.png`, `.webp`).
3. Không đổi tên bắt buộc — script sẽ **chọn ngẫu nhiên** một ảnh mỗi lần chạy.

## Lưu ý

- Ảnh gốc chỉ là **style + bố cục text** tham chiếu; output sẽ có **cảnh vật khác** và **bỏ @user**.
- Giữ đủ ảnh mẫu đa dạng (đêm / mưa / đơn phương / healing…) để biến thể không lặp.
- File `.gitkeep` giữ thư mục trong git; ảnh mẫu có thể commit hoặc giữ local tùy bạn.
