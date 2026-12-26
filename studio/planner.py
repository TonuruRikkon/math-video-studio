"""Chunked AI script planner designed for large lecture decks (100–300+ slides).

Features:
- Section-aware chunking (never overwhelms LLM context or output tokens).
- Per-chunk disk checkpointing (resumes cleanly if interrupted or rate-limited).
- Supports ANY OpenAI-compatible endpoint (Gemini, OpenAI, OpenRouter, DeepSeek,
  Groq, or local Ollama) with zero extra dependencies (`requests`).
- Also supports API-key-free Prompt Pack export + JSON merge workflow.
- Sanitizes generated beats (enforces valid templates, pure-ASCII LaTeX, unique IDs).
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import requests

from .schema import Beat, LectureDeck, SlideEntry, VideoProject

VALID_TEMPLATES = {
    "title_card",
    "concept_card",
    "formula_derivation",
    "subspace_2d",
    "matrix_spaces_diagram",
    "basis_change_2d",
    "discrete_signal",
    "summary_checklist",
}

PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "Gemini API (OpenAI-compat)": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "model": "gemini-2.5-flash",
    },
    "OpenRouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "google/gemini-2.5-flash",
    },
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "DeepSeek": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "Ollama (Local RTX 4050)": {
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
    },
}

TEMPLATE_DOCS = """Các template hợp lệ và cấu trúc `params`:
1. `title_card`: mở đầu chương/mục.
   params: {"badge": "...", "hero_title": "...", "subtitle": "...", "institution": "..."}
2. `concept_card`: giải thích định nghĩa, tính chất, ví dụ (dùng tốt cho MỌI môn).
   params: {"left_title": "...", "right_title": "...", "bullets": ["ý 1", "ý 2", "ý 3"], "callout_title": "Lưu ý", "callout": "..."}
   display_latex: ["cong thuc 1", "cong thuc 2"] (tối đa 3 công thức ngắn)
3. `formula_derivation`: biến đổi/chứng minh/quy tắc từng bước.
   params: {"steps": [{"latex": "...", "note": "giải thích ngắn tiếng Việt", "height": 0.44}], "highlight_last": true} (tối đa 4 bước)
4. `subspace_2d`: minh họa hình học không gian con trong R^2 (chỉ dùng cho bài không gian con).
   params: {}
5. `matrix_spaces_diagram`: sơ đồ Nul(A), Row(A), Col(A) và rank + nullity = n.
   params: {}
6. `basis_change_2d`: minh họa đổi cơ sở x = c1*b1 + c2*b2 trong R^2.
   params: {"b1": [2, 1], "b2": [-1, 1], "c1": 3, "c2": 2}
7. `discrete_signal`: đồ thị tín hiệu rời rạc & trung bình trượt M_3.
   params: {"signal": [0, 1, 3, 2, 4, 5, 8, 4, 2, 1, 0]}
