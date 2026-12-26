"""Simple, modern Gradio web app for Math Video Studio (local, zero cloud needed)."""

from __future__ import annotations

import json
import os
import shutil
import time
import traceback
from pathlib import Path
from typing import Any

import gradio as gr
import yaml

from .compose import compose_final_video
from .config import (
    STUDIO_ROOT,
    load_glossary,
    load_studio_config,
    load_theme,
    resolve_latex_backend,
    resolve_video_encoder,
)
from .ingest import ingest_pdf
from .planner import (
    PROVIDER_PRESETS,
    export_prompt_pack,
    import_chunks_zip,
    merge_chunk_jsons,
    plan_deck_with_llm,
    zip_prompt_pack,
)
from .qa import run_qa_checks
from .render import render_project_beats
from .schema import Beat, LectureDeck, VideoProject
from .tts import normalize_for_tts, probe_duration_sec, synthesize_beats_audio

PROJECTS_DIR = STUDIO_ROOT / "projects"
CONFIG_PATH = STUDIO_ROOT / "studio.yaml"

TEMPLATES = [
    "title_card",
    "concept_card",
    "formula_derivation",
    "subspace_2d",
    "matrix_spaces_diagram",
    "basis_change_2d",
    "discrete_signal",
    "summary_checklist",
]

VIENEU_VOICES = [
    ("⭐ Hải Đăng — Nam · Bắc · Tự nhiên", "Hải Đăng"),
    ("⭐ Thiện Minh — Nam · Bắc · Kể chuyện", "Thiện Minh"),
    ("⭐ Ngọc Huyền — Nữ · Bắc · Tự nhiên", "Ngọc Huyền"),
    ("⭐ Mai Anh — Nữ · Bắc · Tin tức", "Mai Anh"),
    ("⭐ Trúc Ly — Nữ · Bắc · Tự nhiên", "Trúc Ly"),
    ("⭐ Thùy Dung — Nữ · Nam · Tin tức", "Thùy Dung"),
    ("⭐ Quang Sơn — Nam · Trung · Tự nhiên", "Quang Sơn"),
    ("⭐ Ngọc Trân — Nữ · Trung · Tự nhiên", "Ngọc Trân"),
    ("⭐ Adam bựa — Nam · Bắc · Tự nhiên", "Adam bựa"),
    ("⭐ Thiền Tâm Đức — Nam · Bắc · Kể chuyện", "Thiền Tâm Đức"),
    ("Minh Đức — Nam · Bắc · Tin tức", "Minh Đức"),
    ("Phạm Tuyên — Nam · Bắc · Tự nhiên", "Phạm Tuyên"),
    ("Xuân Vĩnh — Nam · Bắc · Tự nhiên", "Xuân Vĩnh"),
    ("Thanh Bình — Nam · Bắc · Kể chuyện", "Thanh Bình"),
    ("Quốc Tuấn — Nam · Bắc · Tự nhiên", "Quốc Tuấn"),
    ("Ngọc Linh — Nữ · Bắc · Kể chuyện", "Ngọc Linh"),
    ("Đoan Trang — Nữ · Bắc · Tự nhiên", "Đoan Trang"),
    ("Quỳnh Anh — Nữ · Bắc · Đọc truyện", "Quỳnh Anh"),
    ("Minh Triết — Nam · Nam · Tin tức", "Minh Triết"),
    ("Thái Sơn — Nam · Nam · Kể chuyện", "Thái Sơn"),
    ("Đức Trí — Nam · Nam · Đọc truyện", "Đức Trí"),
    ("Adam — Nam · Nam · Tự nhiên", "Adam"),
    ("Thục Đoan — Nữ · Nam · Kể chuyện", "Thục Đoan"),
    ("Mỹ Duyên — Nữ · Nam · Đọc truyện", "Mỹ Duyên"),
    ("Kim Thanh — Nữ · Nam · Đọc truyện", "Kim Thanh"),
]

CUSTOM_CSS = """
.gradio-container {
    max-width: 1280px !important;
    margin: 0 auto !important;
    font-family: "Noto Sans", system-ui, sans-serif !important;
}
#studio-header {
    background: linear-gradient(135deg, #0B1626 0%, #004B87 100%);
    border: 1px solid #2A4B75;
    border-radius: 14px;
    padding: 18px 24px;
    margin-bottom: 14px;
    color: #F1F5F9;
}
#studio-header h1 {
    margin: 0 0 4px 0;
    font-size: 1.55rem;
    font-weight: 700;
    color: #F8FAFC;
}
#studio-header p {
    margin: 0;
    font-size: 0.92rem;
    color: #CBD5E1;
}
#studio-header .badge {
    display: inline-block;
    background: rgba(245, 184, 65, 0.16);
    color: #F5B841;
    border: 1px solid rgba(245, 184, 65, 0.45);
    border-radius: 999px;
    padding: 2px 10px;
    font-size: 0.76rem;
    font-weight: 600;
    margin-right: 8px;
}
"""


# -------------------- Helpers --------------------
def list_projects() -> list[str]:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted([p.name for p in PROJECTS_DIR.iterdir() if p.is_dir() and not p.name.startswith(".")])


def project_path(name: str) -> Path:
    return PROJECTS_DIR / (name or "").strip()


def load_project_safe(name: str) -> VideoProject | None:
    p = project_path(name) / "project.json"
    if not p.exists():
        return None
    return VideoProject.model_validate_json(p.read_text(encoding="utf-8"))


def save_project(name: str, proj: VideoProject) -> Path:
    pdir = project_path(name)
    pdir.mkdir(parents=True, exist_ok=True)
    pfile = pdir / "project.json"
    pfile.write_text(proj.model_dump_json(indent=2), encoding="utf-8")
    return pfile


def load_slides_summary(name: str) -> tuple[str, list[tuple[str, str]]]:
    pdir = project_path(name)
    sfile = pdir / "source" / "slides.json"
    if not sfile.exists():
        return "_Dự án này chưa có `source/slides.json`. Hãy nhập PDF ở bên trên._", []
    deck = LectureDeck.model_validate_json(sfile.read_text(encoding="utf-8"))
    lines = [
        f"### {deck.title}",
        f"- **Tổng số slide:** `{deck.total_pages}` trang",
        f"- **Nguồn:** `{deck.source_pdf}`",
        f"- **Các mục phát hiện ({len(deck.sections)}):**",
    ]
    for sec in deck.sections:
        lines.append(f"  - {sec}")
    imgs: list[tuple[str, str]] = []
    for sl in deck.slides:
        if sl.image_path:
            full = pdir / sl.image_path
            if full.exists():
                imgs.append((str(full), f"Slide {sl.page}"))
    return "\n".join(lines), imgs


