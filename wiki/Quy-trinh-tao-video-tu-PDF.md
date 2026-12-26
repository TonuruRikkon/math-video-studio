# 🎬 Quy trình tạo video từ PDF (từng bước, từng nút bấm)

Hướng dẫn này dùng giao diện web **`mvs app`** (mở tại `http://127.0.0.1:7860`) và áp dụng tốt cho cả bài giảng ngắn **10–20 slide** lẫn chương dài **100–300+ slide**.

---

## Bước 1 — Nhập file PDF (`Tab: 📁 1. Dự án & Slide PDF`)

1. Kéo thả file PDF vào ô **`Kéo thả file PDF bài giảng`** *(hoặc dán đường dẫn vào **`Hoặc nhập đường dẫn PDF trên máy`**)*.
2. Đặt tên ngắn gọn không dấu ở ô **`Tên thư mục dự án`** *(ví dụ: `la_chuong5_uet`)*.
3. Giữ tích **`Xuất ảnh PNG xem trước slide`**, đặt **`Số trang xuất ảnh`** = `10` (đặt `0` nếu muốn xuất hết).
4. Bấm **`📥 Bóc tách Slide PDF (Ingest)`**.
5. Khi hiện `✅ Đã bóc tách ... slide`, kiểm tra phần tóm tắt mục bên phải — ô **`Dự án đang mở`** trên cùng sẽ tự chuyển sang dự án mới.

---

## Bước 2 — Tạo kịch bản `project.json` (`Tab: ✏️ 2. Kịch bản (Gate 1)`)

Bấm mở khung **`🤖 Tự tạo kịch bản hàng loạt bằng AI (hỗ trợ 150+ slide, tự chia chunk & checkpoint)`**.

### Thiết lập thông số
- **`Từ trang`**: `1` | **`Đến trang (0 = hết)`**: `0`
- **`Slide / chunk`**: `12` *(khuyên dùng 10–14 cho LLM mạnh, hoặc 5–6 nếu dùng Ollama 7B/8B)*
- **`Cảnh / chunk`**: `4` *(ví dụ 100 slide ≈ 32–40 cảnh, ~8–11 phút video)*
- **`Tách thành series nhiều tập theo từng mục`**:
  - **BỎ TÍCH** nếu muốn xuất **1 video duy nhất trọn vẹn**.
  - **TÍCH** nếu muốn tách riêng từng mục thành `..._ep01`, `..._ep02`, ...
- **`Dùng lại checkpoint đã chạy (Resume)`**: giữ tích.

### Chọn 1 trong 2 cách sinh kịch bản

#### Cách A — Prompt Pack ZIP (miễn phí, khuyên dùng!)
1. Bấm **`⬇️ Tải ZIP toàn bộ Prompt`** → tải file `<tên_dự_án>_plan_prompts.zip` ở ô **`File ZIP toàn bộ plan_prompts`**.
2. Đưa file ZIP đó qua **hệ thống tự tạo prompt** của bạn (hoặc dán từng file `chunk_XX_pA-B.md` vào Gemini / Claude / ChatGPT web).
3. Nhận về file `.zip` chứa các kết quả `.json` (hỗ trợ cả `.txt`/`.md` có bọc ```` ```json ````, tự bỏ qua `__MACOSX/` và file ẩn).
4. Kéo thả file ZIP kết quả vào **`Tải lên ZIP kết quả JSON chunks`**.
5. Giữ tích **`Xóa chunk cũ trước khi nhập ZIP mới`** và **`Tự động ghép project.json ngay sau khi tải lên`**.
6. Bấm **`📤 Nhập ZIP JSON chunks`** → app tự giải nén, kiểm tra và ghép thành `project.json`!

#### Cách B — Tự động trực tiếp bằng API
1. Chọn **`Preset nhà cung cấp LLM`** (`Gemini API`, `OpenRouter`, `OpenAI`, `DeepSeek`, hoặc `Ollama (Local RTX 4050)`).
2. Dán **`API Key`** *(không lưu xuống đĩa; để trống nếu dùng Ollama local)*.
3. Bấm **`🚀 Tự tạo kịch bản bằng AI`**. Nếu bị lỗi mạng giữa chừng, bấm lại sẽ tự chạy tiếp từ checkpoint.

### Duyệt nhanh Gate 1 (chặn 90% lỗi trước khi render)
- Xem bảng **`Tổng quan toàn bộ kịch bản`** xem đủ số cảnh và đúng template chưa.
- Muốn chỉnh cảnh nào, chọn ở dropdown **`Chọn cảnh (beat) để sửa`** → sửa nội dung → bấm **`💾 Lưu cảnh này`**.

---

## Bước 3 — Chọn giọng đọc (`Tab: 🎙️ 3. Giọng đọc (VieNeu GPU)`)

1. **`Engine TTS`**: giữ **`VieNeu-TTS v3 Turbo (Local RTX 4050 — khuyên dùng)`**.
2. **`Giọng đọc`**: chọn 1 trong 25 giọng Bắc/Trung/Nam (mặc định: `Hải Đăng`).
3. *(Tùy chọn)* Tải/thu âm **3–5s** audio sạch vào ô clone giọng nếu muốn dùng giọng riêng.
4. *(Tùy chọn)* Bấm **`🔊 Nghe thử giọng ngay (GPU)`** để kiểm tra phát âm.

---

## Bước 4 — Render nháp & duyệt bố cục (`Tab: 🎬 4. Render & Kiểm duyệt`)

1. **`Chất lượng xuất`**: chọn **`Bản nháp nhanh (480p @ 15fps)`**.
2. **`Số luồng render Manim`**: `4` (phù hợp máy 14–16 GB RAM).
3. Bấm **`🚀 Bắt đầu Render Video`**.
4. Khi hoàn tất (`QA: ✅ PASS`), kiểm tra:
   - **`Lưới ảnh QA tất cả cảnh (Gate 2)`**: nhìn nhanh toàn bộ cảnh để bắt lỗi tràn lề, đè chữ.
   - **`Video thành phẩm`**: nghe nhịp đọc và cách phát âm ký hiệu.

![Ví dụ lưới ảnh kiểm duyệt Gate 2](https://raw.githubusercontent.com/TonuruRikkon/math-video-studio/main/docs/assets/templates_grid.png)

> **Mẹo tăng tốc:** Sửa 1 cảnh ở Tab 2 rồi bấm Render lại — các cảnh khác không đổi sẽ **lấy thẳng từ cache SHA-256** nên chỉ mất vài giây!

---

## Bước 5 — Xuất bản chính thức Full HD (`1080p @ 30fps`)

1. Đổi **`Chất lượng xuất`** sang **`Full HD xuất bản (1080p @ 30fps)`**.
2. Bấm **`🚀 Bắt đầu Render Video`** *(toàn bộ file giọng đọc `VieNeu-TTS` đã nằm sẵn trong cache!)*.
3. Tải file tại mục **`Tải về`** hoặc mở thư mục:
   ```text
   projects/<tên_dự_án>/output/
   ```
   Gồm:
   - `<project_id>_final.mp4` (`1920x1080 @ 30fps`, `-16 LUFS`)
   - `subtitles.srt` (phụ đề tiếng Việt đồng bộ)
   - `chapters.txt` (mốc chương dán trực tiếp lên YouTube)
   - `qa_report_final.json` (báo cáo kiểm tra A/V)
