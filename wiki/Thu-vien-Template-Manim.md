# 🧩 Thư viện 8 Template ManimCE & Quy tắc LaTeX

Mọi cảnh đều được khóa **safe zone** và tự thu phóng (`fit_box`) để hạn chế tràn khung hình.

![Tất cả 8 template ManimCE](https://raw.githubusercontent.com/TonuruRikkon/math-video-studio/main/docs/assets/templates_grid.png)

---

## 1. Quy tắc vàng cho LaTeX vs Chữ tiếng Việt

| Vị trí | Engine | Cách viết |
| :--- | :--- | :--- |
| **`display_latex`**, **`steps[].latex`** | **MathJax SVG** (vector thuần) | **Chỉ dùng LaTeX ASCII thuần** (`\mathbb{R}^n`, `\begin{bmatrix}...`, `\operatorname{Col}(A)`). Không đặt chữ tiếng Việt có dấu bên trong `\text{...}`. |
| **`title`**, **`bullets`**, **`note`**, **`callout`**, **`items`** | **Pango `MarkupText`** | Viết tiếng Việt tự nhiên + có thể trộn ký hiệu toán: `A^n`, `R^2`, `[6,-5]^T`, `x_{k+1}`, `E_lambda(A)`, `+-`, `<=`, `>=`, `!=`, `->`, `=>` — app tự biên dịch thành mũ/chỉ số thật! |

### Minh họa toán inline (Chương 5 — Đại số tuyến tính)
![Toán inline render với Pango MarkupText](https://raw.githubusercontent.com/TonuruRikkon/math-video-studio/main/docs/assets/inline_math_showcase.png)

---

## 2. Chi tiết cả 8 template & JSON `params`

### 1) `title_card` — Mở đầu chương/bài
```json
{
  "badge": "CHƯƠNG 4 · ĐẠI SỐ TUYẾN TÍNH",
  "hero_title": "KHÔNG GIAN VECTƠ",
  "subtitle": "Tổng hợp kiến thức trọng tâm",
  "institution": "Trường Đại học Công nghệ — ĐHQGHN (UET)"
}
```

### 2) `concept_card` — Định nghĩa, tính chất, ví dụ *(dùng được cho mọi môn)*
```json
{
  "left_title": "Ý chính",
  "right_title": "Biểu diễn toán học",
  "bullets": ["Ý 1 có thể viết R^n, x_k...", "Ý 2...", "Ý 3..."],
  "callout_title": "Lưu ý",
  "callout": "Nhấn mạnh bẫy thường gặp."
}
```

### 3) `formula_derivation` — Biến đổi / chứng minh từng bước
```json
{
  "steps": [
    {"latex": "A x = 7 x", "note": "Giả sử có nghiệm x != 0", "height": 0.44},
    {"latex": "(A - 7I) x = 0", "note": "Đưa về hệ thuần nhất", "height": 0.44}
  ],
  "highlight_last": true
}
```

### 4) `subspace_2d` — Minh họa không gian con trong ℝ²
`params`: `{}`

![subspace_2d](https://raw.githubusercontent.com/TonuruRikkon/math-video-studio/main/docs/assets/tpl_subspace_2d.png)

### 5) `matrix_spaces_diagram` — Sơ đồ `Nul(A)`, `Row(A)`, `Col(A)` & Rank–Nullity
`params`: `{}`

![matrix_spaces_diagram](https://raw.githubusercontent.com/TonuruRikkon/math-video-studio/main/docs/assets/tpl_matrix_spaces.png)

### 6) `basis_change_2d` — Minh họa đổi cơ sở trong ℝ²
```json
{"b1": [2, 1], "b2": [-1, 1], "c1": 3, "c2": 2}
```

![basis_change_2d](https://raw.githubusercontent.com/TonuruRikkon/math-video-studio/main/docs/assets/tpl_basis_change.png)

### 7) `discrete_signal` — Tín hiệu rời rạc & trung bình trượt `M₃`
```json
{"signal": [0, 1, 3, 2, 4, 5, 8, 4, 2, 1, 0]}
```

![discrete_signal](https://raw.githubusercontent.com/TonuruRikkon/math-video-studio/main/docs/assets/tpl_discrete_signal.png)

### 8) `summary_checklist` — Tổng kết 3–5 ý cuối chương
```json
{
  "items": ["Ý cốt lõi 1", "Ý cốt lõi 2", "Ý cốt lõi 3"],
  "outro": "Hẹn gặp lại ở chương tiếp theo!"
}
```