def load_latest_outputs(name: str, quality: str = "final") -> tuple[str | None, str | None, str, list[str]]:
    pdir = project_path(name)
    proj = load_project_safe(name)
    out_dir = pdir / "output"
    build_dir = pdir / "build"
    if not proj:
        return None, None, "Chưa có `project.json`.", []

    vid = out_dir / f"{proj.project_id}_{quality}.mp4"
    if not vid.exists():
        alt_q = "draft" if quality == "final" else "final"
        alt_vid = out_dir / f"{proj.project_id}_{alt_q}.mp4"
        if alt_vid.exists():
            vid = alt_vid
            quality = alt_q
    grid = build_dir / f"qa_sheet_{quality}.png"
    rep = out_dir / f"qa_report_{quality}.json"
    srt = out_dir / "subtitles.srt"
    chap = out_dir / "chapters.txt"

    files = [str(f) for f in (vid, srt, chap, rep) if f.exists()]
    rep_md = "Chưa có video nào được render cho dự án này."
    if rep.exists():
        data = json.loads(rep.read_text(encoding="utf-8"))
        badge = "✅ PASS" if data.get("passed") else "❌ FAIL"
        rep_md = (
            f"**Trạng thái QA:** {badge} &nbsp;|&nbsp; "
            f"**Độ phân giải:** `{data.get('resolution')}` @ `{data.get('fps')}` fps &nbsp;|&nbsp; "
            f"**Thời lượng:** `{data.get('duration_sec')}s` &nbsp;|&nbsp; "
            f"**Dung lượng:** `{data.get('size_mb')} MB`"
        )
    return (str(vid) if vid.exists() else None), (str(grid) if grid.exists() else None), rep_md, files


def beat_choices(proj: VideoProject | None) -> list[tuple[str, str]]:
    if not proj:
        return []
    return [(f"{i}. {b.id} — {b.title} ({b.template})", b.id) for i, b in enumerate(proj.beats, start=1)]


def validate_table_rows(proj: VideoProject | None) -> list[list[Any]]:
    if not proj:
        return []
    rows = []
    for i, b in enumerate(proj.beats, start=1):
        rows.append(
            [
                i,
                b.id,
                b.template,
                ",".join(str(p) for p in b.source_pages) or "-",
                b.source_type,
                len((b.tts_text or b.narration).split()),
                b.title,
            ]
        )
    return rows


def get_system_status_md() -> str:
    cfg = load_studio_config(CONFIG_PATH)
    cuda_info = "Không khả dụng"
    try:
        import torch

        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            cuda_info = f"✅ {props.name} ({round(props.total_memory / 1024**3, 1)} GB VRAM)"
    except Exception:
        pass
    return (
        f"- **GPU / CUDA:** {cuda_info}\n"
        f"- **LaTeX Engine:** `{resolve_latex_backend(cfg)}` (offline SVG, không cần TeX Live)\n"
        f"- **Video Encoder:** `{resolve_video_encoder(cfg)}`\n"
        f"- **TTS mặc định:** `{cfg['tts']['provider']}` (`{cfg['tts'].get('vieneu_voice', cfg['tts'].get('voice'))}`)\n"
        f"- **Độ phân giải Draft / Final:** `{cfg['studio']['resolution_draft']}@{cfg['studio']['fps_draft']}fps` / "
        f"`{cfg['studio']['resolution_final']}@{cfg['studio']['fps_final']}fps`"
    )


# -------------------- Callbacks --------------------
def on_refresh_projects(current: str | None):
    projs = list_projects()
    sel = current if current in projs else (projs[0] if projs else None)
    return gr.Dropdown(choices=projs, value=sel)


def on_select_project(name: str):
    if not name:
        return (
            "Chưa chọn dự án.",
            [],
            gr.Dropdown(choices=[], value=None),
            [],
            "",
            None,
            None,
            "Chưa có video.",
            [],
            "",
            "",
            "",
            "title_card",
            "from_slide",
            "",
            "",
            "",
            "",
            "{}",
        )
    slides_md, gallery = load_slides_summary(name)
    proj = load_project_safe(name)
    b_choices = beat_choices(proj)
    first_bid = b_choices[0][1] if b_choices else None
    rows = validate_table_rows(proj)
    raw_json = proj.model_dump_json(indent=2) if proj else ""
    vid, grid, qa_md, files = load_latest_outputs(name, "final")
    beat_fields = _beat_to_fields(proj, first_bid)
    return (
        slides_md,
        gallery,
        gr.Dropdown(choices=b_choices, value=first_bid),
        rows,
        raw_json,
        vid,
        grid,
        qa_md,
        files,
        *beat_fields,
    )


def _beat_to_fields(proj: VideoProject | None, beat_id: str | None):
    if not proj or not beat_id:
        return "", "", "", "title_card", "from_slide", "", "", "", "", "{}"
    b = next((x for x in proj.beats if x.id == beat_id), None)
    if not b:
        return "", "", "", "title_card", "from_slide", "", "", "", "", "{}"
    return (
        b.id,
        b.section,
        b.title,
        b.template,
        b.source_type,
        ",".join(str(p) for p in b.source_pages),
        b.narration,
        b.tts_text,
        "\n".join(b.display_latex),
        json.dumps(b.params, indent=2, ensure_ascii=False),
    )


def on_select_beat(name: str, beat_id: str):
    proj = load_project_safe(name)
    return _beat_to_fields(proj, beat_id)


def on_ingest_pdf(pdf_file: str | None, pdf_path_text: str, new_proj_name: str, render_imgs: bool, max_pages: int):
    slug = (new_proj_name or "").strip().replace(" ", "_")
    if not slug:
        return "❌ Hãy nhập tên thư mục dự án (ví dụ: `gt1_chuong2`).", gr.update(), "Chưa có dữ liệu.", []
    src_str = (pdf_file or "").strip() or (pdf_path_text or "").strip()
    if not src_str:
        return "❌ Hãy tải file PDF lên hoặc nhập đường dẫn file PDF trên máy.", gr.update(), "Chưa có dữ liệu.", []
    pdf_p = Path(src_str).expanduser().resolve()
    if not pdf_p.exists():
        return f"❌ Không tìm thấy file: `{pdf_p}`", gr.update(), "Chưa có dữ liệu.", []

    try:
        pdir = project_path(slug)
        deck = ingest_pdf(
            pdf_path=pdf_p,
            project_dir=pdir,
            render_images=bool(render_imgs),
            dpi=110,
            max_image_pages=int(max_pages) if max_pages and int(max_pages) > 0 else None,
        )
        # Create a clean starter project.json if missing
        if not (pdir / "project.json").exists():
            starter = VideoProject(
                project_id=slug,
                title=deck.title,
                course="Bài giảng đại học",
                institution="UET — ĐHQGHN",
                source_pdf=str(pdf_p),
                voice="Hải Đăng",
                beats=[
                    Beat(
                        id="b01_intro",
                        section="Tổng quan",
                        title=deck.title[:60],
                        source_pages=[1],
                        source_type="from_slide",
                        template="title_card",
                        narration=f"Chào các bạn! Hôm nay chúng ta cùng tổng hợp nội dung bài giảng {deck.title}.",
                        params={"hero_title": deck.title[:48], "subtitle": f"Tổng hợp từ {deck.total_pages} slide"},
                    )
                ],
            )
            save_project(slug, starter)

        projs = list_projects()
        slides_md, gallery = load_slides_summary(slug)
        msg = f"✅ Đã bóc tách **{deck.total_pages} slide** ({len(deck.sections)} mục) vào `projects/{slug}`!"
        return msg, gr.Dropdown(choices=projs, value=slug), slides_md, gallery
    except Exception as exc:
        return f"❌ Lỗi ingest: `{exc}`", gr.update(), "", []