8. `summary_checklist`: tổng kết 3–5 ý cuối mục/chương.
   params: {"items": ["ý 1", "ý 2", "ý 3"], "outro": "..."}"""


@dataclass
class SlideChunk:
    index: int
    section_label: str
    slides: list[SlideEntry]

    @property
    def page_start(self) -> int:
        return self.slides[0].page

    @property
    def page_end(self) -> int:
        return self.slides[-1].page


def build_chunks(
    deck: LectureDeck,
    start_page: int = 1,
    end_page: int | None = None,
    max_slides_per_chunk: int = 12,
    respect_sections: bool = True,
) -> list[SlideChunk]:
    end_p = end_page if end_page and end_page > 0 else deck.total_pages
    selected = [s for s in deck.slides if start_page <= s.page <= end_p]
    if not selected:
        return []

    chunks: list[SlideChunk] = []
    cur: list[SlideEntry] = []
    cur_sec = selected[0].section or "Mở đầu"

    for sl in selected:
        sl_sec = sl.section or cur_sec
        section_changed = respect_sections and cur and (sl_sec != cur_sec)
        too_big = len(cur) >= max(2, max_slides_per_chunk)
        if section_changed or too_big:
            chunks.append(SlideChunk(index=len(chunks) + 1, section_label=cur_sec, slides=cur))
            cur = []
            cur_sec = sl_sec
        cur.append(sl)
    if cur:
        chunks.append(SlideChunk(index=len(chunks) + 1, section_label=cur_sec, slides=cur))

    # Avoid tiny 1–2 slide orphan chunks within the same section by merging into the previous chunk
    merged: list[SlideChunk] = []
    for ch in chunks:
        if merged and len(ch.slides) <= 2 and ch.section_label == merged[-1].section_label:
            merged[-1].slides.extend(ch.slides)
        else:
            merged.append(ch)
    for idx, ch in enumerate(merged, start=1):
        ch.index = idx
    return merged


def _is_non_ascii(s: str) -> bool:
    return any(ord(ch) > 127 for ch in s)


def _strip_vietnamese_from_latex(latex: str) -> str:
    """Guard against MathJax emitting <text> nodes for Vietnamese inside \\text{...}."""
    if not _is_non_ascii(latex):
        return latex.strip()
    # Replace \text{...non-ascii...} with plain Latinized label or remove gracefully
    def repl(match: re.Match[str]) -> str:
        inner = match.group(1)
        if not _is_non_ascii(inner):
            return match.group(0)
        ascii_inner = unicodedata.normalize("NFKD", inner).encode("ascii", "ignore").decode("ascii")
        ascii_inner = ascii_inner.strip() or "..."
        return f"\\text{{{ascii_inner}}}"

    cleaned = re.sub(r"\\text\{([^}]*)\}", repl, latex)
    if _is_non_ascii(cleaned):
        # Last-resort normalize to ASCII math symbols we commonly see
        swaps = {
            "≤": r"\le ",
            "≥": r"\ge ",
            "≠": r"\neq ",
            "∈": r"\in ",
            "∉": r"\notin ",
            "⊆": r"\subseteq ",
            "⊂": r"\subset ",
            "→": r"\to ",
            "⇒": r"\implies ",
            "⇔": r"\iff ",
            "·": r"\cdot ",
            "×": r"\times ",
            "−": "-",
            "λ": r"\lambda ",
            "α": r"\alpha ",
            "β": r"\beta ",
            "γ": r"\gamma ",
            "δ": r"\delta ",
            "π": r"\pi ",
            "σ": r"\sigma ",
            "ω": r"\omega ",
            "∞": r"\infty ",
            "ℝ": r"\mathbb{R}",
            "ℤ": r"\mathbb{Z}",
            "ℕ": r"\mathbb{N}",
            "∑": r"\sum ",
            "∫": r"\int ",
            "∂": r"\partial ",
            "∇": r"\nabla ",
        }
        for k, v in swaps.items():
            cleaned = cleaned.replace(k, v)
        cleaned = unicodedata.normalize("NFKD", cleaned).encode("ascii", "ignore").decode("ascii")
    return cleaned.strip()


def _extract_json_payload(raw_text: str) -> Any:
    text = raw_text.strip()
    # Strip markdown fences if present
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    # Try direct parse
    try:
        return json.loads(text)
    except Exception:
        pass
    # Find first JSON object or array
    for open_c, close_c in (("{", "}"), ("[", "]")):
        start = text.find(open_c)
        end = text.rfind(close_c)
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
    raise ValueError("LLM response did not contain valid JSON.")


def sanitize_beats(raw_beats: list[dict[str, Any]], start_idx: int, chunk: SlideChunk) -> list[Beat]:
    clean: list[Beat] = []
    for offset, item in enumerate(raw_beats):
        if not isinstance(item, dict):
            continue
        tpl = str(item.get("template", "concept_card")).strip()
        if tpl not in VALID_TEMPLATES:
            tpl = "concept_card"

        seq = start_idx + offset
        raw_slug = re.sub(r"[^a-z0-9_]+", "_", str(item.get("id", "beat")).lower()).strip("_")
        # Drop leading b01_ if LLM already added one
        raw_slug = re.sub(r"^b\d+_", "", raw_slug)[:24] or "beat"
        beat_id = f"b{seq:03d}_{raw_slug}"

        pages = item.get("source_pages") or [chunk.page_start]
        if isinstance(pages, list):
            pages = [int(p) for p in pages if str(p).isdigit()]
        else:
            pages = [chunk.page_start]
        if not pages:
            pages = [chunk.page_start]

        latex_raw = item.get("display_latex") or []
        if isinstance(latex_raw, str):
            latex_raw = [latex_raw]
        display_latex = [_strip_vietnamese_from_latex(str(x)) for x in latex_raw if str(x).strip()][:3]

        params = item.get("params") if isinstance(item.get("params"), dict) else {}
        if tpl == "formula_derivation" and isinstance(params.get("steps"), list):
            fixed_steps = []
            for st in params["steps"][:4]:
                if isinstance(st, dict) and st.get("latex"):
                    fixed_steps.append(
                        {
                            "latex": _strip_vietnamese_from_latex(str(st["latex"])),
                            "note": str(st.get("note", ""))[:130],
                            "height": float(st.get("height", 0.44)),
                        }
                    )
            params["steps"] = fixed_steps
        elif tpl == "concept_card":
            bullets = params.get("bullets") or []
            params["bullets"] = [str(b)[:190] for b in bullets][:4]
        elif tpl == "summary_checklist":
            items_l = params.get("items") or []
            params["items"] = [str(x)[:190] for x in items_l][:5]

        src_type = str(item.get("source_type", "from_slide"))
        if src_type not in ("from_slide", "ai_analogy", "mixed"):
            src_type = "from_slide"

        narration = str(item.get("narration", "")).strip()
        if not narration:
            continue

        clean.append(
            Beat(
                id=beat_id,
                section=str(item.get("section") or chunk.section_label)[:52],
                title=str(item.get("title") or f"Slide {chunk.page_start}–{chunk.page_end}")[:68],
                source_pages=pages,
                source_type=src_type,  # type: ignore[arg-type]
                template=tpl,  # type: ignore[arg-type]
                narration=narration,
                tts_text=str(item.get("tts_text", "")).strip(),
                display_latex=display_latex,
                params=params,
            )
        )
    return clean


def build_chunk_prompt(
    deck_title: str,
    chunk: SlideChunk,
    total_chunks: int,
    target_beats: int = 4,
    prev_summary: str = "",
) -> str:
    slide_blocks = []
    for sl in chunk.slides:
        body = sl.raw_text[:1400]
        slide_blocks.append(f"--- [Slide {sl.page}] {sl.title} ---\n{body}")
    slides_text = "\n\n".join(slide_blocks)

    prev_note = f"\nTóm tắt phần trước để giữ mạch liên kết: {prev_summary}\n" if prev_summary else ""
    first_note = (
        "Đây là phần ĐẦU TIÊN: nên có 1 cảnh `title_card` mở đầu."
        if chunk.index == 1
        else "KHÔNG tạo `title_card` lặp lại giữa chương."
    )
    last_note = (
        "Đây là phần CUỐI CÙNG: kết thúc bằng 1 cảnh `summary_checklist`."
        if chunk.index == total_chunks
        else ""
    )

    return f"""Bạn là giảng viên Toán/Kỹ thuật đại học và biên kịch video kiểu 3Blue1Brown.
