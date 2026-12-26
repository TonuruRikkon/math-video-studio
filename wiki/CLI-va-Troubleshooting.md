# 💻 CLI Cheat Sheet & Xử lý lỗi thường gặp

## 1. Bảng lệnh tắt `mvs` (chạy từ mọi thư mục)

```bash
mvs --help                                      # Xem hướng dẫn nhanh
mvs app                                         # Mở giao diện web Gradio (cổng 7860)
mvs app --port 7861 --no-browser                # Mở cổng khác, không tự bật trình duyệt
mvs status                                      # Kiểm tra GPU, LaTeX, encoder, TTS
mvs voices                                      # Liệt kê 25 giọng VieNeu-TTS

# Bóc tách PDF bài giảng
mvs ingest --pdf /duong/dan/file.pdf --project projects/bai_moi --render-images --max-pages 10

# Lập kịch bản theo chunk (hỗ trợ 100–300+ slide)
mvs plan --project projects/bai_moi --prompt-pack --chunk-size 12
mvs merge-chunks --project projects/bai_moi                       # Gộp 1 video duy nhất
mvs merge-chunks --project projects/bai_moi --split-by-section    # Tách nhiều tập

# Kiểm tra schema Gate 1
mvs validate --project projects/bai_moi

# Tạo trước audio / build nháp / xuất 1080p
mvs tts --project projects/bai_moi
mvs build --project projects/bai_moi --quality draft --workers 4
mvs build --project projects/bai_moi --quality final --workers 4
mvs build --project projects/bai_moi --quality final --voice "Ngọc Huyền"
```

### Render hàng loạt nhiều tập (Bash)
```bash
for d in projects/la_chapter5_UET_ep*; do
  HF_HUB_OFFLINE=1 mvs build --project "$d" --quality final
done
```

---

## 2. Cơ chế Cache SHA-256

- **Audio (`build/audio/`)**: hash theo `(provider, voice, ref_audio, math_mode, temperature, spoken_text)`. Đổi bố cục/template không làm chạy lại TTS.
- **Video cảnh (`build/clips/`)**: hash theo `(TEMPLATE_VERSION, beat_json, audio_duration, theme, quality, res, fps)`. Sửa 1 cảnh chỉ render lại đúng cảnh đó!
- **SVG công thức (`build/svgs/`)**: hash theo `(backend, color, display, latex)`.

Muốn dọn dung lượng sau khi đã xuất video xong, có thể xóa thư mục `projects/<ten>/build/manim_media/` (không ảnh hưởng file `.mp4` trong `output/`).

---

## 3. Lỗi thường gặp & cách xử lý

| Triệu chứng | Nguyên nhân & Cách sửa |
| :--- | :--- |
| `command not found: mvs` | Chạy `export PATH="$HOME/.local/bin:$PATH"` hoặc dùng `./run_studio.sh` trực tiếp trong thư mục repo. |
| `VieNeu-TTS` lỗi khi mới cài trên máy khác | Lần đầu cần tải weights có mạng: `HF_HUB_OFFLINE=0 mvs voices`. |
| `zsh: correct 'config' to 'configs' [nyae]?` | Do zsh thấy thư mục `configs/` khi chạy `git config`. Gõ **`n`** rồi Enter (hoặc `nocorrect git config ...`). |
| `QA: ❌ FAIL` dù video phát bình thường | Kiểm tra `output/qa_report_*.json`. Nếu chỉ `av_duration_synced: false` trên bản cũ, hãy `git pull` bản mới (ngưỡng động đã được sửa theo số cảnh). |
| Lỗi Pango hoặc thiếu dấu tiếng Việt | Cài font `Noto Sans` (`sudo pacman -S noto-fonts` hoặc `sudo apt install fonts-noto`). |
| Chữ tiếng Việt bên trong công thức biến mất | Không viết tiếng Việt có dấu trong `display_latex` / `\text{...}`. Đưa tiếng Việt sang `title`, `bullets`, `note`, `callout`. |
| Thiếu VRAM khi chạy song song Ollama + VieNeu | Dừng Ollama (`ollama stop <model>`) trước khi bấm Render để `VieNeu-TTS` dùng GPU sạch sẽ. |
| Thay đổi code trong `studio/` nhưng App chưa nhận | Tắt tiến trình `mvs app` cũ (`Ctrl+C`) rồi chạy lại `mvs app`. |

---

## 4. Tối ưu phần cứng
- **Laptop 6 GB VRAM / 14–16 GB RAM:** `max_render_workers: 4`, `vieneu_batch_size: 4` *(đã kiểm thử mượt trên RTX 4050)*.
- **PC ≥ 32 GB RAM:** có thể tăng `max_render_workers: 6–8` trong `studio.yaml`.
- **Không có GPU NVIDIA:** cài `./setup.sh --cpu`, đặt `vieneu_device: "cpu"` trong `studio.yaml`.