def on_preset_change(preset_name: str):
    p = PROVIDER_PRESETS.get(preset_name, {})
    return p.get("base_url", ""), p.get("model", "")


def on_export_prompt_pack(proj_name: str, start_p: int, end_p: int, chunk_sz: int, beats_per_ch: int):
    pdir = project_path(proj_name)
    sfile = pdir / "source" / "slides.json"
    if not sfile.exists():
        return "❌ Dự án chưa có `source/slides.json`. Hãy bóc tách PDF ở Tab 1 trước.", [], None
    try:
        deck = LectureDeck.model_validate_json(sfile.read_text(encoding="utf-8"))
        paths = export_prompt_pack(
            deck=deck,
            project_dir=pdir,
            start_page=max(1, int(start_p or 1)),
            end_page=int(end_p) if end_p and int(end_p) > 0 else None,
            max_slides_per_chunk=max(2, int(chunk_sz or 12)),
            target_beats_per_chunk=max(1, int(beats_per_ch or 4)),
        )
        zip_path, count = zip_prompt_pack(pdir, paths)
        msg = (
            f"✅ Đã xuất **{count} file Prompt** và nén sẵn vào `{zip_path.name}`!\n"
            "Bấm tải file ZIP ở khung bên dưới để đưa vào hệ thống tự tạo prompt của bạn."
        )
        return msg, [str(zip_path)], str(zip_path)
    except Exception as exc:
        return f"❌ Lỗi xuất Prompt Pack: `{exc}`", [], None


def on_download_prompts_zip(proj_name: str, start_p: int, end_p: int, chunk_sz: int, beats_per_ch: int):
    pdir = project_path(proj_name)
    prompt_dir = pdir / "build" / "plan_prompts"
    existing = sorted(prompt_dir.glob("*.md")) if prompt_dir.exists() else []
    if not existing:
        # Automatically export fresh prompts if folder is empty
        return on_export_prompt_pack(proj_name, start_p, end_p, chunk_sz, beats_per_ch)
    try:
        zip_path, count = zip_prompt_pack(pdir, existing)
        msg = f"📦 Đã nén **{count} file prompt** thành `{zip_path.name}` — bấm vào file bên dưới để tải!"
        return msg, [str(zip_path)], str(zip_path)
    except Exception as exc:
        return f"❌ Lỗi nén ZIP: `{exc}`", [], None


def on_upload_chunks_zip(
    proj_name: str,
    zip_file: str | None,
    clear_existing: bool,
    auto_merge: bool,
    split_by_sec: bool,
    voice_name: str,
):
    if not zip_file:
        return "❌ Hãy chọn file `.zip` chứa các JSON chunk trước.", gr.update(), gr.update(), gr.update(), gr.update()
    pdir = project_path(proj_name)
    if not (pdir / "source" / "slides.json").exists():
        return "❌ Dự án chưa có `source/slides.json`. Hãy bóc tách PDF ở Tab 1 trước.", gr.update(), gr.update(), gr.update(), gr.update()

    try:
        saved, raw_beats, warnings = import_chunks_zip(
            project_dir=pdir,
            uploaded_path=Path(zip_file),
            clear_existing=bool(clear_existing),
        )
        lines = [f"✅ Đã nhập **{len(saved)} file JSON** (**{raw_beats} cảnh**) vào `projects/{proj_name}/build/plan_chunks/`."]
        if warnings:
            lines.append("⚠️ Bỏ qua một số file lỗi:\n" + "\n".join(f"  - {w}" for w in warnings[:8]))

        if auto_merge:
            written = merge_chunk_jsons(pdir, split_by_section=bool(split_by_sec), voice=voice_name or "Hải Đăng")
            projs = list_projects()
            target_name = written[0].parent.name
            proj = load_project_safe(target_name)
            choices = beat_choices(proj)
            first = choices[0][1] if choices else None
            lines.append("🔗 Đã tự động ghép thành:\n" + "\n".join(f"  - `{p.relative_to(STUDIO_ROOT)}`" for p in written))
            return (
                "\n".join(lines),
                gr.Dropdown(choices=choices, value=first),
                validate_table_rows(proj),
                proj.model_dump_json(indent=2) if proj else "",
                gr.Dropdown(choices=projs, value=target_name),
            )
        lines.append("👉 Bước tiếp theo: bấm **`🔗 Ghép JSON chunks`** để tạo `project.json`.")
        return "\n".join(lines), gr.update(), gr.update(), gr.update(), gr.update()
    except Exception as exc:
        return f"❌ Lỗi nhập ZIP: `{exc}`", gr.update(), gr.update(), gr.update(), gr.update()


def on_merge_chunks(proj_name: str, split_by_sec: bool, voice_name: str):
    pdir = project_path(proj_name)
    try:
        written = merge_chunk_jsons(pdir, split_by_section=bool(split_by_sec), voice=voice_name or "Hải Đăng")
        projs = list_projects()
        target_name = written[0].parent.name
        proj = load_project_safe(target_name)
        choices = beat_choices(proj)
        first = choices[0][1] if choices else None
        msg = "✅ Đã ghép các chunk JSON thành:\n" + "\n".join(f"- `{p.relative_to(STUDIO_ROOT)}`" for p in written)
        return (
            msg,
            gr.Dropdown(choices=choices, value=first),
            validate_table_rows(proj),
            proj.model_dump_json(indent=2) if proj else "",
            gr.Dropdown(choices=projs, value=target_name),
        )
    except Exception as exc:
        return f"❌ Lỗi ghép chunk: `{exc}`", gr.update(), gr.update(), gr.update(), gr.update()