Nhiệm vụ: chuyển đoạn slide {chunk.index}/{total_chunks} của bài giảng "{deck_title}" (Mục: {chunk.section_label}, trang {chunk.page_start}–{chunk.page_end}) thành khoảng {target_beats} cảnh (beat) JSON súc tích, dễ hiểu, chính xác toán học.
{prev_note}
{first_note} {last_note}

{TEMPLATE_DOCS}

QUY TẮC BẮT BUỘC:
1. Chỉ trả về JSON object hợp lệ dạng:
   {{"chunk_summary": "tóm tắt 1 câu", "beats": [ ... ]}}
2. Trường `display_latex` và `params.steps[].latex` CHỈ ĐƯỢC DÙNG LaTeX ASCII thuần (KHÔNG chèn chữ tiếng Việt có dấu vào \\text{{...}}). Đưa toàn bộ chữ tiếng Việt vào `title`, `bullets`, `note`, `callout`, `narration`.
3. `narration`: tiếng Việt tự nhiên, ~35–65 từ mỗi cảnh, giải thích trực giác chứ không đọc vẹt slide.
4. `tts_text`: chuyển ký hiệu khó đọc thành lời (vd: `R^n` -> "R mũ n", `A^T` -> "A chuyển vị"); giữ nguyên từ tiếng Anh chuyên ngành (`Span`, `gradient`, `eigenvector`).
5. `source_pages`: ghi đúng số trang slide làm căn cứ.

