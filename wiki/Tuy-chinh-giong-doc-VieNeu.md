# 🎙️ Tùy chỉnh giọng đọc VieNeu-TTS & Voice Cloning

Studio sử dụng **`VieNeu-TTS v3 Turbo` (48 kHz)** chạy cục bộ trên GPU NVIDIA (`~612 MB VRAM`, tốc độ ~4× nhanh hơn thời gian thực).

---

## 1. Danh sách giọng đọc nổi bật (tổng cộng 25 giọng)

Xem danh sách đầy đủ ngay trên máy:
```bash
mvs voices
```

| Nhóm gợi ý | Tên giọng (`vieneu_voice`) | Miền | Phong cách |
| :--- | :--- | :--- | :--- |
| **Giảng bài nam (khuyên dùng)** | `Hải Đăng` *(mặc định)* | Bắc | Tự nhiên |
| | `Thiện Minh` | Bắc | Kể chuyện |
| | `Minh Đức` | Bắc | Tin tức |
| | `Minh Triết` | Nam | Tin tức |
| | `Quang Sơn` | Trung | Tự nhiên |
| **Giảng bài nữ (khuyên dùng)** | `Ngọc Huyền` | Bắc | Tự nhiên |
| | `Mai Anh` | Bắc | Tin tức |
| | `Trúc Ly` | Bắc | Tự nhiên |
| | `Thùy Dung` | Nam | Tin tức |
| | `Ngọc Trân` | Trung | Tự nhiên |

Đổi giọng nhanh từ CLI:
```bash
mvs build --project projects/ten_bai --quality final --voice "Ngọc Huyền"
```

---

## 2. Clone giọng riêng (3–5 giây mẫu)

**Trên App (Tab 3):**
- Tải file `.wav` sạch (hoặc bấm ghi âm trực tiếp qua micro) dài **3–5 giây** vào ô **`Tùy chọn: Tải hoặc thu 3–5s giọng mẫu để CLONE giọng riêng`**.
- Nên thu ở phòng yên tĩnh, nói tự nhiên, không có nhạc nền.

**Cố định cho toàn bộ dự án (`studio.yaml`):**
```yaml
tts:
  provider: "vieneu"
  vieneu_ref_audio: "/duong/dan/toi/giong_mau.wav"
```

---

## 3. Tinh chỉnh `math_mode`, `temperature` & từ điển phát âm

Trong `studio.yaml`:
```yaml
tts:
  vieneu_math_mode: true       # Tự đọc biểu thức toán tốt hơn
  vieneu_temperature: 0.72     # 0.60–0.75: ổn định cho giảng bài; cao hơn: biểu cảm hơn
  vieneu_batch_size: 4         # Số câu sinh song song mỗi lượt GPU
  pad_start_sec: 0.35          # Khoảng lặng đầu mỗi cảnh
  pad_end_sec: 0.55            # Khoảng lặng cuối mỗi cảnh
```

### Quy tắc từ điển phát âm (`configs/pronunciation_glossary.json`)
- Khi dùng **`VieNeu-TTS`**, studio **tự giữ nguyên từ tiếng Anh** (`Span`, `eigenvalue`, `eigenvector`, `gradient`, `Hessian`, `Jacobian`, `LTI`) để model đọc song ngữ tự nhiên — **không phiên âm bồi**.
- Chỉ cần bổ sung quy tắc cho ký hiệu toán khó (ví dụ: `"R^n": "R mũ n"`, `"Nul A": "không gian hạch của A"`).
- Nếu 1 câu cụ thể đọc chưa ưng, điền bản viết lại vào ô **`tts_text`** ở Tab 2 (giữ nguyên `narration` để phụ đề `.srt` vẫn đẹp).

---

## 4. Hậu kỳ âm thanh tự động (FFmpeg)

Khi `video.voice_polish: true` trong `studio.yaml`, mọi video đều đi qua chuỗi xử lý chuẩn podcast:
```text
highpass=f=80  →  acompressor (threshold=-20dB, ratio=2.5)  →  loudnorm (I=-16 LUFS, TP=-1.5)
```
Giúp loại bỏ tiếng ù trầm, làm đều âm lượng giữa các câu và đạt chuẩn phát YouTube.

---

## 5. Đổi sang `edge_tts` hoặc `silent` khi cần
```bash
mvs build --project projects/ten_bai --quality draft --tts-provider silent    # Test bố cục siêu nhanh
mvs build --project projects/ten_bai --quality draft --tts-provider edge_tts  # Cloud miễn phí (cần mạng)
```
