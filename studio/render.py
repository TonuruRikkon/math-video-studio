"""Hash-cached parallel ManimCE beat renderer."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from .config import STUDIO_ROOT, resolve_latex_backend
from .qa import extract_keyframe
from .schema import Beat, BeatArtifact
from .templates import TEMPLATE_VERSION
from .tts import probe_duration_sec

RUNNER_CODE = """from studio.templates import StudioBeatScene

class BeatRenderScene(StudioBeatScene):
    pass
"""


def _beat_cache_hash(
    beat: Beat,
    duration_sec: float,
    theme: dict[str, Any],
    quality: str,
    latex_backend: str,
    fps: int,
    width: int,
    height: int,
) -> str:
    payload = {
        "template_version": TEMPLATE_VERSION,
        "beat": beat.model_dump(),
        "duration_sec": round(duration_sec, 3),
        "theme": theme,
        "quality": quality,
        "latex_backend": latex_backend,
        "fps": fps,
        "res": [width, height],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:14]


def _render_one(
    idx: int,
    total: int,
    beat: Beat,
    audio_path: Path,
    audio_dur: float,
    build_dir: Path,
    cfg: dict[str, Any],
    theme: dict[str, Any],
    quality: str,
    latex_backend: str,
) -> BeatArtifact:
    studio_cfg = cfg.get("studio", {})
    if quality == "final":
        fps = int(studio_cfg.get("fps_final", 30))
        width, height = studio_cfg.get("resolution_final", [1920, 1080])
    else:
        fps = int(studio_cfg.get("fps_draft", 15))
        width, height = studio_cfg.get("resolution_draft", [854, 480])

    h = _beat_cache_hash(beat, audio_dur, theme, quality, latex_backend, fps, width, height)
    clips_dir = build_dir / "clips"
    kf_dir = build_dir / "keyframes"
    payload_dir = build_dir / "payloads"
    svg_cache_dir = build_dir / "svgs"
    for d in (clips_dir, kf_dir, payload_dir, svg_cache_dir):
        d.mkdir(parents=True, exist_ok=True)

    out_mp4 = clips_dir / f"{beat.id}_{quality}_{h}.mp4"
    out_kf = kf_dir / f"{beat.id}_{quality}_{h}.png"

    if out_mp4.exists() and out_mp4.stat().st_size > 10_000:
        if not out_kf.exists():
            extract_keyframe(out_mp4, out_kf, frac=0.72)
        return BeatArtifact(
            beat_id=beat.id,
            cache_hash=h,
            audio_path=str(audio_path),
            audio_duration_sec=audio_dur,
            video_path=str(out_mp4),
            video_duration_sec=probe_duration_sec(out_mp4),
            keyframe_path=str(out_kf),
            cached=True,
        )

    runner_py = build_dir / "_beat_runner.py"
    if not runner_py.exists():
        runner_py.write_text(RUNNER_CODE, encoding="utf-8")

    payload = {
        "beat": beat.model_dump(),
        "theme": theme,
        "svg_cache_dir": str(svg_cache_dir),
        "latex_backend": latex_backend,
        "target_duration_sec": audio_dur,
        "progress_frac": idx / max(1, total),
        "beat_index": idx,
        "total_beats": total,
    }
    payload_path = payload_dir / f"{beat.id}_{h}.json"
    payload_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    manim_media = build_dir / "manim_media" / f"{beat.id}_{h}"
    env = os.environ.copy()
    env["MVS_PAYLOAD_PATH"] = str(payload_path)
    env["PYTHONPATH"] = f"{STUDIO_ROOT}:{env.get('PYTHONPATH', '')}".rstrip(":")

    cmd = [
        sys.executable,
        "-m",
        "manim",
        "render",
        "--disable_caching",
        "--progress_bar",
        "none",
        "--media_dir",
        str(manim_media),
        "--fps",
        str(fps),
        "-r",
        f"{width},{height}",
        "-o",
        out_mp4.name,
        str(runner_py),
        "BeatRenderScene",
    ]
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Manim render failed for beat {beat.id} (template={beat.template}):\n"
            f"--- STDOUT ---\n{res.stdout[-2000:]}\n--- STDERR ---\n{res.stderr[-2500:]}"
        )

    # Locate Manim output mp4 inside media_dir
    found = list(manim_media.rglob(out_mp4.name))
    if not found:
        found = list(manim_media.rglob("*.mp4"))
    if not found:
        raise RuntimeError(f"Manim succeeded but no MP4 found under {manim_media}")

    found[0].replace(out_mp4)
    extract_keyframe(out_mp4, out_kf, frac=0.72)

    return BeatArtifact(
        beat_id=beat.id,
        cache_hash=h,
        audio_path=str(audio_path),
        audio_duration_sec=audio_dur,
        video_path=str(out_mp4),
        video_duration_sec=probe_duration_sec(out_mp4),
        keyframe_path=str(out_kf),
        cached=False,
    )


def render_project_beats(
    beats: list[Beat],
    audio_map: dict[str, tuple[Path, float]],
    build_dir: Path,
    cfg: dict[str, Any],
    theme: dict[str, Any],
    quality: str = "draft",
    workers: int | None = None,
) -> list[BeatArtifact]:
    latex_backend = resolve_latex_backend(cfg)
    max_workers = workers or int(cfg.get("studio", {}).get("max_render_workers", 4))
    total = len(beats)
    results: dict[str, BeatArtifact] = {}

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = {
            pool.submit(
                _render_one,
                idx,
                total,
                beat,
                audio_map[beat.id][0],
                audio_map[beat.id][1],
                build_dir,
                cfg,
                theme,
                quality,
                latex_backend,
            ): beat.id
            for idx, beat in enumerate(beats, start=1)
        }
        for fut in as_completed(futures):
            art = fut.result()
            results[art.beat_id] = art

    return [results[b.id] for b in beats]