NỘI DUNG SLIDE GỐC:
{slides_text}
"""


def _call_openai_compat(
    prompt: str,
    base_url: str,
    api_key: str,
    model: str,
    temperature: float = 0.25,
    timeout: int = 120,
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You output strictly valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    if resp.status_code >= 400:
        raise RuntimeError(f"LLM API HTTP {resp.status_code}: {resp.text[:600]}")
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def export_prompt_pack(
    deck: LectureDeck,
    project_dir: Path,
    start_page: int = 1,
    end_page: int | None = None,
    max_slides_per_chunk: int = 12,
    target_beats_per_chunk: int = 4,
) -> list[Path]:
    """Create API-key-free Markdown prompt files for batch manual/web LLM planning."""
    chunks = build_chunks(deck, start_page, end_page, max_slides_per_chunk)
    out_dir = project_dir / "build" / "plan_prompts"
    out_dir.mkdir(parents=True, exist_ok=True)
    # Remove stale prompt files so ZIP only contains the latest range/chunking
    for old in out_dir.glob("*.md"):
        old.unlink()
    paths: list[Path] = []
    for ch in chunks:
        prompt = build_chunk_prompt(deck.title, ch, len(chunks), target_beats=target_beats_per_chunk)
        p = out_dir / f"chunk_{ch.index:02d}_p{ch.page_start}-{ch.page_end}.md"
        p.write_text(prompt, encoding="utf-8")
        paths.append(p)
    return paths


def zip_prompt_pack(project_dir: Path, prompt_paths: list[Path] | None = None) -> tuple[Path, int]:
    """Bundle all plan_prompts/*.md files into a single flat ZIP archive."""
    prompt_dir = project_dir / "build" / "plan_prompts"
    files = sorted(prompt_paths) if prompt_paths else sorted(prompt_dir.glob("*.md"))
    if not files:
        raise FileNotFoundError(f"No prompt .md files found in {prompt_dir}")
    zip_path = project_dir / "build" / f"{project_dir.name}_plan_prompts.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, arcname=p.name)
    return zip_path, len(files)


def import_chunks_zip(
    project_dir: Path,
    uploaded_path: Path,
    clear_existing: bool = True,
) -> tuple[list[Path], int, list[str]]:
    """Safely extract JSON chunk files from a ZIP (or single JSON) into build/plan_chunks/.

    Returns (saved_paths, total_raw_beats, warnings).
    """
    chunk_dir = project_dir / "build" / "plan_chunks"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    if clear_existing:
        for old in chunk_dir.glob("*.json"):
            old.unlink()

    saved: list[Path] = []
    total_beats = 0
    warnings: list[str] = []

    def _save_and_check(filename: str, raw_text: str) -> None:
        nonlocal total_beats
        stem = Path(filename).stem
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("_.") or f"chunk_{len(saved) + 1:02d}"
        dest = chunk_dir / f"{safe_stem}.json"
        try:
            parsed = _extract_json_payload(raw_text)
            raw_beats = parsed if isinstance(parsed, list) else parsed.get("beats", [])
            if not isinstance(raw_beats, list):
                warnings.append(f"{filename}: thiếu danh sách 'beats'")
                return
            dest.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
            saved.append(dest)
            total_beats += len(raw_beats)
        except Exception as exc:
            warnings.append(f"{filename}: JSON lỗi ({exc})")

    if uploaded_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(uploaded_path, "r") as zf:
            names = sorted(zf.namelist())
            for member in names:
                # Ignore folders, macOS metadata, and hidden files
                if member.endswith("/") or "__MACOSX" in member:
                    continue
                base = Path(member).name
                if not base or base.startswith("."):
                    continue
                ext = Path(base).suffix.lower()
                if ext not in (".json", ".txt", ".md"):
                    continue
                try:
                    raw_text = zf.read(member).decode("utf-8", errors="replace")
                except Exception as exc:
                    warnings.append(f"{base}: không đọc được ({exc})")
                    continue
                _save_and_check(base, raw_text)
    else:
        raw_text = uploaded_path.read_text(encoding="utf-8", errors="replace")
        _save_and_check(uploaded_path.name, raw_text)

    if not saved:
        detail = "; ".join(warnings[:5]) if warnings else "không tìm thấy file .json/.txt/.md hợp lệ"
        raise ValueError(f"Không nhập được chunk nào: {detail}")

    return saved, total_beats, warnings


def plan_deck_with_llm(
    project_dir: Path,
    base_url: str,
    api_key: str,
    model: str,
    start_page: int = 1,
    end_page: int | None = None,
    max_slides_per_chunk: int = 12,
    target_beats_per_chunk: int = 4,
    split_by_section: bool = False,
    resume: bool = True,
    voice: str = "Hải Đăng",
    progress_cb: Callable[[str], None] | None = None,
) -> list[Path]:
    """Plan 150+ slides chunk-by-chunk with disk checkpoints. Returns written project.json paths."""
    slides_file = project_dir / "source" / "slides.json"
    if not slides_file.exists():
        raise FileNotFoundError(f"Missing slides.json in {project_dir}. Run ingest first.")
    deck = LectureDeck.model_validate_json(slides_file.read_text(encoding="utf-8"))
    chunks = build_chunks(deck, start_page, end_page, max_slides_per_chunk)
    if not chunks:
        raise ValueError("No slides matched the selected page range.")

    chunk_cache_dir = project_dir / "build" / "plan_chunks"
    chunk_cache_dir.mkdir(parents=True, exist_ok=True)

    all_chunk_results: list[tuple[SlideChunk, list[dict[str, Any]]]] = []
    prev_summary = ""

    def log(msg: str) -> None:
        if progress_cb:
            progress_cb(msg)

    log(f"📚 Chia {len(deck.slides)} slide thành {len(chunks)} chunk (trang {chunks[0].page_start}–{chunks[-1].page_end}).")

    for ch in chunks:
        cfile = chunk_cache_dir / f"chunk_{ch.index:02d}_p{ch.page_start}-{ch.page_end}.json"
        if resume and cfile.exists():
            cached = json.loads(cfile.read_text(encoding="utf-8"))
            all_chunk_results.append((ch, cached.get("beats", [])))
            prev_summary = cached.get("chunk_summary", prev_summary)
            log(f"  ↪ Chunk {ch.index}/{len(chunks)} (tr. {ch.page_start}–{ch.page_end}): dùng cache ({len(cached.get('beats', []))} cảnh)")
            continue

        log(f"  🤖 Đang sinh chunk {ch.index}/{len(chunks)} (tr. {ch.page_start}–{ch.page_end}: {ch.section_label})...")
        prompt = build_chunk_prompt(deck.title, ch, len(chunks), target_beats_per_chunk, prev_summary)

        last_err: Exception | None = None
        parsed: dict[str, Any] | None = None
        for attempt in range(1, 4):
            try:
                raw = _call_openai_compat(prompt, base_url, api_key, model)
                obj = _extract_json_payload(raw)
                if isinstance(obj, list):
                    parsed = {"chunk_summary": "", "beats": obj}
                elif isinstance(obj, dict) and isinstance(obj.get("beats"), list):
                    parsed = obj
                else:
                    raise ValueError("JSON missing 'beats' list.")
                break
            except Exception as exc:
                last_err = exc
                log(f"     ⚠️ Thử lại lần {attempt}/3 do lỗi: {exc}")
                time.sleep(2 * attempt)

        if parsed is None:
            raise RuntimeError(f"Chunk {ch.index} failed after 3 attempts: {last_err}")

        cfile.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
        all_chunk_results.append((ch, parsed["beats"]))
        prev_summary = str(parsed.get("chunk_summary", ""))
        log(f"     ✅ Xong chunk {ch.index}/{len(chunks)}: {len(parsed['beats'])} cảnh (đã lưu checkpoint)")

    written: list[Path] = []
    if split_by_section:
        grouped: dict[str, list[tuple[SlideChunk, list[dict[str, Any]]]]] = {}
        for ch, beats in all_chunk_results:
            grouped.setdefault(ch.section_label, []).append((ch, beats))
        ep_num = 1
        base_id = project_dir.name
        for sec_label, items in grouped.items():
            beats_final: list[Beat] = []
            for ch, raw_b in items:
                beats_final.extend(sanitize_beats(raw_b, len(beats_final) + 1, ch))
            if not beats_final:
                continue
            ep_dir = project_dir.parent / f"{base_id}_ep{ep_num:02d}"
            ep_dir.mkdir(parents=True, exist_ok=True)
            ep_proj = VideoProject(
                project_id=f"{base_id}_ep{ep_num:02d}",
                title=f"{deck.title} — Tập {ep_num}: {sec_label}",
                course=deck.title,
                institution="UET — ĐHQGHN",
                source_pdf=deck.source_pdf,
                voice=voice,
                beats=beats_final,
            )
            out_p = ep_dir / "project.json"
            out_p.write_text(ep_proj.model_dump_json(indent=2), encoding="utf-8")
            written.append(out_p)
            log(f"📦 Đã tạo tập {ep_num}: {ep_dir.name} ({len(beats_final)} cảnh)")
            ep_num += 1
    else:
        beats_final = []
        for ch, raw_b in all_chunk_results:
            beats_final.extend(sanitize_beats(raw_b, len(beats_final) + 1, ch))
        proj = VideoProject(
            project_id=project_dir.name,
            title=deck.title,
            course=deck.title,
            institution="UET — ĐHQGHN",
            source_pdf=deck.source_pdf,
            voice=voice,
            beats=beats_final,
        )
        out_p = project_dir / "project.json"
        out_p.write_text(proj.model_dump_json(indent=2), encoding="utf-8")
        written.append(out_p)
        log(f"🎉 Đã ghép hoàn tất `{out_p.name}` với **{len(beats_final)} cảnh**!")

    return written


def merge_chunk_jsons(
    project_dir: Path,
    split_by_section: bool = False,
    voice: str = "Hải Đăng",
) -> list[Path]:
    """Merge manually saved chunk JSON files in build/plan_chunks/ into project.json(s)."""
    slides_file = project_dir / "source" / "slides.json"
    if not slides_file.exists():
        raise FileNotFoundError(f"Missing slides.json in {project_dir}.")
    deck = LectureDeck.model_validate_json(slides_file.read_text(encoding="utf-8"))
    chunk_dir = project_dir / "build" / "plan_chunks"
    if not chunk_dir.exists():
        raise FileNotFoundError(f"No chunk directory found: {chunk_dir}")

    files = sorted(chunk_dir.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"No .json files found in {chunk_dir}")

    all_items: list[tuple[SlideChunk, list[dict[str, Any]]]] = []
    for idx, f in enumerate(files, start=1):
        raw_obj = _extract_json_payload(f.read_text(encoding="utf-8"))
        raw_beats = raw_obj if isinstance(raw_obj, list) else raw_obj.get("beats", [])
        if not isinstance(raw_beats, list) or not raw_beats:
            continue
        # Infer page range from filename like chunk_02_p5-17.json if present
        m = re.search(r"p(\d+)-(\d+)", f.stem)
        p_start, p_end = (int(m.group(1)), int(m.group(2))) if m else (1, deck.total_pages)
        sl_slice = [s for s in deck.slides if p_start <= s.page <= p_end] or deck.slides[:1]
        sec_label = sl_slice[0].section or f"Phần {idx}"
        all_items.append((SlideChunk(index=idx, section_label=sec_label, slides=sl_slice), raw_beats))

    if not all_items:
        raise ValueError("No valid beats found in any chunk JSON file.")

    written: list[Path] = []
    if split_by_section:
        grouped: dict[str, list[tuple[SlideChunk, list[dict[str, Any]]]]] = {}
        for ch, beats in all_items:
            grouped.setdefault(ch.section_label, []).append((ch, beats))
        ep_num = 1
        base_id = project_dir.name
        for sec_label, items in grouped.items():
            beats_final: list[Beat] = []
            for ch, raw_b in items:
                beats_final.extend(sanitize_beats(raw_b, len(beats_final) + 1, ch))
            if not beats_final:
                continue
            ep_dir = project_dir.parent / f"{base_id}_ep{ep_num:02d}"
            ep_dir.mkdir(parents=True, exist_ok=True)
            ep_proj = VideoProject(
                project_id=f"{base_id}_ep{ep_num:02d}",
                title=f"{deck.title} — Tập {ep_num}: {sec_label}",
                course=deck.title,
                institution="UET — ĐHQGHN",
                source_pdf=deck.source_pdf,
                voice=voice,
                beats=beats_final,
            )
            out_p = ep_dir / "project.json"
            out_p.write_text(ep_proj.model_dump_json(indent=2), encoding="utf-8")
            written.append(out_p)
            ep_num += 1
    else:
        beats_final = []
        for ch, raw_b in all_items:
            beats_final.extend(sanitize_beats(raw_b, len(beats_final) + 1, ch))
        proj = VideoProject(
            project_id=project_dir.name,
            title=deck.title,
            course=deck.title,
            institution="UET — ĐHQGHN",
            source_pdf=deck.source_pdf,
            voice=voice,
            beats=beats_final,
        )
        out_p = project_dir / "project.json"
        out_p.write_text(proj.model_dump_json(indent=2), encoding="utf-8")
        written.append(out_p)
    return written
