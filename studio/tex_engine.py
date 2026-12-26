"""Pluggable LaTeX -> SVG rendering engine with SHA-256 disk caching.

Default zero-sudo backend uses local MathJax (mathjax-full via Node.js), which
supports matrices (bmatrix/pmatrix), cases, mathcal, mathbb, arrows, etc.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

from .config import STUDIO_ROOT


class TexRenderError(RuntimeError):
    pass


def render_latex_to_svg(
    latex: str,
    cache_dir: Path,
    color: str = "#F1F5F9",
    display: bool = True,
    backend: str = "mathjax",
) -> Path:
    """Render a LaTeX expression to a cached SVG path."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{backend}|{int(display)}|{color}|{latex.strip()}".encode("utf-8")).hexdigest()[:16]
    svg_path = cache_dir / f"tex_{key}.svg"
    if svg_path.exists() and svg_path.stat().st_size > 0:
        return svg_path

    if backend == "mathjax":
        node_bin = shutil.which("node")
        if not node_bin:
            raise TexRenderError("Node.js not found in PATH; required for mathjax backend.")
        script = STUDIO_ROOT / "scripts" / "tex2svg.mjs"
        res = subprocess.run(
            [node_bin, str(script), str(svg_path), color, "1" if display else "0"],
            input=latex,
            text=True,
            capture_output=True,
            cwd=str(STUDIO_ROOT),
            timeout=30,
        )
        if res.returncode != 0 or not svg_path.exists():
            raise TexRenderError(
                f"MathJax failed for LaTeX: {latex!r}\nstderr: {res.stderr.strip()}"
            )
        return svg_path

    raise TexRenderError(f"Unsupported SVG tex backend: {backend}")
