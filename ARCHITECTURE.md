# Kiến trúc hệ thống: Math Video Studio (Local Industrial Pipeline)

Hệ thống được thiết kế để biến **slide bài giảng đại học (PDF/Beamer)** của các môn nặng về toán (Đại số tuyến tính, Giải tích 1–2, Xác suất thống kê, Học máy) thành **video tổng hợp chính xác về ký hiệu toán học**, chạy hoàn toàn trên máy cá nhân.

## 1. Sơ đồ dây chuyền (Pipeline)

```mermaid
flowchart LR
    A["Slide PDF (Beamer/PPTX)"] --> B["ingest.py\nslides.json + PNG"]
    B --> C["Soạn / LLM tạo\nproject.json"]
    C --> G1{"Gate 1: Con người\nduyệt kịch bản & LaTeX"}
    G1 --> D["tts.py\nAudio-first + Glossary"]
    D --> E["render.py\nManimCE + MathJax SVG\n(Cache SHA-256, đa luồng)"]
    E --> F["compose.py\nFFmpeg NVENC/x264\n+ loudnorm + SRT + Chapters"]
    F --> Q["qa.py\nCheck A/V + Contact Sheet"]
    Q --> G2{"Gate 2: Duyệt nhanh\nqa_sheet.png + MP4"}
```

## 2. Nguyên tắc thiết kế cốt lõi

1. **Ground Truth từ slide gốc**: Mỗi `beat` trong `project.json` bắt buộc khai báo `source_pages` và `source_type` (`from_slide` | `ai_analogy` | `mixed`).
2. **Code-driven Math Animation (không dùng Pixel Video Gen)**: Toàn bộ công thức, ma trận, vectơ, đồ thị được vẽ bằng **ManimCE** + **MathJax SVG cục bộ** (`scripts/tex2svg.mjs`), đảm bảo không bao giờ bịa ký hiệu hay sai chỉ số.
3. **Audio-first Clock**: TTS chạy trước → đo thời lượng chính xác bằng `ffprobe` → Manim nhận `target_duration_sec` nên nhịp hình và giọng đọc luôn khớp nhau.
4. **Từ điển phát âm Việt–Anh (`configs/pronunciation_glossary.json`)**: Tách biệt `display_latex` / `narration` (hiển thị đẹp) với `tts_text` (đọc tự nhiên).
5. **Render theo Hash Cache (`studio/render.py`)**: Sửa 1 câu thoại hoặc 1 tham số ở cảnh 6 thì chỉ render lại đúng cảnh 6 (nhân bản đa luồng qua `ThreadPoolExecutor`).
6. **Zero-sudo TeX Engine**: Mặc định dùng `mathjax-full` qua Node.js để render `\begin{bmatrix}`, `\mathcal{B}`, `\mathbb{R}^n` thành vector SVG mà không cần cài hàng GB TeX Live. Khi cần `MathTex` bản địa, chỉ cần cài `texlive-basic` + `dvisvgm` và hệ thống tự nhận diện (`backend: auto`).
7. **Tối ưu phần cứng máy hiện tại**:
   - CPU 16 luồng / 14GB RAM → `max_render_workers: 4` (cân bằng giữa tốc độ và RAM).
   - GPU RTX 4050 (6GB VRAM) → Tự phát hiện `h264_nvenc` trong FFmpeg (fallback `libx264`).

## 3. Lộ trình mở rộng sang quy mô Studio nhiều môn

| Giai đoạn | Nâng cấp |
| :--- | :--- |
| **Hiện tại (v0.1)** | CLI cục bộ chạy trọn gói 1 chương: `ingest → validate → build (draft/final)` + 8 template ĐSTT |
| **v0.2 (Đa môn)** | Bổ sung bộ template Giải tích (`tangent_integral`, `gradient_3d`), XSTK (`distribution_plot`, `bayes_tree`), Học máy (`loss_descent`, `decision_boundary`) |
| **v0.3 (LLM tự động hóa)** | Thêm stage `plan.py` gọi LLM/VLM đọc `slides.json` + ảnh slide sinh nháp `project.json`, giữ nguyên Gate 1 cho người duyệt |
| **v0.4 (Web UI & Hàng đợi)** | FastAPI + UI web duyệt Gate 1/2, sửa `tts_text` trực tiếp, bấm render lại từng beat; Celery/RQ nếu chạy batch nhiều môn qua đêm |
| **v0.5 (TTS/Whisper cục bộ)** | Chạy `faster-whisper` trên RTX 4050 để căn timestamp từng từ (`word-level highlight`) và TTS local (Piper/VieNeu/F5-TTS) khi cần 100% offline |