def on_auto_plan(
    proj_name: str,
    base_url: str,
    api_key: str,
    model: str,
    start_p: int,
    end_p: int,
    chunk_sz: int,
    beats_per_ch: int,
    split_by_sec: bool,
    resume_chk: bool,
    voice_name: str,
):
    logs: list[str] = []

    def emit(b_upd=None, rows=None, raw_j="", proj_upd=None):
        return (
            "\n".join(logs),
            b_upd if b_upd is not None else gr.update(),
            rows if rows is not None else gr.update(),
            raw_j if raw_j != "" else gr.update(),
            proj_upd if proj_upd is not None else gr.update(),
        )

    pdir = project_path(proj_name)
    if not (pdir / "source" / "slides.json").exists():
        logs.append("❌ Dự án chưa có `source/slides.json`. Hãy bóc tách PDF ở Tab 1 trước.")
        yield emit()
        return

    try:
        key_val = (api_key or "").strip() or os.environ.get("MVS_LLM_API_KEY", "") or os.environ.get("GEMINI_API_KEY", "")
        is_local = "127.0.0.1" in base_url or "localhost" in base_url
        if not key_val and not is_local:
            logs.append("❌ Hãy nhập API Key (hoặc chọn preset Ollama local / bấm Xuất Prompt Pack miễn phí).")
            yield emit()
            return

        def cb(msg: str):
            logs.append(msg)

        logs.append(f"🤖 Bắt đầu lập kịch bản cho `{proj_name}` (model={model}, chunk={int(chunk_sz)} slide)...")
        yield emit()

        written = plan_deck_with_llm(
            project_dir=pdir,
            base_url=base_url.strip(),
            api_key=key_val,
            model=model.strip(),
            start_page=max(1, int(start_p or 1)),
            end_page=int(end_p) if end_p and int(end_p) > 0 else None,
            max_slides_per_chunk=max(2, int(chunk_sz or 12)),
            target_beats_per_chunk=max(1, int(beats_per_ch or 4)),
            split_by_section=bool(split_by_sec),
            resume=bool(resume_chk),
            voice=voice_name or "Hải Đăng",
            progress_cb=cb,
        )
        projs = list_projects()
        target_name = written[0].parent.name if written else proj_name
        proj = load_project_safe(target_name)
        choices = beat_choices(proj)
        first = choices[0][1] if choices else None
        rows = validate_table_rows(proj)
        raw_j = proj.model_dump_json(indent=2) if proj else ""
        yield emit(
            gr.Dropdown(choices=choices, value=first),
            rows,
            raw_j,
            gr.Dropdown(choices=projs, value=target_name),
        )
    except Exception as exc:
        logs.append(f"❌ Lỗi tạo kịch bản: {exc}")
        yield emit()


def on_save_beat(
    proj_name: str,
    selected_bid: str,
    bid: str,
    section: str,
    title: str,
    template: str,
    source_type: str,
    pages_str: str,
    narration: str,
    tts_text: str,
    latex_lines: str,
    params_json: str,
):
    proj = load_project_safe(proj_name)
    if not proj:
        return "❌ Chưa có `project.json`.", gr.update(), [], ""
    try:
        pages = [int(x.strip()) for x in (pages_str or "").split(",") if x.strip().isdigit()]
        params = json.loads(params_json.strip() or "{}")
        latex_list = [ln.strip() for ln in (latex_lines or "").splitlines() if ln.strip()]
        updated = Beat(
            id=bid.strip(),
            section=section.strip(),
            title=title.strip(),
            template=template,
            source_type=source_type,
            source_pages=pages,
            narration=narration.strip(),
            tts_text=tts_text.strip(),
            display_latex=latex_list,
            params=params,
        )
        replaced = False
        for idx, b in enumerate(proj.beats):
            if b.id == selected_bid:
                proj.beats[idx] = updated
                replaced = True
                break
        if not replaced:
            proj.beats.append(updated)
        save_project(proj_name, proj)
        return (
            f"✅ Đã lưu cảnh `{updated.id}` và kiểm tra schema hợp lệ!",
            gr.Dropdown(choices=beat_choices(proj), value=updated.id),
            validate_table_rows(proj),
            proj.model_dump_json(indent=2),
        )
    except Exception as exc:
        return f"❌ Lỗi dữ liệu cảnh: `{exc}`", gr.update(), validate_table_rows(proj), proj.model_dump_json(indent=2)


def on_add_beat(proj_name: str):
    proj = load_project_safe(proj_name)
    if not proj:
        return "❌ Chưa có dự án.", gr.update(), [], ""
    new_idx = len(proj.beats) + 1
    new_id = f"b{new_idx:02d}_new"
    existing = {b.id for b in proj.beats}
    while new_id in existing:
        new_idx += 1
        new_id = f"b{new_idx:02d}_new"
    proj.beats.append(
        Beat(
            id=new_id,
            section="Mục mới",
            title="Ý chính mới",
            template="concept_card",
            narration="Nhập lời giảng tiếng Việt tại đây.",
            params={"bullets": ["Ý chính 1", "Ý chính 2"]},
        )
    )
    save_project(proj_name, proj)
    return (
        f"➕ Đã thêm cảnh `{new_id}`.",
        gr.Dropdown(choices=beat_choices(proj), value=new_id),
        validate_table_rows(proj),
        proj.model_dump_json(indent=2),
    )


def on_delete_beat(proj_name: str, beat_id: str):
    proj = load_project_safe(proj_name)
    if not proj:
        return "❌ Chưa có dự án.", gr.update(), [], ""
    if len(proj.beats) <= 1:
        return "⚠️ Dự án cần tối thiểu 1 cảnh.", gr.update(), validate_table_rows(proj), proj.model_dump_json(indent=2)
    proj.beats = [b for b in proj.beats if b.id != beat_id]
    save_project(proj_name, proj)
    choices = beat_choices(proj)
    first = choices[0][1] if choices else None
    return (
        f"🗑️ Đã xóa cảnh `{beat_id}`.",
        gr.Dropdown(choices=choices, value=first),
        validate_table_rows(proj),
        proj.model_dump_json(indent=2),
    )


def on_save_raw_json(proj_name: str, raw_json: str):
    try:
        proj = VideoProject.model_validate_json(raw_json)
        save_project(proj_name, proj)
        choices = beat_choices(proj)
        first = choices[0][1] if choices else None
        return (
            f"✅ Đã lưu `project.json` ({len(proj.beats)} cảnh hợp lệ)!",
            gr.Dropdown(choices=choices, value=first),
            validate_table_rows(proj),
        )
    except Exception as exc:
        return f"❌ JSON không hợp lệ: `{exc}`", gr.update(), []


