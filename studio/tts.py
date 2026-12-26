"""Audio-first TTS stage with VieNeu-TTS GPU batching, edge-tts, and silent modes."""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from .schema import Beat

# Words that should stay in natural English for bilingual neural engines (VieNeu v3 Turbo)
BILINGUAL_SKIP_KEYS = {"Span", "eigenvalue", "eigenvector", "gradient", "Hessian", "Jacobian", "LTI", "vectơ", "Vectơ"}


def normalize_for_tts(text: str, glossary: dict[str, str], bilingual_native: bool = False) -> str:
    out = text
    for src, dst in sorted(glossary.items(), key=lambda kv: len(kv[0]), reverse=True):
        if bilingual_native and src in BILINGUAL_SKIP_KEYS:
            continue
        if re.fullmatch(r"[A-Za-z0-9_]+", src):
            out = re.sub(rf"\b{re.escape(src)}\b", dst, out)
        else:
            out = out.replace(src, dst)
    return re.sub(r"\s+", " ", out).strip()


def probe_duration_sec(media_path: Path) -> float:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(res.stdout.strip())


def _generate_silence_wav(out_wav: Path, duration_sec: float, sample_rate: int = 48000) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r={sample_rate}:cl=mono",
            "-t",
            f"{duration_sec:.3f}",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )


def _pad_and_convert_to_wav(
    raw_audio: Path,
    out_wav: Path,
    pad_start: float,
    pad_end: float,
    sample_rate: int = 48000,
) -> None:
    pad_start_ms = int(round(pad_start * 1000))
    filter_expr = f"adelay={pad_start_ms}|{pad_start_ms},apad=pad_dur={pad_end:.3f}"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(raw_audio),
            "-af",
            filter_expr,
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )


async def _edge_tts_save(text: str, voice: str, rate: str, pitch: str, out_mp3: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(out_mp3))


def _resolve_vieneu_voice(voice_override: str | None, tts_cfg: dict[str, Any]) -> str:
    default_v = str(tts_cfg.get("vieneu_voice", "Hải Đăng"))
    if not voice_override:
        return default_v
    # Ignore edge-tts voice IDs when running VieNeu
    if voice_override.startswith("vi-VN-"):
        return default_v
    return voice_override


def _load_vieneu_engine(tts_cfg: dict[str, Any]):
    from vieneu import Vieneu

    device = str(tts_cfg.get("vieneu_device", "cuda"))
    mode = str(tts_cfg.get("vieneu_mode", "v3turbo"))
    # Prefer local HuggingFace cache cleanly when offline
    if tts_cfg.get("vieneu_offline", False):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
    return Vieneu(mode=mode, device=device)


