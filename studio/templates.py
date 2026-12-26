"""Reusable ManimCE academic templates for STEM/Math explainer videos.

All equations are rendered via the pluggable LaTeX->SVG cache (MathJax offline by
default, zero TeX Live dependency). Every template enforces safe zones so text and
formulas never overlap headers, footers, or slide borders.
"""

from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path
from typing import Any

import numpy as np
from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    WHITE,
    Arrow,
    Circle,
    Create,
    DashedLine,
    Dot,
    FadeIn,
    FadeOut,
    GrowArrow,
    Indicate,
    Line,
    MarkupText,
    NumberPlane,
    Rectangle,
    RoundedRectangle,
    Scene,
    SVGMobject,
    Text,
    VGroup,
    ValueTracker,
    always_redraw,
    smooth,
)

from .tex_engine import render_latex_to_svg

# Bump this whenever template geometry changes so cached beat clips invalidate cleanly.
TEMPLATE_VERSION = "1.2.0"

_GREEK_WORD_MAP = {
    "lambda": "λ",
    "mu": "μ",
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "epsilon": "ε",
    "theta": "θ",
    "sigma": "σ",
    "omega": "ω",
    "pi": "π",
}
_MATH_SUB_BASE = r"(?:[A-Za-z]|λ|μ|α|β|γ|δ|ε|θ|σ|ω|π)"