def on_preview_voice(
    sample_text: str,
    provider: str,
    voice_name: str,
    ref_audio_path: str | None,
    temperature: float,
    math_mode: bool,
):
    text = (sample_text or "").strip()
    if not text:
        return None, "❌ Hãy nhập một câu tiếng Việt để nghe thử."
    cfg = load_studio_config(CONFIG_PATH)
    glossary = load_glossary(cfg)
    tts_cfg = dict(cfg.get("tts", {}))
    tts_cfg["provider"] = provider
    tts_cfg["vieneu_voice"] = voice_name
    tts_cfg["vieneu_temperature"] = float(temperature)
    tts_cfg["vieneu_math_mode"] = bool(math_mode)
    if ref_audio_path:
        tts_cfg["vieneu_ref_audio"] = str(ref_audio_path)
    else:
        tts_cfg["vieneu_ref_audio"] = ""
    cfg["tts"] = tts_cfg

    preview_dir = STUDIO_ROOT / "build_preview"
    preview_dir.mkdir(parents=True, exist_ok=True)
    beat = Beat(id="preview", title="Nghe thử", template="title_card", narration=text)
    try:
        t0 = time.time()
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        res = synthesize_beats_audio(
            beats=[beat],
            audio_dir=preview_dir,
            cfg=cfg,
            glossary=glossary,
            voice_override=voice_name if provider == "vieneu" else None,
            provider_override=provider,
        )
        wav, dur, cached = res["preview"]
        elapsed = time.time() - t0
        shown = normalize_for_tts(text, glossary, bilingual_native=(provider == "vieneu"))
        tag = "cache" if cached else f"{elapsed:.2f}s"
        return str(wav), f"✅ Hoàn tất ({dur:.2f}s audio, xử lý {tag}). Văn bản đưa vào TTS: `{shown}`"
    except Exception as exc:
        return None, f"❌ Lỗi tạo audio: `{exc}`"


def on_prebuild_tts(
    proj_name: str, provider: str, voice_name: str, ref_audio_path: str | None, temperature: float, math_mode: bool
):
    proj = load_project_safe(proj_name)
    if not proj:
        return "❌ Chưa có `project.json`."
    cfg = load_studio_config(CONFIG_PATH)
    glossary = load_glossary(cfg)
    cfg["tts"].update(
        {
            "provider": provider,
            "vieneu_voice": voice_name,
            "vieneu_temperature": float(temperature),
            "vieneu_math_mode": bool(math_mode),
            "vieneu_ref_audio": str(ref_audio_path) if ref_audio_path else "",
        }
    )
    try:
        t0 = time.time()
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        audio_dir = project_path(proj_name) / "build" / "audio"
        res = synthesize_beats_audio(
            beats=proj.beats,
            audio_dir=audio_dir,
            cfg=cfg,
            glossary=glossary,
            voice_override=voice_name if provider == "vieneu" else None,
            provider_override=provider,
        )
        lines = [f"Đã tạo audio cho **{len(proj.beats)} cảnh** trong **{time.time() - t0:.1f}s**:"]
        total = 0.0
        for b in proj.beats:
            _, dur, cached = res[b.id]
            total += dur
            lines.append(f"- `{b.id}`: {dur:.2f}s ({'cache' if cached else 'mới'})")
        lines.append(f"**Tổng thời lượng:** `{total:.2f}s`")
        return "\n".join(lines)
    except Exception as exc:
        return f"❌ Lỗi TTS: `{exc}`"


def on_render_video(
    proj_name: str,
    quality: str,
    workers: int,
    provider: str,
    voice_name: str,
    ref_audio_path: str | None,
    temperature: float,
    math_mode: bool,
):
    logs: list[str] = []

    def emit(vid=None, grid=None, qa_md="", files=None):
        return "\n".join(logs), vid, grid, qa_md, (files or [])

    proj = load_project_safe(proj_name)
    if not proj:
        logs.append("❌ Không tìm thấy `project.json` trong dự án đã chọn.")
        yield emit()
        return

    cfg = load_studio_config(CONFIG_PATH)
    theme = load_theme(cfg)
    glossary = load_glossary(cfg)
    cfg["tts"].update(
        {
            "provider": provider,
            "vieneu_voice": voice_name,
            "vieneu_temperature": float(temperature),
            "vieneu_math_mode": bool(math_mode),
            "vieneu_ref_audio": str(ref_audio_path) if ref_audio_path else "",
        }
    )

    pdir = project_path(proj_name)
    build_dir = pdir / "build"
    output_dir = pdir / "output"
    audio_dir = build_dir / "audio"

    try:
        t_start = time.time()
        logs.append(f"🚀 Bắt đầu build `{proj.title}` (quality={quality}, tts={provider}, voice={voice_name})...")
        yield emit()

        # 1. Audio-first TTS
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        logs.append("🎙️ [1/4] Đang tạo giọng đọc (audio-first)...")
        yield emit()
        res = synthesize_beats_audio(
            beats=proj.beats,
            audio_dir=audio_dir,
            cfg=cfg,
            glossary=glossary,
            voice_override=voice_name if provider == "vieneu" else None,
            provider_override=provider,
        )
        audio_map: dict[str, tuple[Path, float]] = {}
        total_audio = 0.0
        for b in proj.beats:
            wav, dur, cached = res[b.id]
            audio_map[b.id] = (wav, dur)
            total_audio += dur
            logs.append(f"   • {b.id}: {dur:.2f}s ({'cache' if cached else 'mới'})")
        logs.append(f"   ⇒ Tổng audio: {total_audio:.2f}s")
        yield emit()

        # 2. Parallel Manim render
        logs.append(f"🎬 [2/4] Đang render {len(proj.beats)} cảnh ManimCE ({int(workers)} luồng)...")
        yield emit()
        artifacts = render_project_beats(
            beats=proj.beats,
            audio_map=audio_map,
            build_dir=build_dir,
            cfg=cfg,
            theme=theme,
            quality=quality,
            workers=int(workers),
        )
        for art in artifacts:
            logs.append(f"   • {art.beat_id}: {art.video_duration_sec:.2f}s ({'cache' if art.cached else 'render mới'})")
        yield emit()

        # 3. Compose FFmpeg
        out_name = f"{proj.project_id}_{quality}.mp4"
        logs.append(f"🧩 [3/4] Đang ghép video FFmpeg ({out_name}) + lọc âm + phụ đề...")
        yield emit()
        final_mp4, srt_path, chap_path, actual_dur = compose_final_video(
            beats=proj.beats,
            artifacts=artifacts,
            build_dir=build_dir,
            output_dir=output_dir,
            cfg=cfg,
            output_name=out_name,
        )

        # 4. QA
        logs.append("🔍 [4/4] Đang kiểm tra QA và tạo lưới ảnh...")
        yield emit()
        kf_items = [
            (f"{idx}. {b.id} ({b.template})", Path(a.keyframe_path))
            for idx, (b, a) in enumerate(zip(proj.beats, artifacts), start=1)
            if a.keyframe_path
        ]
        rep_path = output_dir / f"qa_report_{quality}.json"
        grid_path = build_dir / f"qa_sheet_{quality}.png"
        report = run_qa_checks(
            final_mp4=final_mp4,
            beat_keyframes=kf_items,
            report_path=rep_path,
            contact_sheet_path=grid_path,
            expected_duration_sec=total_audio,
        )
        elapsed = time.time() - t_start
        badge = "✅ PASS" if report["passed"] else "❌ FAIL"
        logs.append(f"🎉 Hoàn tất sau {elapsed:.1f}s! QA: {badge} ({actual_dur:.2f}s, {report['size_mb']} MB)")
        qa_md = (
            f"**Trạng thái QA:** {badge} &nbsp;|&nbsp; "
            f"**Độ phân giải:** `{report['resolution']}` @ `{report['fps']}` fps &nbsp;|&nbsp; "
            f"**Thời lượng:** `{report['duration_sec']}s` &nbsp;|&nbsp; "
            f"**Dung lượng:** `{report['size_mb']} MB`"
        )
        files = [str(final_mp4), str(srt_path), str(chap_path), str(rep_path)]
        yield emit(str(final_mp4), str(grid_path) if grid_path.exists() else None, qa_md, files)
    except Exception as exc:
        logs.append(f"❌ Lỗi build: {exc}")
        logs.append(traceback.format_exc()[-1200:])
        yield emit()


