# Video script mẫu

Upload file **`.mp4`** TikTok/tâm sự vào đây.

## Xử lý

```bash
# 1) Trích audio (ffmpeg)
mkdir -p video-script-mau/_audio
for f in video-script-mau/*.mp4; do
  base=$(basename "$f" .mp4)
  ffmpeg -y -i "$f" -vn -ac 1 -ar 16000 \
    -c:a libmp3lame -q:a 4 "video-script-mau/_audio/${base}.mp3"
done

# 2) Transcribe + phân tích + polish TTS → script-mau/*.txt
.venv/bin/python scripts/video_script_mau_extract.py
```

Kết quả:
- `video-script-mau/_analysis.json` — transcript gốc + metadata từng video
- `script-mau/mau-*.txt` — bản đã thêm `…`, dấu câu cho Gemini TTS