def math_text_to_pango(raw: str) -> tuple[str, bool]:
    """Convert inline plain/LaTeX math inside Vietnamese text to safe Pango markup.

    Returns (pango_string, uses_markup).
    """
    if not raw:
        return "", False

    changed = False
    s = raw

    # Strip wrapping $...$ delimiters while remembering math formatting is active
    if "$" in s:
        s = s.replace("$", "")
        changed = True

    # Normalize common plain-text math operators & Greek words before XML escaping
    for cmd, sym in [
        (r"\lambda", "λ"),
        (r"\mu", "μ"),
        (r"\alpha", "α"),
        (r"\beta", "β"),
        (r"\gamma", "γ"),
        (r"\delta", "δ"),
        (r"\theta", "θ"),
        (r"\sigma", "σ"),
        (r"\omega", "ω"),
        (r"\pi", "π"),
        (r"\cdot", "·"),
        (r"\times", "×"),
        (r"\leq", "≤"),
        (r"\le", "≤"),
        (r"\geq", "≥"),
        (r"\ge", "≥"),
        (r"\neq", "≠"),
        (r"\in", "∈"),
        (r"\notin", "∉"),
        (r"\subset", "⊂"),
        (r"\subseteq", "⊆"),
        (r"\to", "→"),
        (r"\implies", "⇒"),
        (r"\iff", "⇔"),
        (r"\pm", "±"),
        (r"\infty", "∞"),
        (r"\mathbb{R}", "ℝ"),
        (r"\mathbb{Z}", "ℤ"),
        (r"\mathbb{N}", "ℕ"),
        (r"\mathbb{C}", "ℂ"),
    ]:
        if cmd in s:
            s = s.replace(cmd, sym)
            changed = True

    # Replace ASCII shorthand operators cleanly
    for src, dst in [("+-", "±"), ("<=>", "⇔"), ("=>", "⇒"), ("->", "→"), ("<=", "≤"), (">=", "≥"), ("!=", "≠")]:
        if src in s:
            s = s.replace(src, dst)
            changed = True

    # Replace bare Greek words (e.g. lambda, lambda_1, E_lambda) without breaking Vietnamese
    def _greek_repl(m: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        return _GREEK_WORD_MAP[m.group(1)]

    s = re.sub(
        r"(?<![A-Za-z])(" + "|".join(_GREEK_WORD_MAP.keys()) + r")(?=$|[^A-Za-z])",
        _greek_repl,
        s,
    )
    # Also handle E_lambda, v_alpha, etc. where underscore precedes Greek word
    for word, sym in _GREEK_WORD_MAP.items():
        if f"_{word}" in s:
            s = s.replace(f"_{word}", f"_{sym}")
            changed = True

    # Double-struck blackboard spaces: R^n -> ℝ^n, C^n -> ℂ^n, Z^n -> ℤ^n, N^n -> ℕ^n
    for plain_b, bb_b in [("R", "ℝ"), ("C", "ℂ"), ("Z", "ℤ"), ("N", "ℕ")]:
        if re.search(rf"(?<![A-Za-z]){plain_b}\^", s):
            s = re.sub(rf"(?<![A-Za-z]){plain_b}\^", f"{bb_b}^", s)
            changed = True

    # Escape XML entities so expressions like `x < 1` or `a & b` never break Pango
    s = html.escape(s, quote=False)

    # Superscripts: ^{...} and ^token (handles A^x, A^n, P^T, [6,-5]^T, |-0.02+0.21i|^2, (A-I)^2)
    def _sup_brace(m: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        return f"<sup>{m.group(1)}</sup>"

    def _sup_simple(m: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        return f"<sup>{m.group(1)}</sup>"

    s = re.sub(r"\^\{([^}]+)\}", _sup_brace, s)
    s = re.sub(r"\^([A-Za-z0-9λμαβγδθσωπ+\-]+)", _sup_simple, s)

    # Subscripts: _{...} and math-variable _token (handles Av_k, 4x_2, 2x_1, E_λ, while avoiding lowercase snake_case)
    def _sub_brace(m: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        return f"{m.group(1)}<sub>{m.group(2)}</sub>"

    def _sub_simple(m: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        return f"{m.group(1)}<sub>{m.group(2)}</sub>"

    s = re.sub(rf"(?<![a-z_])({_MATH_SUB_BASE})_\{{([^}}]+)\}}", _sub_brace, s)
    s = re.sub(rf"(?<![a-z_])({_MATH_SUB_BASE})_([A-Za-z0-9λμαβγδθσωπ+\-]+)", _sub_simple, s)
    # Catch any remaining explicit _{...}
    s = re.sub(r"_\{([^}]+)\}", lambda m: f"<sub>{m.group(1)}</sub>", s)

    return s, changed


def fit_box(mob, max_width: float | None = None, max_height: float | None = None):
    if max_width is not None and mob.width > max_width and mob.width > 0:
        mob.scale(max_width / mob.width)
    if max_height is not None and mob.height > max_height and mob.height > 0:
        mob.scale(max_height / mob.height)
    return mob


def wrap_vietnamese(text: str, max_chars: int = 48) -> str:
    words = text.split()
    if not words:
        return ""
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return "\n".join(lines)


class StudioBeatScene(Scene):
    """Base ManimCE Scene configured from a JSON payload exported by render.py."""

    def load_payload(self) -> dict[str, Any]:
        payload_path = os.environ.get("MVS_PAYLOAD_PATH")
        if not payload_path:
            raise RuntimeError("Missing MVS_PAYLOAD_PATH environment variable.")
        return json.loads(Path(payload_path).read_text(encoding="utf-8"))

    def setup_context(self) -> None:
        self.payload = self.load_payload()
        self.beat: dict[str, Any] = self.payload["beat"]
        self.theme: dict[str, Any] = self.payload["theme"]
        self.palette: dict[str, str] = self.theme["palette"]
        self.typo: dict[str, Any] = self.theme["typography"]
        self.svg_cache_dir = Path(self.payload["svg_cache_dir"])
        self.latex_backend: str = self.payload.get("latex_backend", "mathjax")
        self.target_duration: float = float(self.payload["target_duration_sec"])
        self.progress_frac: float = float(self.payload.get("progress_frac", 0.0))
        self.beat_index: int = int(self.payload.get("beat_index", 1))
        self.total_beats: int = int(self.payload.get("total_beats", 1))

        self.camera.background_color = self.palette["background"]
        self.font_vi = self.typo.get("font_vi", "Noto Sans")

    # ---- Helpers ----
    def vi_text(
        self,
        text: str,
        size: int = 22,
        color: str | None = None,
        weight: str = "NORMAL",
        max_width: float | None = None,
        max_height: float | None = None,
        wrap: int | None = None,
        line_spacing: float = 1.25,
    ):
        content = wrap_vietnamese(text, wrap) if wrap else text
        markup, has_math = math_text_to_pango(content)
        if has_math:
            mob = MarkupText(
                markup,
                font=self.font_vi,
                font_size=size,
                color=color or self.palette["text"],
                weight=weight,
                line_spacing=line_spacing,
            )
        else:
            mob = Text(
                content,
                font=self.font_vi,
                font_size=size,
                color=color or self.palette["text"],
                weight=weight,
                line_spacing=line_spacing,
            )
        return fit_box(mob, max_width, max_height)

    def math_svg(
        self,
        latex: str,
        color: str | None = None,
        height: float = 0.58,
        max_width: float | None = None,
        display: bool = True,
    ) -> SVGMobject:
        svg_path = render_latex_to_svg(
            latex=latex,
            cache_dir=self.svg_cache_dir,
            color=color or self.palette["text"],
            display=display,
            backend=self.latex_backend,
        )
        mob = SVGMobject(str(svg_path), use_svg_cache=False)
        mob.set_fill(color or self.palette["text"], opacity=1.0)
        mob.set_stroke(width=0)
        if mob.height > 0:
            mob.scale(height / mob.height)
        return fit_box(mob, max_width=max_width)

    def panel(
        self,
        width: float,
        height: float,
        fill: str | None = None,
        stroke: str | None = None,
        radius: float = 0.16,
        stroke_width: float = 1.6,
        fill_opacity: float = 0.96,
    ) -> RoundedRectangle:
        return RoundedRectangle(
            corner_radius=radius,
            width=width,
            height=height,
            fill_color=fill or self.palette["surface"],
            fill_opacity=fill_opacity,
            stroke_color=stroke or self.palette["border"],
            stroke_width=stroke_width,
        )

    def build_chrome(self, show_title: bool = True) -> VGroup:
        """Header bar, slide reference pill, and thin bottom progress bar."""
        chrome = VGroup()
        # Top subtle accent bar
        top_bar = Rectangle(
            width=14.222,
            height=0.08,
            fill_color=self.palette["primary"],
            fill_opacity=1.0,
            stroke_width=0,
        ).to_edge(UP, buff=0)
        chrome.add(top_bar)

        if show_title:
            section = self.beat.get("section", "")
            pages = self.beat.get("source_pages", [])
            page_label = (
                f"Slide tr. {pages[0]}"
                if len(pages) == 1
                else (f"Slide tr. {pages[0]}–{pages[-1]}" if pages else "")
            )
            title_mob = self.vi_text(
                self.beat["title"],
                size=28,
                weight="BOLD",
                color=self.palette["text"],
                max_width=9.2,
            ).to_edge(UP, buff=0.34).to_edge(LEFT, buff=0.65)
            chrome.add(title_mob)

            if section:
                sec_txt_mini = self.vi_text(
                    section.upper(), size=11, color=self.palette["secondary"], weight="BOLD", max_width=6.0
                )
                sec_txt_mini.next_to(title_mob, UP, buff=0.07, aligned_edge=LEFT)
                # Shift title slightly down if badge crowds top bar
                if sec_txt_mini.get_top()[1] > 3.83:
                    title_mob.shift(DOWN * 0.14)
                    sec_txt_mini.next_to(title_mob, UP, buff=0.06, aligned_edge=LEFT)
                chrome.add(sec_txt_mini)

            if page_label:
                p_txt = self.vi_text(page_label, size=13, color=self.palette["accent"], weight="MEDIUM")
                p_bg = self.panel(
                    p_txt.width + 0.36,
                    p_txt.height + 0.2,
                    fill=self.palette["surface_alt"],
                    stroke=self.palette["accent"],
                    radius=0.12,
                    stroke_width=1.2,
                )
                pill = VGroup(p_bg, p_txt).to_edge(UP, buff=0.34).to_edge(RIGHT, buff=0.65)
                chrome.add(pill)

            divider = Line(
                start=LEFT * 6.46 + UP * 2.75,
                end=RIGHT * 6.46 + UP * 2.75,
                color=self.palette["border"],
                stroke_width=1.3,
            )
            chrome.add(divider)

        # Bottom progress track
        track = Rectangle(
            width=14.222,
            height=0.06,
            fill_color=self.palette["surface_alt"],
            fill_opacity=1.0,
            stroke_width=0,
        ).to_edge(DOWN, buff=0)
        prog_w = max(0.08, 14.222 * self.progress_frac)
        prog = Rectangle(
            width=prog_w,
            height=0.06,
            fill_color=self.palette["accent"],
            fill_opacity=1.0,
            stroke_width=0,
        ).to_edge(DOWN, buff=0).to_edge(LEFT, buff=0)
        footer_note = self.vi_text(
            f"UET · Đại số tuyến tính   |   Cảnh {self.beat_index}/{self.total_beats}",
            size=12,
            color=self.palette["text_muted"],
        ).to_edge(DOWN, buff=0.16).to_edge(LEFT, buff=0.65)
        chrome.add(track, prog, footer_note)
        return chrome

    def wait_remaining(self, fade_out_sec: float = 0.0) -> None:
        elapsed = float(self.renderer.time)
        rem = self.target_duration - elapsed - fade_out_sec
        if rem > 0.04:
            self.wait(rem)

    def construct(self) -> None:
        self.setup_context()
        template = self.beat["template"]
        dispatch = {
            "title_card": self.render_title_card,
            "concept_card": self.render_concept_card,
            "formula_derivation": self.render_formula_derivation,
            "subspace_2d": self.render_subspace_2d,
            "matrix_spaces_diagram": self.render_matrix_spaces_diagram,
            "basis_change_2d": self.render_basis_change_2d,
            "discrete_signal": self.render_discrete_signal,
            "summary_checklist": self.render_summary_checklist,
        }
        handler = dispatch.get(template)
        if not handler:
            raise ValueError(f"Unknown template: {template}")
        handler()
        self.wait_remaining()

    # ================================================================
    # TEMPLATE 1: title_card
    # ================================================================
    def render_title_card(self) -> None:
        p = self.beat.get("params", {})
        # Subtle animated background grid
        plane = NumberPlane(
            x_range=[-8, 8, 1],
            y_range=[-5, 5, 1],
            background_line_style={
                "stroke_color": self.palette["border"],
                "stroke_width": 0.9,
                "stroke_opacity": 0.28,
            },
            axis_config={
                "stroke_color": self.palette["primary"],
                "stroke_width": 1.2,
                "stroke_opacity": 0.35,
            },
        )
        # Decorative basis arrows in lower corner (clear of institution text)
        e1 = Arrow(
            plane.c2p(4.4, -2.95),
            plane.c2p(6.1, -2.45),
            buff=0,
            color=self.palette["primary"],
            stroke_width=4,
            max_tip_length_to_length_ratio=0.15,
        )
        e2 = Arrow(
            plane.c2p(4.4, -2.95),
            plane.c2p(4.0, -1.35),
            buff=0,
            color=self.palette["accent"],
            stroke_width=4,
            max_tip_length_to_length_ratio=0.15,
        )
        bg_group = VGroup(plane, e1, e2)
        bg_group.set_opacity(0.65)

        badge_txt = self.vi_text(
            p.get("badge", "CHƯƠNG 4 · ĐẠI SỐ TUYẾN TÍNH"),
            size=15,
            weight="BOLD",
            color=self.palette["accent"],
        )
        badge_bg = self.panel(
            badge_txt.width + 0.5,
            0.48,
            fill=self.palette["surface_alt"],
            stroke=self.palette["accent"],
            radius=0.22,
            stroke_width=1.4,
        )
        badge = VGroup(badge_bg, badge_txt)

        hero = self.vi_text(
            p.get("hero_title", self.beat["title"]),
            size=48,
            weight="BOLD",
            color=self.palette["text"],
            max_width=11.6,
        )
        subtitle = self.vi_text(
            p.get("subtitle", ""),
            size=24,
            color=self.palette["secondary"],
            max_width=10.8,
        )
        institution = self.vi_text(
            p.get("institution", "Trường Đại học Công nghệ — ĐHQGHN"),
            size=17,
            color=self.palette["text_muted"],
            max_width=10.5,
        )

        # Equation chip if provided
        stack = VGroup(badge, hero)
        if p.get("subtitle"):
            stack.add(subtitle)
        if self.beat.get("display_latex"):
            eq = self.math_svg(
                self.beat["display_latex"][0],
                color=self.palette["text"],
                height=0.62,
                max_width=9.5,
            )
            eq_card = self.panel(eq.width + 0.7, eq.height + 0.36, stroke=self.palette["primary"])
            stack.add(VGroup(eq_card, eq))
        stack.add(institution)
        stack.arrange(DOWN, buff=0.38).move_to(UP * 0.15)

        chrome = self.build_chrome(show_title=False)
        self.add(plane, chrome)
        self.play(GrowArrow(e1), GrowArrow(e2), FadeIn(badge, shift=DOWN * 0.15), run_time=0.8)
        self.play(FadeIn(hero, shift=UP * 0.25), run_time=0.8)
        if p.get("subtitle"):
            self.play(FadeIn(subtitle, shift=UP * 0.15), run_time=0.6)
        if len(stack) >= 5:
            self.play(FadeIn(stack[3], shift=UP * 0.12), run_time=0.7)
        self.play(FadeIn(institution), run_time=0.5)

    # ================================================================
    # TEMPLATE 2: concept_card
    # ================================================================
    def render_concept_card(self) -> None:
        p = self.beat.get("params", {})
        chrome = self.build_chrome()
        self.add(chrome)

        bullets: list[str] = p.get("bullets", [])
        formulas: list[str] = self.beat.get("display_latex", [])
        callout: str = p.get("callout", "")
        callout_title: str = p.get("callout_title", "Ý tưởng cốt lõi")

        # Left column: conceptual bullets
        left_w = 6.2
        left_h = 4.65 if callout else 5.05
        left_card = self.panel(left_w, left_h, stroke=self.palette["border"]).move_to(
            LEFT * 3.35 + DOWN * 0.1
        )
        left_header = self.vi_text(
            p.get("left_title", "Kiến thức trọng tâm"),
            size=19,
            weight="BOLD",
            color=self.palette["secondary"],
            max_width=5.6,
        ).next_to(left_card.get_top(), DOWN, buff=0.28).align_to(left_card.get_left(), LEFT).shift(RIGHT * 0.32)

        bullet_group = VGroup()
        for b in bullets:
            dot = Circle(radius=0.07, fill_color=self.palette["accent"], fill_opacity=1, stroke_width=0)
            txt = self.vi_text(b, size=18, color=self.palette["text"], wrap=42, max_width=5.25, max_height=0.95)
            dot.align_to(txt.get_top(), UP).shift(DOWN * 0.08)
            row = VGroup(dot, txt).arrange(RIGHT, buff=0.18, aligned_edge=UP)
            bullet_group.add(row)
        if len(bullet_group) > 0:
            bullet_group.arrange(DOWN, buff=0.28, aligned_edge=LEFT)
            fit_box(bullet_group, max_width=5.55, max_height=left_h - 1.05)
            bullet_group.next_to(left_header, DOWN, buff=0.3, aligned_edge=LEFT)

        # Right column: crisp formula stack
        right_w = 6.15
        right_card = self.panel(right_w, left_h, stroke=self.palette["primary"]).move_to(
            RIGHT * 3.35 + DOWN * 0.1
        )
        right_header = self.vi_text(
            p.get("right_title", "Biểu diễn toán học"),
            size=19,
            weight="BOLD",
            color=self.palette["primary"],
            max_width=5.5,
        ).next_to(right_card.get_top(), DOWN, buff=0.28).align_to(right_card.get_left(), LEFT).shift(RIGHT * 0.32)

        eq_group = VGroup()
        for fx in formulas:
            is_tall = any(tok in fx for tok in (r"\sum", r"\int", r"\frac", r"\begin{bmatrix}", r"\begin{cases}"))
            target_h = float(p.get("formula_height", 0.50)) * (1.72 if is_tall else 1.0)
            eq = self.math_svg(
                fx,
                color=self.palette["text"],
                height=target_h,
                max_width=5.35,
            )
            eq_box = self.panel(
                min(5.55, max(3.4, eq.width + 0.55)),
                eq.height + 0.38,
                fill=self.palette["surface_alt"],
                stroke=self.palette["border"],
                radius=0.12,
                stroke_width=1.2,
            )
            eq.move_to(eq_box.get_center())
            eq_group.add(VGroup(eq_box, eq))
        if len(eq_group) > 0:
            eq_group.arrange(DOWN, buff=0.26)
            fit_box(eq_group, max_width=5.6, max_height=left_h - 1.05)
            eq_group.move_to(right_card.get_center() + DOWN * 0.22)

        self.play(
            FadeIn(left_card, shift=UP * 0.15),
            FadeIn(left_header),
            FadeIn(right_card, shift=UP * 0.15),
            FadeIn(right_header),
            run_time=0.7,
        )

        # Reveal bullets and formulas in gentle rhythm
        max_steps = max(len(bullet_group), len(eq_group), 1)
        per_step = min(1.3, max(0.55, (self.target_duration - 2.6) / max_steps))
        for i in range(max_steps):
            anims = []
            if i < len(bullet_group):
                anims.append(FadeIn(bullet_group[i], shift=RIGHT * 0.15))
            if i < len(eq_group):
                anims.append(FadeIn(eq_group[i], shift=UP * 0.15))
            if anims:
                self.play(*anims, run_time=min(0.75, per_step))
                if per_step > 0.78:
                    self.wait(min(0.45, per_step - 0.75))

        if callout:
            c_txt = self.vi_text(
                f"{callout_title}:  {callout}",
                size=16,
                color=self.palette["text"],
                weight="MEDIUM",
                max_width=12.1,
            )
            c_bar = self.panel(
                12.85,
                0.68,
                fill=self.palette["surface_alt"],
                stroke=self.palette["accent"],
                radius=0.12,
                stroke_width=1.4,
            ).move_to(DOWN * 2.95)
            c_txt.move_to(c_bar.get_center())
            self.play(FadeIn(c_bar, shift=UP * 0.1), FadeIn(c_txt), run_time=0.6)

    # ================================================================
    # TEMPLATE 3: formula_derivation
    # ================================================================
    def render_formula_derivation(self) -> None:
        p = self.beat.get("params", {})
        self.add(self.build_chrome())

        steps: list[dict[str, str]] = p.get("steps", [])
        if not steps:
            steps = [{"latex": lx, "note": ""} for lx in self.beat.get("display_latex", [])]

        rows = VGroup()
        n = max(1, len(steps))
        row_h = min(1.22, 4.9 / n)
        for idx, st in enumerate(steps):
            num_txt = self.vi_text(str(idx + 1), size=16, weight="BOLD", color=self.palette["background"])
            num_circ = Circle(radius=0.22, fill_color=self.palette["accent"], fill_opacity=1, stroke_width=0)
            badge = VGroup(num_circ, num_txt)

            eq = self.math_svg(
                st["latex"],
                color=self.palette["text"],
                height=float(st.get("height", 0.56)),
                max_width=7.1,
            )
            note_str = st.get("note", "")
            note_mob = (
                self.vi_text(note_str, size=16, color=self.palette["secondary"], wrap=34, max_width=4.0)
                if note_str
                else VGroup()
            )
            card = self.panel(12.6, max(0.85, row_h - 0.14), stroke=self.palette["border"], radius=0.14)
            badge.move_to(card.get_left() + RIGHT * 0.52)
            eq.move_to(card.get_left() + RIGHT * (1.1 + eq.width / 2))
            if note_str:
                note_mob.move_to(card.get_right() + LEFT * (0.45 + note_mob.width / 2))
                rows.add(VGroup(card, badge, eq, note_mob))
            else:
                eq.move_to(card.get_center())
                rows.add(VGroup(card, badge, eq))

        rows.arrange(DOWN, buff=0.2).move_to(DOWN * 0.25)
        fit_box(rows, max_height=5.2)

        per_step = min(1.6, max(0.65, (self.target_duration - 1.5) / n))
        for i, row in enumerate(rows):
            self.play(FadeIn(row, shift=UP * 0.16), run_time=min(0.75, per_step))
            if i == len(rows) - 1 and p.get("highlight_last", True):
                self.play(
                    row[0].animate.set_stroke(color=self.palette["success"], width=2.6),
                    run_time=0.45,
                )
            if per_step > 0.8:
                self.wait(min(0.55, per_step - 0.75))

    # ================================================================
    # TEMPLATE 4: subspace_2d (Line through origin vs shifted line)
    # ================================================================
    def render_subspace_2d(self) -> None:
        p = self.beat.get("params", {})
        self.add(self.build_chrome())

        plane = NumberPlane(
            x_range=[-4, 4, 1],
            y_range=[-3, 3, 1],
            x_length=6.8,
            y_length=4.9,
            background_line_style={
                "stroke_color": self.palette["border"],
                "stroke_width": 1.0,
                "stroke_opacity": 0.45,
            },
            axis_config={
                "stroke_color": self.palette["text_muted"],
                "stroke_width": 1.6,
            },
        ).move_to(LEFT * 2.95 + DOWN * 0.2)

        origin_dot = Dot(plane.c2p(0, 0), radius=0.09, color=self.palette["accent"])
        origin_lbl = self.math_svg(r"0", color=self.palette["accent"], height=0.28).next_to(
            origin_dot, DOWN + LEFT, buff=0.1
        )

        # Valid subspace: line through origin y = 0.5x
        line_ok = Line(
            plane.c2p(-3.6, -1.8),
            plane.c2p(3.6, 1.8),
            color=self.palette["success"],
            stroke_width=4.5,
        )
        lbl_ok = self.vi_text("Đi qua gốc → Không gian con", size=14, color=self.palette["success"], weight="BOLD")
        lbl_ok.next_to(plane.c2p(-1.95, -1.05), DOWN, buff=0.22)

        # Invalid set: line x1 + x2 = 2 (from UET slide 13!)
        line_bad = DashedLine(
            plane.c2p(-0.8, 2.8),
            plane.c2p(3.8, -1.8),
            color=self.palette["danger"],
            stroke_width=4.0,
            dash_length=0.14,
        )
        lbl_bad = self.math_svg(r"x_1 + x_2 = 2", color=self.palette["danger"], height=0.34).next_to(
            plane.c2p(0.5, 1.9), RIGHT, buff=0.18
        )

        # Right panel: checklist of 3 conditions
        card = self.panel(5.35, 4.9, stroke=self.palette["border"]).move_to(RIGHT * 3.7 + DOWN * 0.2)
        hdr = self.vi_text("3 điều kiện không gian con", size=19, weight="BOLD", color=self.palette["secondary"])
        hdr.next_to(card.get_top(), DOWN, buff=0.32).align_to(card.get_left(), LEFT).shift(RIGHT * 0.35)

        conds = p.get(
            "conditions",
            [
                (r"0_V \in H", "Chứa vectơ không", True),
                (r"u + v \in H", "Đóng với phép cộng", True),
                (r"cu \in H", "Đóng với nhân vô hướng", True),
            ],
        )
        cond_items = VGroup()
        for latex_c, desc_c, _ in conds:
            eq = self.math_svg(latex_c, color=self.palette["text"], height=0.36, max_width=1.72)
            ds = self.vi_text(desc_c, size=14, color=self.palette["text_muted"], max_width=2.45)
            box = self.panel(4.65, 0.78, fill=self.palette["surface_alt"], stroke=self.palette["border"], radius=0.1)
            eq.move_to(box.get_left() + RIGHT * 1.02)
            ds.move_to(box.get_right() + LEFT * (0.24 + ds.width / 2))
            cond_items.add(VGroup(box, eq, ds))
        cond_items.arrange(DOWN, buff=0.22).next_to(hdr, DOWN, buff=0.3, aligned_edge=LEFT)

        tip_box = self.panel(4.65, 0.9, fill=self.palette["surface_alt"], stroke=self.palette["danger"], radius=0.12)
        tip_txt = self.vi_text(
            "Kiểm tra nhanh: không chứa 0\nthì LOẠI ngay!",
            size=15,
            color=self.palette["danger"],
            weight="BOLD",
            max_width=4.2,
        )
        tip = VGroup(tip_box, tip_txt).next_to(cond_items, DOWN, buff=0.32)

        # Animated vector scaling along valid subspace
        t = ValueTracker(1.2)
        dyn_vec = always_redraw(
            lambda: Arrow(
                plane.c2p(0, 0),
                plane.c2p(t.get_value(), 0.5 * t.get_value()),
                buff=0,
                color=self.palette["primary"],
                stroke_width=5,
                max_tip_length_to_length_ratio=0.16,
            )
        )

        self.play(Create(plane), FadeIn(card), FadeIn(hdr), run_time=0.8)
        self.play(FadeIn(origin_dot), FadeIn(origin_lbl), FadeIn(cond_items), run_time=0.8)
        self.play(Create(line_ok), FadeIn(lbl_ok, shift=UP * 0.1), run_time=0.8)
        self.add(dyn_vec)
        self.play(t.animate.set_value(2.8), run_time=1.0, rate_func=smooth)
        self.play(t.animate.set_value(-2.2), run_time=1.1, rate_func=smooth)
        self.play(t.animate.set_value(1.6), run_time=0.8, rate_func=smooth)
        self.play(Create(line_bad), FadeIn(lbl_bad), FadeIn(tip, shift=UP * 0.12), run_time=0.9)
        self.play(Indicate(origin_dot, color=self.palette["accent"], scale_factor=1.7), run_time=0.7)

    # ================================================================
    # TEMPLATE 5: matrix_spaces_diagram (Nul A, Col A, Row A + Rank-Nullity)
    # ================================================================
    def render_matrix_spaces_diagram(self) -> None:
        self.add(self.build_chrome())

        # Domain box R^n
        dom = self.panel(4.2, 3.85, fill=self.palette["surface"], stroke=self.palette["primary"], radius=0.22)
        dom.move_to(LEFT * 4.0 + UP * 0.15)
        dom_lbl = self.math_svg(r"\mathbb{R}^n", color=self.palette["primary"], height=0.50).next_to(
            dom.get_top(), DOWN, buff=0.22
        )

        row_box = self.panel(3.5, 1.15, fill=self.palette["surface_alt"], stroke=self.palette["secondary"], radius=0.14)
        row_box.move_to(dom.get_center() + UP * 0.45)
        row_tex = self.math_svg(r"\operatorname{Row}(A)", color=self.palette["secondary"], height=0.38).move_to(
            row_box.get_center() + UP * 0.16
        )
        row_dim = self.vi_text("dim = rank A", size=14, color=self.palette["text_muted"]).move_to(
            row_box.get_center() + DOWN * 0.25
        )

        nul_box = self.panel(3.5, 1.15, fill=self.palette["surface_alt"], stroke=self.palette["danger"], radius=0.14)
        nul_box.move_to(dom.get_center() + DOWN * 0.98)
        nul_tex = self.math_svg(r"\operatorname{Nul}(A)", color=self.palette["danger"], height=0.38).move_to(
            nul_box.get_center() + UP * 0.16
        )
        nul_dim = self.vi_text("dim = nullity A", size=14, color=self.palette["text_muted"]).move_to(
            nul_box.get_center() + DOWN * 0.25
        )

        # Codomain box R^m
        cod = self.panel(4.2, 3.85, fill=self.palette["surface"], stroke=self.palette["success"], radius=0.22)
        cod.move_to(RIGHT * 4.0 + UP * 0.15)
        cod_lbl = self.math_svg(r"\mathbb{R}^m", color=self.palette["success"], height=0.50).next_to(
            cod.get_top(), DOWN, buff=0.22
        )

        col_box = self.panel(3.5, 1.25, fill=self.palette["surface_alt"], stroke=self.palette["success"], radius=0.14)
        col_box.move_to(cod.get_center() + UP * 0.45)
        col_tex = self.math_svg(r"\operatorname{Col}(A)", color=self.palette["success"], height=0.38).move_to(
            col_box.get_center() + UP * 0.16
        )
        col_dim = self.vi_text("dim = rank A", size=14, color=self.palette["text_muted"]).move_to(
            col_box.get_center() + DOWN * 0.26
        )

        zero_dot = Dot(cod.get_center() + DOWN * 0.98 + LEFT * 0.55, radius=0.11, color=self.palette["accent"])
        zero_tex = self.math_svg(r"0 \in \mathbb{R}^m", color=self.palette["accent"], height=0.34).next_to(
            zero_dot, RIGHT, buff=0.18
        )

        # Arrows across
        top_arrow = Arrow(
            row_box.get_right(), col_box.get_left(), buff=0.18, color=self.palette["secondary"], stroke_width=4
        )
        map_lbl = self.math_svg(r"x \mapsto Ax", color=self.palette["text"], height=0.40).next_to(
            top_arrow, UP, buff=0.16
        )
        bot_arrow = Arrow(
            nul_box.get_right(), zero_dot.get_left(), buff=0.18, color=self.palette["danger"], stroke_width=3.5
        )
        bot_lbl = self.math_svg(r"Ax = 0", color=self.palette["danger"], height=0.34).next_to(
            bot_arrow, DOWN, buff=0.16
        )

        # Rank-Nullity Theorem pill at bottom
        rn_eq = self.math_svg(
            r"\operatorname{rank}(A) + \operatorname{nullity}(A) = n",
            color=self.palette["accent"],
            height=0.52,
            max_width=8.6,
        )
        rn_box = self.panel(
            9.2, 0.98, fill=self.palette["surface_alt"], stroke=self.palette["accent"], radius=0.16, stroke_width=2.2
        ).move_to(DOWN * 2.55)
        rn_eq.move_to(rn_box.get_center())

        self.play(FadeIn(dom), FadeIn(dom_lbl), FadeIn(cod), FadeIn(cod_lbl), run_time=0.7)
        self.play(FadeIn(row_box), FadeIn(row_tex), FadeIn(row_dim), run_time=0.6)
        self.play(GrowArrow(top_arrow), FadeIn(map_lbl), FadeIn(col_box), FadeIn(col_tex), FadeIn(col_dim), run_time=0.9)
        self.play(FadeIn(nul_box), FadeIn(nul_tex), FadeIn(nul_dim), run_time=0.6)
        self.play(GrowArrow(bot_arrow), FadeIn(bot_lbl), FadeIn(zero_dot), FadeIn(zero_tex), run_time=0.8)
        self.play(FadeIn(rn_box, shift=UP * 0.15), FadeIn(rn_eq, shift=UP * 0.15), run_time=0.8)
        self.play(Indicate(rn_box, color=self.palette["accent"], scale_factor=1.03), run_time=0.7)

    # ================================================================
    # TEMPLATE 6: basis_change_2d (Slide 53: b1=(2,1), b2=(-1,1), x=(4,5))
    # ================================================================
    def render_basis_change_2d(self) -> None:
        p = self.beat.get("params", {})
        self.add(self.build_chrome())

        b1_xy = p.get("b1", [2, 1])
        b2_xy = p.get("b2", [-1, 1])
        c1 = float(p.get("c1", 3))
        c2 = float(p.get("c2", 2))
        x_xy = [c1 * b1_xy[0] + c2 * b2_xy[0], c1 * b1_xy[1] + c2 * b2_xy[1]]

        plane = NumberPlane(
            x_range=[-3, 7, 1],
            y_range=[-1, 6, 1],
            x_length=6.8,
            y_length=4.76,
            background_line_style={
                "stroke_color": self.palette["border"],
                "stroke_width": 0.9,
                "stroke_opacity": 0.35,
            },
            axis_config={
                "stroke_color": self.palette["text_muted"],
                "stroke_width": 1.4,
            },
        ).move_to(LEFT * 3.05 + DOWN * 0.25)

        # Tilted basis grid lines clipped neatly inside the plane rectangle
        skew_lines = VGroup()
        x_lo, x_hi = plane.x_range[0], plane.x_range[1]
        y_lo, y_hi = plane.y_range[0], plane.y_range[1]

        def clip_seg(p0, p1):
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            t0, t1 = 0.0, 1.0
            for pp, qq in [(-dx, p0[0] - x_lo), (dx, x_hi - p0[0]), (-dy, p0[1] - y_lo), (dy, y_hi - p0[1])]:
                if abs(pp) < 1e-9:
                    if qq < 0:
                        return None
                else:
                    r = qq / pp
                    if pp < 0:
                        t0 = max(t0, r)
                    else:
                        t1 = min(t1, r)
            if t0 >= t1:
                return None
            return (p0[0] + t0 * dx, p0[1] + t0 * dy), (p0[0] + t1 * dx, p0[1] + t1 * dy)

        for k in range(-4, 6):
            seg = clip_seg(
                (k * b1_xy[0] - 6 * b2_xy[0], k * b1_xy[1] - 6 * b2_xy[1]),
                (k * b1_xy[0] + 6 * b2_xy[0], k * b1_xy[1] + 6 * b2_xy[1]),
            )
            if seg:
                skew_lines.add(
                    Line(plane.c2p(*seg[0]), plane.c2p(*seg[1]), color=self.palette["primary"], stroke_width=0.9, stroke_opacity=0.26)
                )
        for k in range(-4, 6):
            seg = clip_seg(
                (-6 * b1_xy[0] + k * b2_xy[0], -6 * b1_xy[1] + k * b2_xy[1]),
                (6 * b1_xy[0] + k * b2_xy[0], 6 * b1_xy[1] + k * b2_xy[1]),
            )
            if seg:
                skew_lines.add(
                    Line(plane.c2p(*seg[0]), plane.c2p(*seg[1]), color=self.palette["accent"], stroke_width=0.9, stroke_opacity=0.26)
                )

        arr_b1 = Arrow(plane.c2p(0, 0), plane.c2p(*b1_xy), buff=0, color=self.palette["primary"], stroke_width=4.5)
        arr_b2 = Arrow(plane.c2p(0, 0), plane.c2p(*b2_xy), buff=0, color=self.palette["accent"], stroke_width=4.5)
        lbl_b1 = self.math_svg(r"b_1", color=self.palette["primary"], height=0.33).next_to(arr_b1.get_end(), DOWN, buff=0.1)
        lbl_b2 = self.math_svg(r"b_2", color=self.palette["accent"], height=0.33).next_to(arr_b2.get_end(), LEFT, buff=0.1)

        # Scaled components c1*b1 + c2*b2 -> x
        p_mid = [c1 * b1_xy[0], c1 * b1_xy[1]]
        seg1 = Arrow(plane.c2p(0, 0), plane.c2p(*p_mid), buff=0, color=self.palette["primary"], stroke_width=3.2)
        seg1.set_opacity(0.75)
        seg2 = Arrow(plane.c2p(*p_mid), plane.c2p(*x_xy), buff=0, color=self.palette["accent"], stroke_width=3.2)
        seg2.set_opacity(0.85)
        arr_x = Arrow(plane.c2p(0, 0), plane.c2p(*x_xy), buff=0, color=self.palette["success"], stroke_width=5.2)
        dot_x = Dot(plane.c2p(*x_xy), radius=0.09, color=self.palette["success"])
        lbl_x = self.math_svg(r"x", color=self.palette["success"], height=0.36).next_to(dot_x, UP + RIGHT, buff=0.08)

        # Right card: coordinate comparison
        card = self.panel(5.3, 4.76, stroke=self.palette["border"]).move_to(RIGHT * 3.7 + DOWN * 0.25)
        hdr = self.vi_text("Cùng vectơ, hai tọa độ", size=19, weight="BOLD", color=self.palette["secondary"])
        hdr.next_to(card.get_top(), DOWN, buff=0.3).align_to(card.get_left(), LEFT).shift(RIGHT * 0.35)

        eq_basis = self.math_svg(
            rf"x = {int(c1)}b_1 + {int(c2)}b_2",
            color=self.palette["text"],
            height=0.45,
            max_width=4.6,
        )
        eq_std = self.math_svg(
            rf"[x]_{{\mathcal{{E}}}} = \begin{{bmatrix}} {int(x_xy[0])} \\ {int(x_xy[1])} \end{{bmatrix}}",
            color=self.palette["success"],
            height=0.88,
        )
        eq_b = self.math_svg(
            rf"[x]_{{\mathcal{{B}}}} = \begin{{bmatrix}} {int(c1)} \\ {int(c2)} \end{{bmatrix}}",
            color=self.palette["accent"],
            height=0.88,
        )
        eq_trans = self.math_svg(
            r"x = P_{\mathcal{B}}[x]_{\mathcal{B}}",
            color=self.palette["primary"],
            height=0.48,
            max_width=4.5,
        )

        # Clip plane visuals neatly inside frame by keeping skew lines subtle
        right_stack = VGroup(eq_basis, VGroup(eq_std, eq_b).arrange(RIGHT, buff=0.6), eq_trans)
        right_stack.arrange(DOWN, buff=0.42).move_to(card.get_center() + DOWN * 0.18)
        fit_box(right_stack, max_width=4.8, max_height=3.6)

        self.play(Create(plane), FadeIn(card), FadeIn(hdr), run_time=0.8)
        self.play(GrowArrow(arr_b1), GrowArrow(arr_b2), FadeIn(lbl_b1), FadeIn(lbl_b2), run_time=0.8)
        self.play(FadeIn(skew_lines), run_time=0.7)
        self.play(GrowArrow(seg1), run_time=0.75)
        self.play(GrowArrow(seg2), run_time=0.75)
        self.play(GrowArrow(arr_x), FadeIn(dot_x), FadeIn(lbl_x), FadeIn(eq_basis, shift=UP * 0.1), run_time=0.8)
        self.play(FadeIn(right_stack[1], shift=UP * 0.15), run_time=0.8)
        self.play(FadeIn(eq_trans, shift=UP * 0.15), run_time=0.7)

    # ================================================================
    # TEMPLATE 7: discrete_signal (Section 4.7: stem plots & M3 smoothing)
    # ================================================================
    def render_discrete_signal(self) -> None:
        p = self.beat.get("params", {})
        self.add(self.build_chrome())

        raw_vals: list[float] = p.get("signal", [0, 1, 3, 2, 4, 5, 8, 4, 2, 1, 0])
        n = len(raw_vals)
        smooth_vals = [
            round((raw_vals[i] + (raw_vals[i - 1] if i >= 1 else 0) + (raw_vals[i - 2] if i >= 2 else 0)) / 3.0, 2)
            for i in range(n)
        ]
        max_y = max(max(raw_vals), 1) + 1.0

        def make_stem_plot(vals: list[float], center_y: float, color: str, label_str: str) -> VGroup:
            axis_l = LEFT * 5.2 + UP * center_y
            axis_r = RIGHT * 2.1 + UP * center_y
            x_axis = Arrow(axis_l, axis_r, buff=0, color=self.palette["text_muted"], stroke_width=1.8)
            k_lbl = self.math_svg("k", color=self.palette["text_muted"], height=0.26).next_to(x_axis, RIGHT, buff=0.1)
            title = self.vi_text(label_str, size=16, weight="BOLD", color=color).next_to(
                axis_l, UP, buff=1.52, aligned_edge=LEFT
            )
            stems = VGroup()
            dots = VGroup()
            step_x = 6.3 / max(1, n - 1)
            for i, v in enumerate(vals):
                px = -4.85 + i * step_x
                py = center_y + (v / max_y) * 1.32
                stem = Line(
                    np.array([px, center_y, 0]),
                    np.array([px, py, 0]),
                    color=color,
                    stroke_width=3.2,
                )
                dot = Dot(np.array([px, py, 0]), radius=0.075, color=color)
                stems.add(stem)
                dots.add(dot)
            return VGroup(x_axis, k_lbl, title, stems, dots)

        plot_raw = make_stem_plot(raw_vals, 0.35, self.palette["primary"], "Tín hiệu gốc  xₖ")
        plot_m3 = make_stem_plot(smooth_vals, -2.05, self.palette["success"], "Trung bình trượt  M₃(x)")

        # Right side formula card
        card = self.panel(3.95, 4.75, stroke=self.palette["border"]).move_to(RIGHT * 4.55 + DOWN * 0.25)
        hdr = self.vi_text("Bộ lọc LTI", size=19, weight="BOLD", color=self.palette["accent"])
        hdr.next_to(card.get_top(), DOWN, buff=0.32)

        f1 = self.math_svg(r"(Sx)_k = x_{k-1}", color=self.palette["text"], height=0.40, max_width=3.3)
        f2 = self.math_svg(
            r"M_3 = \frac{1}{3}(I + S + S^2)",
            color=self.palette["success"],
            height=0.72,
            max_width=3.45,
        )
        note = self.vi_text(
            "Tổ hợp hữu hạn của\nphép dịch S nên vừa\ntuyến tính vừa bất biến\ntheo thời gian.",
            size=16,
            color=self.palette["text_muted"],
            max_width=3.4,
        )
        f_stack = VGroup(f1, f2, note).arrange(DOWN, buff=0.42).move_to(card.get_center() + DOWN * 0.2)

        self.play(FadeIn(card), FadeIn(hdr), FadeIn(plot_raw[:3]), FadeIn(plot_m3[:3]), run_time=0.7)
        self.play(Create(plot_raw[3]), FadeIn(plot_raw[4]), FadeIn(f1, shift=UP * 0.1), run_time=1.0)
        self.play(FadeIn(f2, shift=UP * 0.15), run_time=0.7)
        self.play(Create(plot_m3[3]), FadeIn(plot_m3[4]), FadeIn(note, shift=UP * 0.1), run_time=1.2)

    # ================================================================
    # TEMPLATE 8: summary_checklist
    # ================================================================
    def render_summary_checklist(self) -> None:
        p = self.beat.get("params", {})
        self.add(self.build_chrome())

        items: list[str] = p.get("items", [])
        n = max(1, len(items))
        cards = VGroup()
        for item in items:
            box = self.panel(12.2, min(0.84, 4.75 / n), fill=self.palette["surface"], stroke=self.palette["border"])
            check_bg = Circle(radius=0.2, fill_color=self.palette["success"], fill_opacity=1, stroke_width=0)
            check_txt = self.vi_text("✓", size=17, weight="BOLD", color=self.palette["background"])
            check = VGroup(check_bg, check_txt).move_to(box.get_left() + RIGHT * 0.48)
            txt = self.vi_text(item, size=19, color=self.palette["text"], max_width=10.8)
            txt.move_to(box.get_left() + RIGHT * (0.95 + txt.width / 2))
            cards.add(VGroup(box, check, txt))
        cards.arrange(DOWN, buff=0.18).move_to(DOWN * 0.18)
        fit_box(cards, max_height=5.0)

        per_item = min(0.95, max(0.45, (self.target_duration - 1.5) / n))
        for row in cards:
            self.play(FadeIn(row, shift=RIGHT * 0.18), run_time=min(0.6, per_item))
            if per_item > 0.65:
                self.wait(min(0.3, per_item - 0.6))
        if p.get("outro"):
            outro = self.vi_text(p["outro"], size=18, weight="BOLD", color=self.palette["accent"])
            outro.next_to(cards, DOWN, buff=0.32)
            self.play(FadeIn(outro, shift=UP * 0.1), run_time=0.6)
