# Phân tích 10 video script mẫu

| File video | Độ dài ~ | Chủ đề | Hook | Output TTS |
|------------|----------|--------|------|------------|
| `d9447f5b…` | 25s | Mông lung tiếp tục hay buông | Hỏi thăm “đã có ai nói với bạn chưa” | `mau-mong-lung-tinh-yeu.txt` |
| `501de97c…` | 35s | Người đến đúng lúc | “Rồi sẽ có một người…” | `nguoi-den-dung-luc.txt` |
| `5166f17e…` | 50s | Rút lại sự nhiệt tình | Lời khuyên thẳng, tự trọng | `mau-rut-lai-su-nhiet-tinh.txt` |
| `a027d3ed…` | 50s | Yêu kết thúc vì không biết tiếp tục | Câu quote về chia tay | `mau-tinh-yeu-ket-thuc.txt` |
| `d627ce9f…` | 54s | Nên rời đi hay ở lại | Câu hỏi trực tiếp | `mau-nen-roi-di-hay-o-lai.txt` |
| `d8f58dd3…` | 53s | Sức khỏe tinh thần, tự thương | “Khi SKTT không tốt…” | `mau-chap-nhan-cam-xuc-va-yeu-thuong-ban-than.txt` |
| `30ea9867…` | 70s | Tha thứ, buông bỏ quá khứ | Kể người từng tệ, giờ thấy thương | `mau-tha-thu-buong-bo.txt` |
| `ee17a1db…` | 70s | Hối tiếc chưa làm / podcast | “Con người thường hối tiếc…” | `mau-hoi-tiec-chua-lam.txt` |
| `e4a64fd6…` | 100s | Tình nghĩa vs thời điểm | “Tại sao yêu 5–10 năm rồi chia tay…” | `mau-tinh-nghia-thoi-diem.txt` |
| `27b06bd6…` | 130s | Yêu thật = sợ làm người mình yêu buồn | Trích câu nói + kể dài | `mau-tinh-yeu-that-su-va-noi-buon.txt` |

## Điểm chung văn phong (để Gemini học mẫu)

1. **Hook**: câu hỏi / quote / “Mình từng đọc…” — kéo người xem vào trong 3 giây đầu.
2. **Giọng**: xưng “mình – bạn”, thân mật, không sách vở.
3. **Cấu trúc**: hook → lập luận/câu chuyện → twist (định nghĩa lại “yêu là…”) → đóng cảm xúc.
4. **Nhịp**: câu ngắn, “nhưng mà”, “thì”, “có lẽ” — tạo cảm giác tâm sự thật.
5. **Độ dài**: 25s (một ý) đến ~2 phút (monologue triết lý).

## Polish TTS (đã áp dụng trong `script-mau/`)

- `…` sau câu hỏi / trước quyết định (“mông lung… không biết…”).
- Dấu phẩy, gạch ngang tách ý khi cảm xúc dồn.
- Xuống dòng trước câu hỏi then chốt (“Bạn có đang hạnh phúc không?”).

Chi tiết JSON: `_analysis.json`.
