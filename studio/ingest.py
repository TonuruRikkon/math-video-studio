"""PDF slide ingestion: extract structured slide JSON and optional PNG previews."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from pypdf import PdfReader

from .schema import LectureDeck, SlideEntry

FORMULA_CHARS = re.compile(r"[∈∉⊆≤≱=⇒⇐⇔∑∫∂∇λµαβγδπσ∞]")
SECTION_RE = re.compile(r"^(\d+\.\d+)\s*[·.\-–]\s*(.+)$")


def clean_text(raw: str) -> str:
    lines = [ln.strip() for ln in (raw or "").splitlines()]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)


def ingest_pdf(
    pdf_path: Path,
    project_dir: Path,
    render_images: bool = False,
    dpi: int = 120,
    max_image_pages: int | None = None,
) -> LectureDeck:
    pdf_path = pdf_path.expanduser().resolve()
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    source_dir = project_dir / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    slides_img_dir = source_dir / "slides_png"

    if render_images and shutil.which("pdftoppm"):
        slides_img_dir.mkdir(parents=True, exist_ok=True)
        cmd = ["pdftoppm", "-png", "-r", str(dpi)]
        if max_image_pages:
            cmd += ["-f", "1", "-l", str(max_image_pages)]
        cmd += [str(pdf_path), str(slides_img_dir / "page")]
        subprocess.run(cmd, check=True)

    reader = PdfReader(str(pdf_path))
    slides: list[SlideEntry] = []
    sections: list[str] = []
    current_section = ""

    total_pages = len(reader.pages)
    deck_title = pdf_path.stem

    for idx, page in enumerate(reader.pages, start=1):
        txt = clean_text(page.extract_text() or "")
        lines = txt.splitlines()
        title = lines[0] if lines else f"Slide {idx}"
        if idx == 1 and len(lines) >= 2:
            deck_title = lines[1]

        m = SECTION_RE.match(title)
        if m:
            current_section = f"{m.group(1)} · {m.group(2).strip()}"
            if current_section not in sections:
                sections.append(current_section)

        img_path: str | None = None
        if slides_img_dir.exists():
            # pdftoppm zero-pads page numbers based on total page count
            for candidate in (
                slides_img_dir / f"page-{idx:03d}.png",
                slides_img_dir / f"page-{idx:02d}.png",
                slides_img_dir / f"page-{idx}.png",
            ):
                if candidate.exists():
                    img_path = str(candidate.relative_to(project_dir))
                    break

        slides.append(
            SlideEntry(
                page=idx,
                section=current_section,
                title=title,
                raw_text=txt,
                has_formula_hint=bool(FORMULA_CHARS.search(txt)),
                image_path=img_path,
            )
        )

    deck = LectureDeck(
        source_pdf=str(pdf_path),
        title=deck_title,
        total_pages=total_pages,
        sections=sections,
        slides=slides,
    )
    out_json = source_dir / "slides.json"
    out_json.write_text(deck.model_dump_json(indent=2), encoding="utf-8")

    # Keep a convenient symlink to original PDF (without duplicating disk space)
    link_path = source_dir / "lecture.pdf"
    if link_path.is_symlink() or link_path.exists():
        link_path.unlink()
    link_path.symlink_to(pdf_path)

    return deck


def summarize_deck(deck_json_path: Path) -> str:
    data = json.loads(deck_json_path.read_text(encoding="utf-8"))
    return f"{data['title']} ({data['total_pages']} slides, {len(data['sections'])} sections)"
