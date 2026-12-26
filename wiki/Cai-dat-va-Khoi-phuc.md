# 🛠️ Cài đặt và Khôi phục trên máy mới

Toàn bộ source code rất nhẹ (~500 KB), còn `.venv` (PyTorch CUDA, Manim, VieNeu) và `node_modules` (MathJax) được tái tạo sạch sẽ bằng `./setup.sh`.

---

## 1. Cài các gói hệ thống cần thiết

### Arch / CachyOS
```bash
sudo pacman -S uv nodejs npm ffmpeg poppler noto-fonts cairo pango
```

### Ubuntu / Debian (hoặc WSL2)
```bash
sudo apt update
sudo apt install nodejs npm ffmpeg poppler-utils fonts-noto libcairo2-dev libpango1.0-dev pkg-config build-essential
curl -LsSf https://astral.sh/uv/install.sh | sh
```

> **Vì sao cần `noto-fonts`?**
> Đây là font mặc định trong `configs/themes/uet_clean.json`, đảm bảo hiển thị đầy đủ dấu tiếng Việt và ký hiệu toán Unicode (`ℝ`, `λ`, `≤`, `⇒`...) trong ManimCE.

---

## 2. Clone & chạy `./setup.sh`

```bash
git clone https://github.com/TonuruRikkon/math-video-studio.git
cd math-video-studio
```

Chọn đúng chế độ phù hợp với máy của bạn:

| Lệnh | Khi nào dùng | Dung lượng `.venv` ước tính |
| :--- | :--- | :--- |
| `./setup.sh` *(mặc định GPU)* | Máy có GPU NVIDIA (CUDA) — khuyên dùng | ~7–8 GB |
| `./setup.sh --cpu` | Máy không có GPU NVIDIA (VieNeu chạy ONNX/CPU) | ~1.5–2 GB |
| `./setup.sh --minimal` | Chỉ muốn test nhẹ bằng `edge_tts` hoặc `silent` | ~1 GB |

`setup.sh` sẽ tự động:
1. Tạo `.venv` với **Python 3.12** qua `uv`.
2. Cài ManimCE, Gradio, Pydantic, PyPDF, Pillow, VieNeu-TTS...
3. Chạy `npm install` để cài **`mathjax-full`** (biên dịch LaTeX ngoại tuyến — không cần TeX Live).
4. Cấp quyền thực thi và gắn lệnh tắt **`mvs`** vào `~/.local/bin/mvs`.

---

## 3. Tải model giọng đọc VieNeu-TTS lần đầu

Chạy **1 lần duy nhất khi có mạng** để tải weights vào `~/.cache/huggingface`:

```bash
HF_HUB_OFFLINE=0 mvs voices
```

Từ lần sau trở đi, `mvs app` và `mvs build` chạy **100% offline**!

---

## 4. Kiểm tra môi trường sau cài đặt

```bash
mvs status
```

Nếu thấy `LaTeX Backend: mathjax`, `TTS Provider: vieneu (Hải Đăng)` là sẵn sàng.

> **Lưu ý nếu terminal báo `command not found: mvs`:**
> Thêm dòng sau vào `~/.bashrc` hoặc `~/.zshrc`, rồi mở terminal mới:
> ```bash
> export PATH="$HOME/.local/bin:$PATH"
> ```

---

## 5. Cách backup dữ liệu dự án (nếu muốn giữ lại kịch bản)

Repo cố tình bỏ qua thư mục `projects/` để không đẩy PDF/video nặng lên GitHub. Nếu muốn sao lưu riêng kịch bản (rất nhẹ, chỉ vài chục KB mỗi chương), bạn chỉ cần copy các file:
- `projects/<ten_bai>/project.json`
- `projects/<ten_bai>/build/plan_chunks/*.json`
- `configs/pronunciation_glossary.json` (nếu có chỉnh thêm)
