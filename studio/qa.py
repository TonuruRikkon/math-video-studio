"""Automated QA checks and visual contact sheet generation."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def probe_video_info(video_path: Path) -> dict[str, Any]:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(res.stdout)


def extract_keyframe(video_path: Path, out_png: Path, frac: float = 0.65) -> Path:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    info = probe_video_info(video_path)
    duration = float(info.get("format", {}).get("duration", 1.0))
    ts = max(0.1, min(duration - 0.1, duration * frac))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(out_png),
        ],
        check=True,
    )
    return out_png


def build_contact_sheet(
    items: list[tuple[str, Path]],
    out_png: Path,
    cols: int = 2,
    tile_w: int = 640,
    tile_h: int = 360,
) -> Path:
    """Arrange scene keyframes into a single labeled PNG for rapid Gate-2 visual QA."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    if not items:
        raise ValueError("No keyframes provided for contact sheet.")

    rows = math.ceil(len(items) / cols)
    pad = 16
    label_h = 30
    sheet_w = cols * tile_w + (cols + 1) * pad
    sheet_h = rows * (tile_h + label_h) + (rows + 1) * pad

    canvas = Image.new("RGB", (sheet_w, sheet_h), (8, 16, 28))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Medium.ttf", 18)
    except Exception:
        font = ImageFont.load_default()

    for idx, (label, path) in enumerate(items):
        r, c = divmod(idx, cols)
        x = pad + c * (tile_w + pad)
        y = pad + r * (tile_h + label_h + pad)
        img = Image.open(path).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        canvas.paste(img, (x, y))
        draw.rectangle([x, y, x + tile_w, y + tile_h], outline=(42, 75, 117), width=2)
        draw.text((x + 6, y + tile_h + 5), label, fill=(241, 245, 249), font=font)

    canvas.save(out_png)
    return out_png


def run_qa_checks(
    final_mp4: Path,
    beat_keyframes: list[tuple[str, Path]],
    report_path: Path,
    contact_sheet_path: Path,
    expected_duration_sec: float | None = None,
) -> dict[str, Any]:
    info = probe_video_info(final_mp4)
    streams = info.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(info.get("format", {}).get("duration", 0.0))
    size_mb = round(final_mp4.stat().st_size / (1024 * 1024), 2)

    checks: dict[str, bool] = {
        "file_exists": final_mp4.exists() and final_mp4.stat().st_size > 10_000,
        "has_video_stream": v_stream is not None,
        "has_audio_stream": a_stream is not None,
        "duration_positive": duration > 1.0,
    }
    if expected_duration_sec is not None:
        # Allow ~1 frame rounding per beat at 15fps (0.08s/beat) or 0.5% of total duration
        tol = max(1.0, len(beat_keyframes) * 0.08, expected_duration_sec * 0.005)
        checks["av_duration_synced"] = abs(duration - expected_duration_sec) <= tol

    if beat_keyframes:
        build_contact_sheet(beat_keyframes, contact_sheet_path)

    report = {
        "video_path": str(final_mp4),
        "size_mb": size_mb,
        "duration_sec": round(duration, 2),
        "expected_duration_sec": round(expected_duration_sec, 2) if expected_duration_sec else None,
        "resolution": f"{v_stream.get('width')}x{v_stream.get('height')}" if v_stream else None,
        "video_codec": v_stream.get("codec_name") if v_stream else None,
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
        "fps": v_stream.get("r_frame_rate") if v_stream else None,
        "checks": checks,
        "passed": all(checks.values()),
        "contact_sheet": str(contact_sheet_path) if beat_keyframes else None,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
