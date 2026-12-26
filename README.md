# Math Video Studio

Pipeline cục bộ tạo video tổng hợp bài giảng Toán / Đại số tuyến tính / Giải tích / XSTK / Học máy từ file slide PDF.

## Cấu trúc thư mục

```text
math-video-studio/
├── studio.yaml                         # Cấu hình độ phân giải, FPS, TTS, worker, encoder
├── run_studio.sh                       # Script gọi nhanh bằng .venv cục bộ
├── scripts/tex2svg.mjs                 # Engine LaTeX → SVG bằng MathJax (không cần TeX Live)
├── configs/
│   ├── pronunciation_glossary.json     # Từ điển chuẩn hóa phát âm Việt–Anh cho TTS
│   └── themes/uet_clean.json           # Bảng màu & typography theo phong cách UET
├── studio/                             # Package Python chính
│   ├── schema.py                       # Contract dữ liệu Pydantic (LectureDeck, Beat, VideoProject)
│   ├── ingest.py                       # Đọc PDF → source/slides.json (+ ảnh slide tùy chọn)
│   ├── tts.py                          # Tạo audio từng cảnh (edge-tts / silent) + cache
│   ├── tex_engine.py                   # Cache SVG công thức từ LaTeX
│   ├── templates.py                    # Thư viện 8 template ManimCE có safe-zone
│   ├── render.py                       # Render song song, cache SHA-256 theo từng beat
│   ├── compose.py                      # Ghép FFmpeg + chuẩn hóa âm lượng + SRT + chapters
│   ├── qa.py                           # Kiểm tra A/V & xuất lưới ảnh qa_sheet.png
│   └── cli.py                          # CLI: status | ingest | validate | build
└── projects/
    └── la_chuong4_uet/                 # Dự án thử nghiệm từ LA_Chuong4_Khong_gian_vector_UET.pdf
```

## Cài đặt trên máy mới / Khôi phục từ GitHub

Yêu cầu hệ thống: `uv`, `node`/`npm`, `ffmpeg`, `poppler` (`pdftoppm`), font `Noto Sans` (hỗ trợ tiếng Việt), và thư viện `cairo`/`pango` (để cài `manim`).

```bash
git clone https://github.com/<tai-khoan-cua-ban>/math-video-studio.git
cd math-video-studio

# Máy có GPU NVIDIA (khuyên dùng, chạy VieNeu-TTS v3 Turbo siêu nhanh)
./setup.sh

# Hoặc máy không có GPU (CPU/ONNX)
./setup.sh --cpu

# Lần đầu chạy có mạng để tải model giọng đọc VieNeu (~0.5–1 GB) về cache:
HF_HUB_OFFLINE=0 mvs voices

# Mở giao diện web
mvs app
```

*(Repo không lưu `.venv/`, `node_modules/`, file slide PDF hay video `.mp4` nặng để giữ dung lượng nhỏ gọn & bảo mật tài liệu học tập. Kịch bản mẫu tham khảo nằm ở `examples/la_chuong4_uet_demo/project.json`.)*

## Cách chạy nhanh

### 1. Giao diện App (khuyên dùng)
```bash
cd /home/nguoihayngai/math-video-studio
./run_app.sh
```
Trình duyệt sẽ tự mở tại `http://127.0.0.1:7860` với 5 tab: **Dự án & Slide PDF → Kịch bản (Gate 1) → Giọng đọc (VieNeu GPU + clone giọng) → Render & Kiểm duyệt (Gate 2) → Cài đặt Studio**.

### 2. Chạy bằng dòng lệnh (CLI)
```bash
cd /home/nguoihayngai/math-video-studio

# Kiểm tra trạng thái máy & xem 25 giọng VieNeu-TTS
./run_studio.sh status
./run_studio.sh voices

# 2. Nhập một file slide PDF mới
./run_studio.sh ingest \
  --pdf /duong/dan/toi/slide.pdf \
  --project projects/ten_bai_moi \
  --render-images --max-pages 10

# 3. Kiểm duyệt cấu trúc kịch bản (Gate 1)
./run_studio.sh validate --project projects/la_chuong4_uet

# 4. Dựng bản nháp 480p@15fps để duyệt bố cục (nhanh)
./run_studio.sh build --project projects/la_chuong4_uet --quality draft

# 5. Nếu muốn test offline hoàn toàn (không gọi mạng TTS)
./run_studio.sh build --project projects/la_chuong4_uet --quality draft --tts-provider silent

# 6. Sau khi chốt kịch bản & qa_sheet.png, xuất bản cuối 1080p@30fps
./run_studio.sh build --project projects/la_chuong4_uet --quality final
```

## Đầu ra sau mỗi lần build

Trong `projects/<ten_du_an>/`:
- `output/<project_id>_<quality>.mp4`: Video hoàn chỉnh đã ghép tiếng và chuẩn hóa `-16 LUFS`
- `output/subtitles.srt`: Phụ đề tiếng Việt đồng bộ theo từng nhịp
- `output/chapters.txt`: Mốc chương dán trực tiếp lên YouTube
- `output/qa_report_<quality>.json`: Báo cáo kiểm tra tự động
- `build/qa_sheet_<quality>.png`: Ảnh tổng hợp keyframe tất cả các cảnh để duyệt Gate 2 trong 5 giây

Xem thêm chi tiết thiết kế tại `ARCHITECTURE.md`.
# math-video-studio
# math-video-studio
# math-video-studio
