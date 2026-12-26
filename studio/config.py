"""Configuration loader for studio.yaml, theme palette, and pronunciation glossary."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import yaml

STUDIO_ROOT = Path(__file__).resolve().parent.parent


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_studio_config(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or (STUDIO_ROOT / "studio.yaml")
    return load_yaml(path)


def load_theme(cfg: dict[str, Any]) -> dict[str, Any]:
    theme_rel = cfg.get("studio", {}).get("theme", "configs/themes/uet_clean.json")
    return load_json(STUDIO_ROOT / theme_rel)


def load_glossary(cfg: dict[str, Any]) -> dict[str, str]:
    glossary_rel = cfg.get("studio", {}).get("glossary", "configs/pronunciation_glossary.json")
    data = load_json(STUDIO_ROOT / glossary_rel)
    return dict(data.get("replacements", {}))


def resolve_latex_backend(cfg: dict[str, Any]) -> str:
    requested = cfg.get("latex", {}).get("backend", "auto")
    if requested == "system_tex":
        return "system_tex"
    if requested == "mathjax":
        return "mathjax"
    if shutil.which("pdflatex") and shutil.which("dvisvgm"):
        return "system_tex"
    return "mathjax"


def resolve_video_encoder(cfg: dict[str, Any]) -> str:
    requested = cfg.get("video", {}).get("encoder", "auto")
    if requested != "auto":
        return requested
    # Test if NVENC can actually open on this GPU/driver
    import subprocess

    try:
        res = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=256x256:d=0.1",
                "-c:v",
                "h264_nvenc",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            timeout=5,
        )
        if res.returncode == 0:
            return "h264_nvenc"
    except Exception:
        pass
    return "libx264"