def synthesize_beats_audio(
    beats: list[Beat],
    audio_dir: Path,
    cfg: dict[str, Any],
    glossary: dict[str, str],
    voice_override: str | None = None,
    provider_override: str | None = None,
) -> dict[str, tuple[Path, float, bool]]:
    """Synthesize all beats cleanly with caching and shared GPU batching for VieNeu."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    tts_cfg = cfg.get("tts", {})
    video_cfg = cfg.get("video", {})

    provider = provider_override or tts_cfg.get("provider", "vieneu")
    pad_start = float(tts_cfg.get("pad_start_sec", 0.35))
    pad_end = float(tts_cfg.get("pad_end_sec", 0.55))
    sample_rate = int(video_cfg.get("audio_sample_rate", 48000))

    results: dict[str, tuple[Path, float, bool]] = {}

    if provider == "vieneu":
        voice = _resolve_vieneu_voice(voice_override, tts_cfg)
        math_mode = bool(tts_cfg.get("vieneu_math_mode", True))
        ref_audio = tts_cfg.get("vieneu_ref_audio") or None
        temperature = float(tts_cfg.get("vieneu_temperature", 0.72))
        device = str(tts_cfg.get("vieneu_device", "cuda"))
        mode = str(tts_cfg.get("vieneu_mode", "v3turbo"))
        batch_size = int(tts_cfg.get("vieneu_batch_size", 4))

        pending: list[tuple[Beat, str, Path]] = []
        for beat in beats:
            raw_text = (beat.tts_text or beat.narration).strip()
            spoken = normalize_for_tts(raw_text, glossary, bilingual_native=True)
            cache_key = hashlib.sha256(
                f"vieneu|{mode}|{voice}|{ref_audio}|{int(math_mode)}|{temperature}|{pad_start}|{pad_end}|{spoken}".encode(
                    "utf-8"
                )
            ).hexdigest()[:14]
            out_wav = audio_dir / f"{beat.id}_{cache_key}.wav"
            if out_wav.exists() and out_wav.stat().st_size > 1000:
                results[beat.id] = (out_wav, probe_duration_sec(out_wav), True)
            else:
                pending.append((beat, spoken, out_wav))

        if pending:
            # Make sure HF cache works seamlessly even in sandboxed/offline runs
            try:
                engine = _load_vieneu_engine(tts_cfg)
            except Exception:
                os.environ["HF_HUB_OFFLINE"] = "1"
                from vieneu import Vieneu

                engine = Vieneu(mode=mode, device=device)
            try:
                texts = [t for _, t, _ in pending]
                infer_kwargs: dict[str, Any] = {
                    "math_mode": math_mode,
                    "temperature": temperature,
                    "batch_size": batch_size,
                    "apply_watermark": False,
                }
                if ref_audio:
                    infer_kwargs["ref_audio"] = str(ref_audio)
                else:
                    infer_kwargs["voice"] = voice
                wav_arrays = engine.infer_batch(texts, **infer_kwargs)
                for (beat, _, out_wav), audio_arr in zip(pending, wav_arrays):
                    tmp_wav = out_wav.with_suffix(".raw.wav")
                    engine.save(audio_arr, str(tmp_wav))
                    _pad_and_convert_to_wav(tmp_wav, out_wav, pad_start, pad_end, sample_rate)
                    tmp_wav.unlink(missing_ok=True)
                    results[beat.id] = (out_wav, probe_duration_sec(out_wav), False)
            finally:
                engine.close()
        return results

    # Fallback single-beat providers: edge_tts | silent
    for beat in beats:
        wav, dur, cached = synthesize_beat_audio(
            beat=beat,
            audio_dir=audio_dir,
            cfg=cfg,
            glossary=glossary,
            voice_override=voice_override,
            provider_override=provider,
        )
        results[beat.id] = (wav, dur, cached)
    return results


def synthesize_beat_audio(
    beat: Beat,
    audio_dir: Path,
    cfg: dict[str, Any],
    glossary: dict[str, str],
    voice_override: str | None = None,
    provider_override: str | None = None,
) -> tuple[Path, float, bool]:
    """Generate cached padded WAV for a single beat."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    tts_cfg = cfg.get("tts", {})
    video_cfg = cfg.get("video", {})

    provider = provider_override or tts_cfg.get("provider", "vieneu")
    if provider == "vieneu":
        res = synthesize_beats_audio(
            [beat], audio_dir, cfg, glossary, voice_override=voice_override, provider_override="vieneu"
        )
        return res[beat.id]

    voice = voice_override or tts_cfg.get("voice", "vi-VN-NamMinhNeural")
    rate = tts_cfg.get("rate", "+0%")
    pitch = tts_cfg.get("pitch", "+0Hz")
    pad_start = float(tts_cfg.get("pad_start_sec", 0.35))
    pad_end = float(tts_cfg.get("pad_end_sec", 0.55))
    sample_rate = int(video_cfg.get("audio_sample_rate", 48000))

    raw_text = (beat.tts_text or beat.narration).strip()
    spoken = normalize_for_tts(raw_text, glossary, bilingual_native=False)

    cache_key = hashlib.sha256(
        f"{provider}|{voice}|{rate}|{pitch}|{pad_start}|{pad_end}|{spoken}".encode("utf-8")
    ).hexdigest()[:14]
    out_wav = audio_dir / f"{beat.id}_{cache_key}.wav"
    if out_wav.exists() and out_wav.stat().st_size > 1000:
        return out_wav, probe_duration_sec(out_wav), True

    if provider == "silent":
        est_words = max(8, len(spoken.split()))
        est_dur = max(beat.min_duration_sec, est_words / 2.7 + pad_start + pad_end)
        _generate_silence_wav(out_wav, est_dur, sample_rate)
        return out_wav, probe_duration_sec(out_wav), False

    if provider == "edge_tts":
        tmp_mp3 = audio_dir / f"{beat.id}_{cache_key}.mp3"
        last_err: Exception | None = None
        for _ in range(3):
            try:
                asyncio.run(_edge_tts_save(spoken, voice, rate, pitch, tmp_mp3))
                if tmp_mp3.exists() and tmp_mp3.stat().st_size > 500:
                    _pad_and_convert_to_wav(tmp_mp3, out_wav, pad_start, pad_end, sample_rate)
                    tmp_mp3.unlink(missing_ok=True)
                    return out_wav, probe_duration_sec(out_wav), False
            except Exception as exc:
                last_err = exc
        tmp_mp3.unlink(missing_ok=True)
        raise RuntimeError(f"edge_tts failed for beat {beat.id}: {last_err}")

    raise ValueError(f"Unknown TTS provider: {provider}")
