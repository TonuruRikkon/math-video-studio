"""Unified CLI for Math Video Studio."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

from .compose import compose_final_video
from .config import load_glossary, load_studio_config, load_theme, resolve_latex_backend, resolve_video_encoder
from .ingest import ingest_pdf
from .planner import PROVIDER_PRESETS, export_prompt_pack, merge_chunk_jsons, plan_deck_with_llm
from .qa import run_qa_checks
from .render import render_project_beats
from .schema import VideoProject
from .tts import synthesize_beats_audio

console = Console()


def _load_project(project_dir: Path) -> VideoProject:
    proj_file = project_dir / "project.json"
    if not proj_file.exists():
        raise FileNotFoundError(f"Missing project.json in {project_dir}")
    return VideoProject.model_validate_json(proj_file.read_text(encoding="utf-8"))


def cmd_app(args: argparse.Namespace) -> int:
    import os

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    if args.port:
        os.environ["MVS_PORT"] = str(args.port)
    if args.no_browser:
        os.environ["MVS_OPEN_BROWSER"] = "0"
    from .app import main as app_main

    app_main()
    return 0


def cmd_merge_chunks(args: argparse.Namespace) -> int:
    project_dir = Path(args.project).resolve()
    written = merge_chunk_jsons(
        project_dir=project_dir,
        split_by_section=args.split_by_section,
        voice=args.voice,
    )
    for p in written:
        console.print(f"[bold green]Merged:[/bold green] {p}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    cfg = load_studio_config()
    table = Table(title="Math Video Studio — Local Machine Status")
    table.add_column("Component", style="cyan")
    table.add_column("Value", style="green")
    table.add_row("LaTeX Backend", resolve_latex_backend(cfg))
    table.add_row("Video Encoder", resolve_video_encoder(cfg))
    table.add_row("TTS Provider", f"{cfg['tts']['provider']} ({cfg['tts'].get('vieneu_voice') if cfg['tts']['provider']=='vieneu' else cfg['tts']['voice']})")
    table.add_row("Render Workers", str(cfg["studio"]["max_render_workers"]))
    table.add_row("Draft Res/FPS", f"{cfg['studio']['resolution_draft']} @ {cfg['studio']['fps_draft']}fps")
    table.add_row("Final Res/FPS", f"{cfg['studio']['resolution_final']} @ {cfg['studio']['fps_final']}fps")
    console.print(table)
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    project_dir = Path(args.project).resolve()
    pdf_path = Path(args.pdf).resolve()
    deck = ingest_pdf(
        pdf_path=pdf_path,
        project_dir=project_dir,
        render_images=args.render_images,
        dpi=args.dpi,
        max_image_pages=args.max_pages,
    )
    console.print(
        f"[bold green]Ingested:[/bold green] {deck.title} — "
        f"{deck.total_pages} slides, {len(deck.sections)} sections -> {project_dir / 'source/slides.json'}"
    )
    for sec in deck.sections:
        console.print(f"  • {sec}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    project_dir = Path(args.project).resolve()
    proj = _load_project(project_dir)
    table = Table(title=f"Gate-1 Validation: {proj.title}")
    table.add_column("#", justify="right")
    table.add_column("Beat ID", style="cyan")
    table.add_column("Template", style="magenta")
    table.add_column("Slides")
    table.add_column("Source")
    table.add_column("Words", justify="right")
    for idx, b in enumerate(proj.beats, start=1):
        pages = ",".join(str(p) for p in b.source_pages) or "-"
        words = len((b.tts_text or b.narration).split())
        table.add_row(str(idx), b.id, b.template, pages, b.source_type, str(words))
    console.print(table)
    console.print(f"[bold green]OK:[/bold green] {len(proj.beats)} beats passed schema validation.")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    import os

    project_dir = Path(args.project).resolve()
    if args.prompt_pack:
        from .schema import LectureDeck

        deck = LectureDeck.model_validate_json((project_dir / "source" / "slides.json").read_text(encoding="utf-8"))
        paths = export_prompt_pack(
            deck=deck,
            project_dir=project_dir,
            start_page=args.start_page,
            end_page=args.end_page,
            max_slides_per_chunk=args.chunk_size,
            target_beats_per_chunk=args.beats_per_chunk,
        )
        console.print(f"[bold green]Exported {len(paths)} prompt files[/bold green] -> {paths[0].parent}")
        return 0

    preset = PROVIDER_PRESETS.get(args.preset, {})
    base_url = args.base_url or preset.get("base_url", "https://generativelanguage.googleapis.com/v1beta/openai")
    model = args.model or preset.get("model", "gemini-2.5-flash")
    api_key = args.api_key or os.environ.get("MVS_LLM_API_KEY", "") or os.environ.get("GEMINI_API_KEY", "")
    plan_deck_with_llm(
        project_dir=project_dir,
        base_url=base_url,
        api_key=api_key,
        model=model,
        start_page=args.start_page,
        end_page=args.end_page,
        max_slides_per_chunk=args.chunk_size,
        target_beats_per_chunk=args.beats_per_chunk,
        split_by_section=args.split_by_section,
        resume=not args.no_resume,
        progress_cb=lambda m: console.print(m),
    )
    return 0


def cmd_voices(args: argparse.Namespace) -> int:
    import os

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    from vieneu import Vieneu

    engine = Vieneu(mode="v3turbo", device="cpu")
    try:
        table = Table(title="VieNeu-TTS v3 Turbo — Preset Voices")
        table.add_column("#", justify="right")
        table.add_column("Label", style="cyan")
        table.add_column("Voice ID", style="green")
        for idx, (label, vid) in enumerate(engine.list_preset_voices(), start=1):
            table.add_row(str(idx), label, vid)
        console.print(table)
    finally:
        engine.close()
    return 0


def cmd_tts(args: argparse.Namespace) -> int:
    cfg = load_studio_config()
    glossary = load_glossary(cfg)
    project_dir = Path(args.project).resolve()
    proj = _load_project(project_dir)
    audio_dir = project_dir / "build" / "audio"
    res = synthesize_beats_audio(
        beats=proj.beats,
        audio_dir=audio_dir,
        cfg=cfg,
        glossary=glossary,
        voice_override=args.voice or proj.voice,
        provider_override=args.tts_provider,
    )
    total = 0.0
    for b in proj.beats:
        _, dur, cached = res[b.id]
        total += dur
        tag = "[dim]cache[/dim]" if cached else "[green]new[/green]"
        console.print(f"  TTS {b.id:<22} {dur:5.2f}s  {tag}")
    console.print(f"[bold green]TTS ready:[/bold green] {total:.2f}s total in {audio_dir}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    cfg = load_studio_config()
    theme = load_theme(cfg)
    glossary = load_glossary(cfg)
    project_dir = Path(args.project).resolve()
    proj = _load_project(project_dir)
    build_dir = project_dir / "build"
    output_dir = project_dir / "output"
    audio_dir = build_dir / "audio"

    console.print(f"[bold cyan]Building project:[/bold cyan] {proj.title} (quality={args.quality})")

    # Stage 1: Audio-first TTS (shared GPU batching for VieNeu)
    res = synthesize_beats_audio(
        beats=proj.beats,
        audio_dir=audio_dir,
        cfg=cfg,
        glossary=glossary,
        voice_override=args.voice or proj.voice,
        provider_override=args.tts_provider,
    )
    audio_map: dict[str, tuple[Path, float]] = {}
    total_audio = 0.0
    for b in proj.beats:
        wav, dur, cached = res[b.id]
        audio_map[b.id] = (wav, dur)
        total_audio += dur
        tag = "[dim]cache[/dim]" if cached else "[green]new[/green]"
        console.print(f"  TTS {b.id:<22} {dur:5.2f}s  {tag}")

    console.print(f"[bold]Total audio clock:[/bold] {total_audio:.2f}s")

    # Stage 2: Parallel cached Manim render
    console.print(f"[bold cyan]Rendering Manim beats ({args.quality})...[/bold cyan]")
    artifacts = render_project_beats(
        beats=proj.beats,
        audio_map=audio_map,
        build_dir=build_dir,
        cfg=cfg,
        theme=theme,
        quality=args.quality,
        workers=args.workers,
    )
    for art in artifacts:
        tag = "[dim]cache[/dim]" if art.cached else "[green]rendered[/green]"
        console.print(f"  MANIM {art.beat_id:<20} {art.video_duration_sec:5.2f}s  {tag}")

    # Stage 3: Compose MP4 + SRT + Chapters
    out_name = f"{proj.project_id}_{args.quality}.mp4"
    console.print(f"[bold cyan]Composing {out_name}...[/bold cyan]")
    final_mp4, srt_path, chap_path, actual_dur = compose_final_video(
        beats=proj.beats,
        artifacts=artifacts,
        build_dir=build_dir,
        output_dir=output_dir,
        cfg=cfg,
        output_name=out_name,
    )

    # Stage 4: Automated QA + Contact Sheet
    kf_items = [
        (f"{idx}. {b.id} ({b.template})", Path(a.keyframe_path))
        for idx, (b, a) in enumerate(zip(proj.beats, artifacts), start=1)
        if a.keyframe_path
    ]
    report = run_qa_checks(
        final_mp4=final_mp4,
        beat_keyframes=kf_items,
        report_path=output_dir / f"qa_report_{args.quality}.json",
        contact_sheet_path=build_dir / f"qa_sheet_{args.quality}.png",
        expected_duration_sec=total_audio,
    )

    status_color = "green" if report["passed"] else "red"
    console.print(f"\n[bold {status_color}]QA PASSED: {report['passed']}[/bold {status_color}]")
    console.print(f"  Video   : {final_mp4} ({report['size_mb']} MB, {actual_dur:.2f}s, {report['resolution']})")
    console.print(f"  Sub     : {srt_path}")
    console.print(f"  Chapters: {chap_path}")
    console.print(f"  QA Grid : {report['contact_sheet']}")
    console.print(f"  Report  : {output_dir / f'qa_report_{args.quality}.json'}")
    return 0 if report["passed"] else 1


def main(argv: list[str] | None = None) -> int:
    epilog = (
        "Vi du dung nhanh:\n"
        "  mvs app                                      # Mo giao dien web http://127.0.0.1:7860\n"
        "  mvs status                                   # Kiem tra GPU, LaTeX, encoder, TTS\n"
        "  mvs voices                                   # Xem 25 giong VieNeu-TTS\n"
        "  mvs ingest --pdf file.pdf --project projects/bai_moi --render-images\n"
        "  mvs plan --project projects/bai_moi --prompt-pack --chunk-size 12\n"
        "  mvs merge-chunks --project projects/bai_moi --split-by-section\n"
        "  mvs build --project projects/bai_moi --quality draft   # Hoac final (1080p)\n"
    )
    parser = argparse.ArgumentParser(
        prog="mvs",
        description="Math Video Studio CLI — Local AI Pipeline (ManimCE + MathJax + VieNeu-TTS)",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_app = sub.add_parser("app", help="Open local Gradio web UI (http://127.0.0.1:7860)")
    p_app.add_argument("--port", type=int, default=None)
    p_app.add_argument("--no-browser", action="store_true")
    p_app.set_defaults(func=cmd_app)

    p_merge = sub.add_parser("merge-chunks", help="Merge Prompt Pack JSON replies into project.json")
    p_merge.add_argument("--project", required=True)
    p_merge.add_argument("--split-by-section", action="store_true")
    p_merge.add_argument("--voice", default="Hải Đăng")
    p_merge.set_defaults(func=cmd_merge_chunks)

    p_status = sub.add_parser("status", help="Show detected local tools/encoders")
    p_status.set_defaults(func=cmd_status)

    p_ingest = sub.add_parser("ingest", help="Extract lecture slides PDF -> slides.json")
    p_ingest.add_argument("--pdf", required=True)
    p_ingest.add_argument("--project", required=True)
    p_ingest.add_argument("--render-images", action="store_true")
    p_ingest.add_argument("--dpi", type=int, default=120)
    p_ingest.add_argument("--max-pages", type=int, default=None)
    p_ingest.set_defaults(func=cmd_ingest)

    p_val = sub.add_parser("validate", help="Gate-1 validate project.json")
    p_val.add_argument("--project", required=True)
    p_val.set_defaults(func=cmd_validate)

    p_plan = sub.add_parser("plan", help="Chunked AI script generator for 100-300+ slides")
    p_plan.add_argument("--project", required=True)
    p_plan.add_argument("--preset", default="Gemini API (OpenAI-compat)")
    p_plan.add_argument("--base-url", default=None)
    p_plan.add_argument("--model", default=None)
    p_plan.add_argument("--api-key", default=None)
    p_plan.add_argument("--start-page", type=int, default=1)
    p_plan.add_argument("--end-page", type=int, default=None)
    p_plan.add_argument("--chunk-size", type=int, default=12)
    p_plan.add_argument("--beats-per-chunk", type=int, default=4)
    p_plan.add_argument("--split-by-section", action="store_true")
    p_plan.add_argument("--no-resume", action="store_true")
    p_plan.add_argument("--prompt-pack", action="store_true")
    p_plan.set_defaults(func=cmd_plan)

    p_voices = sub.add_parser("voices", help="List built-in VieNeu-TTS preset voices")
    p_voices.set_defaults(func=cmd_voices)

    p_tts = sub.add_parser("tts", help="Generate cached audio-first narration tracks")
    p_tts.add_argument("--project", required=True)
    p_tts.add_argument("--tts-provider", choices=["vieneu", "edge_tts", "silent"], default=None)
    p_tts.add_argument("--voice", default=None)
    p_tts.set_defaults(func=cmd_tts)

    p_build = sub.add_parser("build", help="Run TTS -> Manim -> FFmpeg -> QA")
    p_build.add_argument("--project", required=True)
    p_build.add_argument("--quality", choices=["draft", "final"], default="draft")
    p_build.add_argument("--tts-provider", choices=["vieneu", "edge_tts", "silent"], default=None)
    p_build.add_argument("--voice", default=None)
    p_build.add_argument("--workers", type=int, default=None)
    p_build.set_defaults(func=cmd_build)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
