# 🏠 Math Video Studio — Wiki

Chào mừng đến với **Wiki hướng dẫn chi tiết** của **Math Video Studio** — hệ thống cục bộ chuyển slide bài giảng Đại học (Đại số tuyến tính, Giải tích 1–2, Xác suất thống kê, Học máy...) thành video tổng hợp 1080p bằng **ManimCE + MathJax SVG + VieNeu-TTS**.

![Showcase](https://raw.githubusercontent.com/TonuruRikkon/math-video-studio/main/docs/assets/hero_showcase.png)

## 📚 Mục lục hướng dẫn

| Trang | Nội dung |
| :--- | :--- |
| **[[Cài đặt và Khôi phục\|Cai-dat-va-Khoi-phuc]]** | Cài trên Arch/CachyOS, Ubuntu/Debian, chọn GPU vs CPU, tải cache model VieNeu và khôi phục khi đổi máy. |
| **[[Quy trình tạo video từ PDF\|Quy-trinh-tao-video-tu-PDF]]** | Hướng dẫn từng nút bấm trên 5 tab Gradio, dùng **Prompt Pack ZIP**, xử lý bộ **150+ slide**, duyệt Gate 1 & Gate 2. |
| **[[Tùy chỉnh giọng đọc VieNeu\|Tuy-chinh-giong-doc-VieNeu]]** | Danh sách 25 giọng Bắc/Trung/Nam, `math_mode`, `temperature`, **clone giọng từ 3–5s mẫu**, từ điển phát âm và lọc âm FFmpeg. |
| **[[Thư viện Template Manim\|Thu-vien-Template-Manim]]** | Hình ảnh minh họa & JSON schema cho cả 8 template ManimCE, quy tắc LaTeX ASCII + inline Pango math. |
| **[[CLI và Troubleshooting\|CLI-va-Troubleshooting]]** | Toàn bộ lệnh tắt `mvs`, cơ chế cache SHA-256, xử lý các lỗi thường gặp và tối ưu phần cứng. |

## ⚡ Lối tắt 3 lệnh quan trọng nhất

```bash
mvs app        # Mở giao diện web tại http://127.0.0.1:7860
mvs status     # Kiểm tra GPU, LaTeX engine, video encoder, TTS
mvs voices     # Xem danh sách 25 giọng VieNeu-TTS
```