def on_save_yaml(yaml_text: str):
    try:
        parsed = yaml.safe_load(yaml_text)
        if not isinstance(parsed, dict):
            return "❌ Nội dung YAML phải là một object hợp lệ.", get_system_status_md()
        CONFIG_PATH.write_text(yaml_text, encoding="utf-8")
        return "✅ Đã lưu `studio.yaml`!", get_system_status_md()
    except Exception as exc:
        return f"❌ Lỗi YAML: `{exc}`", get_system_status_md()


# -------------------- UI Builder --------------------
def build_app() -> gr.Blocks:
    projs = list_projects()
    default_proj = "la_chuong4_uet" if "la_chuong4_uet" in projs else (projs[0] if projs else None)
    cfg = load_studio_config(CONFIG_PATH)
    default_voice = cfg.get("tts", {}).get("vieneu_voice", "Hải Đăng")
    init_slides_md, init_gallery = load_slides_summary(default_proj) if default_proj else ("", [])
    init_proj_obj = load_project_safe(default_proj) if default_proj else None
    init_bchoices = beat_choices(init_proj_obj)
    init_bid = init_bchoices[0][1] if init_bchoices else None
    init_bfields = _beat_to_fields(init_proj_obj, init_bid)
    init_vid, init_grid, init_qa_md, init_files = (
        load_latest_outputs(default_proj, "final") if default_proj else (None, None, "Chưa có video.", [])
    )

    with gr.Blocks(title="Math Video Studio") as demo:
        gr.HTML(
            """
            <div id="studio-header">
              <h1>🎬 Math Video Studio</h1>
              <p>
                <span class="badge">ManimCE + MathJax</span>
                <span class="badge">VieNeu-TTS RTX 4050</span>
                <span class="badge">Offline Pipeline</span>
                Biến slide bài giảng Đại học (Toán / ĐSTT / Giải tích / XSTK / ML) thành video tổng hợp chuẩn 1080p.
              </p>
            </div>
            """
        )

        # Shared top project bar
        with gr.Row():
            project_dd = gr.Dropdown(
                label="Dự án đang mở",
                choices=projs,
                value=default_proj,
                scale=4,
            )
            refresh_btn = gr.Button("🔄 Làm mới danh sách", scale=1)

        with gr.Tabs():
            # TAB 1: Projects & PDF Ingest
            with gr.Tab("📁 1. Dự án & Slide PDF"):
                with gr.Row():
                    with gr.Column(scale=5):
                        gr.Markdown("#### Tạo dự án mới từ file slide PDF")
                        pdf_upload = gr.File(label="Kéo thả file PDF bài giảng", file_types=[".pdf"], type="filepath")
                        pdf_path_in = gr.Textbox(
                            label="Hoặc nhập đường dẫn PDF trên máy",
                            placeholder="/home/nguoihayngai/Downloads/.../bai_giang.pdf",
                        )
                        with gr.Row():
                            new_proj_in = gr.Textbox(
                                label="Tên thư mục dự án",
                                placeholder="vd: gt1_chuong2_daoham",
                                scale=3,
                            )
                            max_pages_in = gr.Number(label="Số trang xuất ảnh (0 = hết)", value=10, precision=0, scale=1)
                        render_imgs_chk = gr.Checkbox(label="Xuất ảnh PNG xem trước slide", value=True)
                        ingest_btn = gr.Button("📥 Bóc tách Slide PDF (Ingest)", variant="primary")
                        ingest_status = gr.Markdown("")
                    with gr.Column(scale=6):
                        slides_summary_md = gr.Markdown(init_slides_md)
                        slides_gallery = gr.Gallery(
                            label="Xem nhanh các slide đã xuất ảnh",
                            value=init_gallery,
                            columns=3,
                            height=360,
                        )

            # TAB 2: Gate-1 Script Editor
            with gr.Tab("✏️ 2. Kịch bản (Gate 1)"):
                with gr.Accordion("🤖 Tự tạo kịch bản hàng loạt bằng AI (hỗ trợ 150+ slide, tự chia chunk & checkpoint)", open=False):
                    gr.Markdown(
                        "Tự động chia slide theo **mục + kích thước chunk** (12–18 slide/lần), lưu **checkpoint** từng phần "
                        "nên lỡ lỗi giữa chừng có thể chạy tiếp ngay. Có thể tách thành **series nhiều tập** hoặc **xuất Prompt Pack miễn phí** không cần API key."
                    )
                    default_preset = "Gemini API (OpenAI-compat)"
                    with gr.Row():
                        plan_preset_dd = gr.Dropdown(
                            label="Preset nhà cung cấp LLM",
                            choices=list(PROVIDER_PRESETS.keys()),
                            value=default_preset,
                            scale=2,
                        )
                        plan_base_url = gr.Textbox(
                            label="Base URL (OpenAI-compatible)",
                            value=PROVIDER_PRESETS[default_preset]["base_url"],
                            scale=3,
                        )
                        plan_model = gr.Textbox(
                            label="Model",
                            value=PROVIDER_PRESETS[default_preset]["model"],
                            scale=2,
                        )
                    plan_api_key = gr.Textbox(
                        label="API Key (không lưu vào đĩa; để trống nếu dùng Ollama local)",
                        type="password",
                        placeholder="AIza... / sk-... / bỏ trống với Ollama",
                    )
                    with gr.Row():
                        plan_start = gr.Number(label="Từ trang", value=1, precision=0)
                        plan_end = gr.Number(label="Đến trang (0 = hết)", value=0, precision=0)
                        plan_chunk_sz = gr.Number(label="Slide / chunk", value=12, precision=0)
                        plan_beats_ch = gr.Number(label="Cảnh / chunk", value=4, precision=0)
                    with gr.Row():
                        plan_split_chk = gr.Checkbox(
                            label="Tách thành series nhiều tập theo từng mục (khuyên dùng khi > 60 slide)",
                            value=True,
                        )
                        plan_resume_chk = gr.Checkbox(
                            label="Dùng lại checkpoint đã chạy (Resume)",
                            value=True,
                        )
                    with gr.Row():
                        auto_plan_btn = gr.Button("🚀 Tự tạo kịch bản bằng AI", variant="primary")
                        prompt_pack_btn = gr.Button("📦 Xuất Prompt Pack (miễn phí)")
                        download_zip_btn = gr.Button("⬇️ Tải ZIP toàn bộ Prompt")
                        merge_chunks_btn = gr.Button("🔗 Ghép JSON chunks")
                    with gr.Row():
                        with gr.Column(scale=5):
                            prompts_zip_dl = gr.File(
                                label="File ZIP toàn bộ plan_prompts (tải về tại đây)",
                                interactive=False,
                            )
                        with gr.Column(scale=6):
                            chunks_zip_up = gr.File(
                                label="Tải lên ZIP kết quả JSON chunks (hỗ trợ .zip hoặc .json)",
                                file_types=[".zip", ".json"],
                                type="filepath",
                            )
                            with gr.Row():
                                clear_old_chunks_chk = gr.Checkbox(
                                    label="Xóa chunk cũ trước khi nhập ZIP mới",
                                    value=True,
                                )
                                auto_merge_zip_chk = gr.Checkbox(
                                    label="Tự động ghép project.json ngay sau khi tải lên",
                                    value=True,
                                )
                            import_zip_btn = gr.Button("📤 Nhập ZIP JSON chunks", variant="secondary")
                    plan_log = gr.Textbox(label="Tiến trình sinh kịch bản", lines=6, interactive=False)
                    plan_files_out = gr.Files(label="Bộ Prompt Markdown / ZIP đã xuất")

                beat_dd = gr.Dropdown(label="Chọn cảnh (beat) để sửa", choices=init_bchoices, value=init_bid)
                with gr.Row():
                    b_id = gr.Textbox(label="Beat ID", value=init_bfields[0], scale=2)
                    b_sec = gr.Textbox(label="Section / Mục", value=init_bfields[1], scale=3)
                    b_tpl = gr.Dropdown(label="Template Manim", choices=TEMPLATES, value=init_bfields[3], scale=2)
                    b_src = gr.Dropdown(
                        label="Nguồn",
                        choices=["from_slide", "ai_analogy", "mixed"],
                        value=init_bfields[4],
                        scale=1,
                    )
                with gr.Row():
                    b_title = gr.Textbox(label="Tiêu đề hiển thị trên màn hình", value=init_bfields[2], scale=4)
                    b_pages = gr.Textbox(label="Trang slide (vd: 5,9)", value=init_bfields[5], scale=1)
                b_narr = gr.Textbox(
                    label="Lời giảng hiển thị (phụ đề SRT)",
                    value=init_bfields[6],
                    lines=2,
                )
                b_tts = gr.Textbox(
                    label="Lời đọc cho TTS (tùy chọn — để trống sẽ dùng lời giảng ở trên)",
                    value=init_bfields[7],
                    lines=2,
                )
                with gr.Row():
                    b_latex = gr.Code(
                        label="Công thức LaTeX (mỗi dòng 1 công thức, ASCII thuần)",
                        value=init_bfields[8],
                        language=None,
                        lines=5,
                    )
                    b_params = gr.Code(
                        label="Tham số template (JSON params)",
                        value=init_bfields[9],
                        language="json",
                        lines=5,
                    )
                with gr.Row():
                    save_beat_btn = gr.Button("💾 Lưu cảnh này", variant="primary")
                    add_beat_btn = gr.Button("➕ Thêm cảnh mới")
                    del_beat_btn = gr.Button("🗑️ Xóa cảnh", variant="stop")
                beat_status = gr.Markdown("")

                validate_df = gr.Dataframe(
                    headers=["#", "Beat ID", "Template", "Slides", "Nguồn", "Số từ", "Tiêu đề"],
                    value=validate_table_rows(init_proj_obj),
                    interactive=False,
                    label="Tổng quan toàn bộ kịch bản",
                )

                with gr.Accordion("Chế độ sửa toàn bộ project.json (copy/paste nhanh từ AI)", open=False):
                    raw_json_code = gr.Code(
                        label="project.json",
                        value=init_proj_obj.model_dump_json(indent=2) if init_proj_obj else "",
                        language="json",
                        lines=18,
                    )
                    save_raw_btn = gr.Button("💾 Lưu toàn bộ project.json")
                    raw_status = gr.Markdown("")

            # TAB 3: Voice Studio (VieNeu GPU)
            with gr.Tab("🎙️ 3. Giọng đọc (VieNeu GPU)"):
                with gr.Row():
                    with gr.Column(scale=5):
                        tts_provider_dd = gr.Dropdown(
                            label="Engine TTS",
                            choices=[
                                ("VieNeu-TTS v3 Turbo (Local RTX 4050 — khuyên dùng)", "vieneu"),
                                ("Edge-TTS (Cloud miễn phí, chậm hơn)", "edge_tts"),
                                ("Silent (Offline không tiếng để test bố cục)", "silent"),
                            ],
                            value=cfg.get("tts", {}).get("provider", "vieneu"),
                        )
                        voice_dd = gr.Dropdown(
                            label="Giọng đọc (25 giọng VieNeu Bắc / Trung / Nam)",
                            choices=VIENEU_VOICES,
                            value=default_voice,
                        )
                        ref_audio_in = gr.Audio(
                            label="Tùy chọn: Tải hoặc thu 3–5s giọng mẫu để CLONE giọng riêng",
                            type="filepath",
                            sources=["upload", "microphone"],
                        )
                        with gr.Row():
                            temp_slider = gr.Slider(
                                label="Temperature (thấp = ổn định hơn)",
                                minimum=0.3,
                                maximum=1.1,
                                step=0.02,
                                value=float(cfg.get("tts", {}).get("vieneu_temperature", 0.72)),
                            )
                            math_mode_chk = gr.Checkbox(
                                label="Bật math_mode (đọc công thức toán)",
                                value=bool(cfg.get("tts", {}).get("vieneu_math_mode", True)),
                            )
                    with gr.Column(scale=6):
                        preview_text_in = gr.Textbox(
                            label="Câu kiểm tra phát âm Việt–Anh & Toán",
                            value=(
                                "Chào các bạn! Với ma trận A cỡ m nhân n, rank(A) + nullity(A) = n. "
                                "Một eigenvector khác không sẽ không đổi hướng khi biến đổi qua A."
                            ),
                            lines=4,
                        )
                        with gr.Row():
                            preview_btn = gr.Button("🔊 Nghe thử giọng ngay (GPU)", variant="primary")
                            prebuild_tts_btn = gr.Button("⚡ Tạo trước audio cả dự án")
                        preview_audio = gr.Audio(label="Audio nghe thử (48kHz)", type="filepath", autoplay=True)
                        preview_status = gr.Markdown("")

            # TAB 4: Render & Gate-2 QA
            with gr.Tab("🎬 4. Render & Kiểm duyệt"):
                with gr.Row():
                    quality_dd = gr.Radio(
                        label="Chất lượng xuất",
                        choices=[
                            ("Bản nháp nhanh (480p @ 15fps — ~20s)", "draft"),
                            ("Full HD xuất bản (1080p @ 30fps — ~1 phút)", "final"),
                        ],
                        value="final",
                        scale=3,
                    )
                    workers_sl = gr.Slider(
                        label="Số luồng render Manim",
                        minimum=1,
                        maximum=8,
                        step=1,
                        value=int(cfg.get("studio", {}).get("max_render_workers", 4)),
                        scale=2,
                    )
                    render_btn = gr.Button("🚀 Bắt đầu Render Video", variant="primary", scale=2)

                render_log = gr.Textbox(label="Nhật ký tiến trình", lines=7, interactive=False)
                qa_status_md = gr.Markdown(init_qa_md)

                with gr.Row():
                    video_out = gr.Video(label="Video thành phẩm", value=init_vid, height=390)
                    qa_sheet_out = gr.Image(
                        label="Lưới ảnh QA tất cả cảnh (Gate 2)",
                        value=init_grid,
                        type="filepath",
                        height=390,
                    )
                files_out = gr.Files(label="Tải về (MP4 / Phụ đề SRT / Chapters / QA Report)", value=init_files)

            # TAB 5: Settings
            with gr.Tab("⚙️ 5. Cài đặt Studio"):
                sys_status_md = gr.Markdown(get_system_status_md())
                yaml_editor = gr.Code(
                    label="studio.yaml (cấu hình mặc định toàn hệ thống)",
                    value=CONFIG_PATH.read_text(encoding="utf-8"),
                    language="yaml",
                    lines=20,
                )
                save_yaml_btn = gr.Button("💾 Lưu studio.yaml", variant="primary")
                yaml_status = gr.Markdown("")

        # -------------------- Wiring --------------------
        refresh_btn.click(on_refresh_projects, inputs=[project_dd], outputs=[project_dd])

        project_dd.change(
            on_select_project,
            inputs=[project_dd],
            outputs=[
                slides_summary_md,
                slides_gallery,
                beat_dd,
                validate_df,
                raw_json_code,
                video_out,
                qa_sheet_out,
                qa_status_md,
                files_out,
                b_id,
                b_sec,
                b_title,
                b_tpl,
                b_src,
                b_pages,
                b_narr,
                b_tts,
                b_latex,
                b_params,
            ],
        )

        ingest_btn.click(
            on_ingest_pdf,
            inputs=[pdf_upload, pdf_path_in, new_proj_in, render_imgs_chk, max_pages_in],
            outputs=[ingest_status, project_dd, slides_summary_md, slides_gallery],
        )

        plan_preset_dd.change(on_preset_change, inputs=[plan_preset_dd], outputs=[plan_base_url, plan_model])
        prompt_pack_btn.click(
            on_export_prompt_pack,
            inputs=[project_dd, plan_start, plan_end, plan_chunk_sz, plan_beats_ch],
            outputs=[plan_log, plan_files_out, prompts_zip_dl],
        )
        download_zip_btn.click(
            on_download_prompts_zip,
            inputs=[project_dd, plan_start, plan_end, plan_chunk_sz, plan_beats_ch],
            outputs=[plan_log, plan_files_out, prompts_zip_dl],
        )
        import_zip_btn.click(
            on_upload_chunks_zip,
            inputs=[
                project_dd,
                chunks_zip_up,
                clear_old_chunks_chk,
                auto_merge_zip_chk,
                plan_split_chk,
                voice_dd,
            ],
            outputs=[plan_log, beat_dd, validate_df, raw_json_code, project_dd],
        )
        merge_chunks_btn.click(
            on_merge_chunks,
            inputs=[project_dd, plan_split_chk, voice_dd],
            outputs=[plan_log, beat_dd, validate_df, raw_json_code, project_dd],
        )
        auto_plan_btn.click(
            on_auto_plan,
            inputs=[
                project_dd,
                plan_base_url,
                plan_api_key,
                plan_model,
                plan_start,
                plan_end,
                plan_chunk_sz,
                plan_beats_ch,
                plan_split_chk,
                plan_resume_chk,
                voice_dd,
            ],
            outputs=[plan_log, beat_dd, validate_df, raw_json_code, project_dd],
        )

        beat_dd.change(
            on_select_beat,
            inputs=[project_dd, beat_dd],
            outputs=[b_id, b_sec, b_title, b_tpl, b_src, b_pages, b_narr, b_tts, b_latex, b_params],
        )

        save_beat_btn.click(
            on_save_beat,
            inputs=[project_dd, beat_dd, b_id, b_sec, b_title, b_tpl, b_src, b_pages, b_narr, b_tts, b_latex, b_params],
            outputs=[beat_status, beat_dd, validate_df, raw_json_code],
        )
        add_beat_btn.click(
            on_add_beat,
            inputs=[project_dd],
            outputs=[beat_status, beat_dd, validate_df, raw_json_code],
        )
        del_beat_btn.click(
            on_delete_beat,
            inputs=[project_dd, beat_dd],
            outputs=[beat_status, beat_dd, validate_df, raw_json_code],
        )
        save_raw_btn.click(
            on_save_raw_json,
            inputs=[project_dd, raw_json_code],
            outputs=[raw_status, beat_dd, validate_df],
        )

        preview_btn.click(
            on_preview_voice,
            inputs=[preview_text_in, tts_provider_dd, voice_dd, ref_audio_in, temp_slider, math_mode_chk],
            outputs=[preview_audio, preview_status],
        )
        prebuild_tts_btn.click(
            on_prebuild_tts,
            inputs=[project_dd, tts_provider_dd, voice_dd, ref_audio_in, temp_slider, math_mode_chk],
            outputs=[preview_status],
        )

        render_btn.click(
            on_render_video,
            inputs=[
                project_dd,
                quality_dd,
                workers_sl,
                tts_provider_dd,
                voice_dd,
                ref_audio_in,
                temp_slider,
                math_mode_chk,
            ],
            outputs=[render_log, video_out, qa_sheet_out, qa_status_md, files_out],
        )

        save_yaml_btn.click(
            on_save_yaml,
            inputs=[yaml_editor],
            outputs=[yaml_status, sys_status_md],
        )

    return demo


def main() -> None:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    port = int(os.environ.get("MVS_PORT", "7860"))
    open_browser = os.environ.get("MVS_OPEN_BROWSER", "1") == "1"
    demo = build_app()
    demo.queue(default_concurrency_limit=2).launch(
        server_name="127.0.0.1",
        server_port=port,
        inbrowser=open_browser,
        allowed_paths=[str(STUDIO_ROOT)],
        theme=gr.themes.Soft(primary_hue="blue", secondary_hue="amber"),
        css=CUSTOM_CSS,
    )


if __name__ == "__main__":
    main()
