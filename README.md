<div align="center">

# 🎬 Math Video Studio

**Biến slide bài giảng Đại học (PDF/Beamer) thành video tổng hợp chuẩn 1080p bằng ManimCE + MathJax + VieNeu-TTS — chạy 100% cục bộ.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![ManimCE](https://img.shields.io/badge/ManimCE-0.22+-4DA3FF)](https://www.manim.community/)
[![VieNeu-TTS](https://img.shields.io/badge/VieNeu--TTS-v3%20Turbo%20(48kHz)-F5B841)](https://github.com/pnnbao97/VieNeu-TTS)
[![Gradio](https://img.shields.io/badge/UI-Gradio%20Web%20App-FF7C00)](https://www.gradio.app/)
[![Offline](https://img.shields.io/badge/Pipeline-100%25%20Local%20Offline-34D399)](#-hiệu-năng-thực-đo)

[**Bắt đầu nhanh**](#-bắt-đầu-nhanh) • [**Quy trình tạo video**](#-quy-trình-tạo-video) • [**Thư viện template**](#-thư-viện-8-template-manimce) • [**Tài liệu Wiki**](https://github.com/TonuruRikkon/math-video-studio/wiki)

<br/>

<img src="docs/assets/hero_showcase.png" alt="Math Video Studio Showcase" width="92%" />

</div>

---

## ✨ Điểm nổi bật

| Tính năng | Mô tả ngắn |
| :--- | :--- |
| **🧮 Chuẩn xác toán học tuyệt đối** | Dùng **ManimCE + MathJax SVG ngoại tuyến** thay vì Video Gen AI — không bịa ký hiệu, không cài TeX Live nặng hàng GB, hỗ trợ `\begin{bmatrix}`, `\mathcal{B}`, `\mathbb{R}^n`... |
| **✍️ Toán inline ngay trong chữ Việt** | Tự chuyển `A^n`, `R^2`, `[6,-5]^T`, `x_{k+1}`, `E_lambda(A)`, `+-`, `<=` thành chỉ số trên/dưới & ký hiệu Unicode sắc nét qua Pango `MarkupText`. |
| **🎙️ Giọng đọc tiếng Việt bản địa (GPU)** | Tích hợp **`VieNeu-TTS v3 Turbo` (48kHz)** chạy local trên GPU NVIDIA (~612 MB VRAM), 25 giọng Bắc/Trung/Nam, **song ngữ Việt–Anh mượt**, `math_mode=True` và **clone giọng từ 3–5s mẫu**. |
| **📚 Xử lý bài giảng 100–300+ slide** | Tự chia chunk theo mục, hỗ trợ **API** (Gemini / OpenRouter / OpenAI / DeepSeek / Ollama) hoặc **Prompt Pack + Tải/Tải lên ZIP** miễn phí. |
| **⚡ Nhanh & tiết kiệm với Cache SHA-256** | Sửa 1 cảnh chỉ render lại đúng cảnh đó; render song song nhiều luồng CPU; tự lọc âm (`highpass` → `acompressor` → `-16 LUFS`). |
| **🖥️ Giao diện App + CLI gọn nhẹ** | Đầy đủ **5 tab Gradio** dễ thao tác (`mvs app`) lẫn lệnh terminal (`mvs --help`), tự xuất `.mp4`, `subtitles.srt`, `chapters.txt` và lưới ảnh kiểm duyệt `qa_sheet.png`. |

---

## 🧭 Kiến trúc Pipeline

```mermaid
flowchart LR
    PDF["Slide PDF / Beamer"] --> ING["ingest.py<br/>slides.json + PNG"]
    ING --> PLAN["planner.py<br/>Chunking / Prompt Pack ZIP"]
    PLAN --> G1{"Gate 1<br/>Duyệt kịch bản"}
    G1 --> TTS["tts.py<br/>VieNeu-TTS GPU<br/>(Audio-first 48kHz)"]
    TTS --> MANIM["render.py<br/>ManimCE + MathJax SVG<br/>(Cache SHA-256)"]
    MANIM --> COMP["compose.py<br/>FFmpeg + Voice Polish<br/>+ SRT + Chapters"]
    COMP --> QA["qa.py<br/>A/V Check + qa_sheet.png"]
```

---

## 🚀 Bắt đầu nhanh

### Yêu cầu hệ thống
`uv`, `node` / `npm`, `ffmpeg`, `ffprobe`, `poppler` (`pdftoppm`), font `Noto Sans` (tiếng Việt), thư viện `cairo` / `pango`.

```bash
# Arch / CachyOS
sudo pacman -S uv nodejs npm ffmpeg poppler noto-fonts cairo pango

# Ubuntu / Debian
sudo apt install nodejs npm ffmpeg poppler-utils fonts-noto libcairo2-dev libpango1.0-dev pkg-config
```

### Cài đặt / Khôi phục từ GitHub

```bash
git clone https://github.com/TonuruRikkon/math-video-studio.git
cd math-video-studio

# Chọn 1 trong 3 chế độ:
./setup.sh            # GPU NVIDIA CUDA (khuyên dùng — VieNeu-TTS v3 Turbo siêu nhanh)
./setup.sh --cpu      # Máy không có GPU (VieNeu ONNX/CPU)
./setup.sh --minimal  # Bản nhẹ chỉ dùng edge-tts / silent

# Tải model VieNeu-TTS lần đầu về máy (chỉ cần mạng 1 lần, ~0.5–1 GB)
HF_HUB_OFFLINE=0 mvs voices

# Mở giao diện Studio
mvs app
```

> Trình duyệt tự mở tại **`http://127.0.0.1:7860`**.

---

## 🔄 Quy trình tạo video (1 file PDF → 1 video 1080p)

1. **Tab 1 — Dự án & Slide PDF:** Kéo thả PDF, đặt tên dự án → bấm **`📥 Bóc tách Slide PDF (Ingest)`**.
2. **Tab 2 — Kịch bản (Gate 1):**
   - Mở khung **`🤖 Tự tạo kịch bản hàng loạt bằng AI`**.
   - Nếu muốn xuất **1 video duy nhất**, **bỏ tích** **`Tách thành series nhiều tập theo từng mục`**.
   - Bấm **`⬇️ Tải ZIP toàn bộ Prompt`** → chạy qua hệ thống/LLM của bạn → kéo thả ZIP JSON kết quả vào **`Tải lên ZIP kết quả JSON chunks`** → bấm **`📤 Nhập ZIP JSON chunks`** *(tự giải nén, kiểm tra & ghép thành `project.json`)* — hoặc dùng API key trực tiếp.
3. **Tab 3 — Giọng đọc:** Chọn giọng trong **25 giọng VieNeu** (hoặc tải/thu 3–5s mẫu để clone giọng riêng) → bấm **`🔊 Nghe thử giọng ngay (GPU)`**.
4. **Tab 4 — Render & Kiểm duyệt:** Chạy **`draft`** (`480p@15fps`) để duyệt **`Lưới ảnh QA`** → ưng ý thì đổi sang **`final`** (`1080p@30fps`) và bấm **`🚀 Bắt đầu Render Video`** *(giọng đọc tự dùng lại từ cache!)*.

Kết quả nằm tại `projects/<tên_dự_án>/output/`:
- `<project_id>_final.mp4` (`1920x1080 @ 30fps`, âm thanh chuẩn `-16 LUFS`)
- `subtitles.srt` (phụ đề tiếng Việt đồng bộ)
- `chapters.txt` (mốc chương dán trực tiếp lên YouTube)
- `qa_report_final.json` & `build/qa_sheet_final.png`

---

## 🎨 Thư viện 8 Template ManimCE

<p align="center">
  <img src="docs/assets/templates_grid.png" alt="8 ManimCE templates" width="92%" />
</p>

**Hiển thị toán học inline (Pango `MarkupText`) ngay trong câu tiếng Việt** *(ví dụ thực tế từ Chương 5 — Đại số tuyến tính)*:

<p align="center">
  <img src="docs/assets/inline_math_showcase.png" alt="Inline math rendering showcase" width="92%" />
</p>

---

## ⚡ Hiệu năng thực đo

Đo trực tiếp trên laptop **16 luồng CPU · 14 GB RAM · NVIDIA RTX 4050 Laptop (6 GB VRAM)**:

| Tác vụ | Thời gian thực tế | Ghi chú |
| :--- | :--- | :--- |
| Sinh giọng `VieNeu-TTS v3 Turbo` (`10.88s` @ 48kHz) | **2.52s** (~4.3× realtime) | VRAM đỉnh: **611.7 MiB / 6,141 MiB** |
| Chương 4 demo (**8 cảnh · `1m42s`** · `1080p@30fps`) | **1m12s** (cả TTS + Manim + FFmpeg + QA) | `7.19 MB`, độ lệch A/V **`0.00s`** |
| Chương 5 full (**55 cảnh · `16m28s`** · `480p@15fps`) | **3m02s** (cả TTS + Manim + FFmpeg + QA) | `33.88 MB` (Full HD `1080p`: `73 MB`) |

---

## 📖 Tài liệu chi tiết (Wiki)

Toàn bộ hướng dẫn chuyên sâu nằm trong thư mục [`wiki/`](wiki/Home.md) (và mục [GitHub Wiki](https://github.com/TonuruRikkon/math-video-studio/wiki)):

- [🏠 Trang chủ Wiki](wiki/Home.md)
- [🛠️ Cài đặt & Khôi phục đa môi trường](wiki/Cai-dat-va-Khoi-phuc.md)
- [🎬 Quy trình tạo video từ PDF & Prompt Pack ZIP](wiki/Quy-trinh-tao-video-tu-PDF.md)
- [🎙️ Tùy chỉnh giọng đọc VieNeu-TTS & Voice Cloning](wiki/Tuy-chinh-giong-doc-VieNeu.md)
- [🧩 Thư viện 8 Template ManimCE & Quy tắc LaTeX](wiki/Thu-vien-Template-Manim.md)
- [💻 CLI Cheat Sheet & Xử lý lỗi thường gặp](wiki/CLI-va-Troubleshooting.md)

---

## 🗂️ Cấu trúc thư mục

```text
math-video-studio/
├── studio.yaml                         # Cấu hình mặc định (TTS, FPS, resolution, worker, encoder)
├── setup.sh                            # Script cài đặt / khôi phục 1 lệnh (--gpu | --cpu | --minimal)
├── run_app.sh / run_studio.sh          # Launcher giao diện web & CLI (symlink tại ~/.local/bin/mvs)
├── scripts/
│   ├── tex2svg.mjs                     # Engine MathJax offline (LaTeX -> pure path SVG)
│   └── push_wiki.sh                    # Đẩy thư mục wiki/ lên GitHub Wiki 1 lệnh
├── configs/
│   ├── pronunciation_glossary.json     # Từ điển chuẩn hóa phát âm Việt–Anh & ký hiệu toán
│   └── themes/uet_clean.json           # Bảng màu & typography UET Dark Academic
├── examples/la_chuong4_uet_demo/       # Kịch bản JSON mẫu (Chương 4 — 8 cảnh)
├── docs/assets/                        # Hình minh họa README & Wiki
├── wiki/                               # Bộ tài liệu Wiki chi tiết
└── studio/                             # Core pipeline (schema, ingest, planner, tts, tex_engine,
                                        # templates, render, compose, qa, app, cli)
```

---

## 💻 Lệnh CLI hay dùng

```bash
mvs --help                                               # Xem toàn bộ lệnh
mvs app                                                  # Mở giao diện web
mvs status                                               # Kiểm tra GPU / LaTeX / encoder
mvs voices                                               # Liệt kê 25 giọng VieNeu-TTS
mvs ingest --pdf file.pdf --project projects/bai_moi --render-images
mvs plan --project projects/bai_moi --prompt-pack --chunk-size 12
mvs merge-chunks --project projects/bai_moi              # Gộp 1 video (thêm --split-by-section để tách tập)
mvs build --project projects/bai_moi --quality draft     # Hoặc --quality final (1080p)
```

> Xem thêm thiết kế kiến trúc mở rộng tại [ARCHITECTURE.md](ARCHITECTURE.md).
