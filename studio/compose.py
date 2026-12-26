"""FFmpeg composer: mux beat audio+video, normalize loudness, concat, SRT & chapters."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from .config import resolve_video_encoder
from .schema import Beat, BeatArtifact
from .tts import probe_duration_sec


def _fmt_srt_time(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_chapter_time(seconds: float) -> str:
    total_s = max(0, int(seconds))
    m, s = divmod(total_s, 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _split_subtitle_chunks(text: str, max_chars: int = 68) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    # Prefer splitting at sentence punctuation first
    chunks: list[str] = []
    cur = ""
    for word in text.split():
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= max_chars:
            cur += " " + word
            if cur.endswith((".", "!", "?", ";")) and len(cur) >= max_chars * 0.45:
                chunks.append(cur)
                cur = ""
        else:
            chunks.append(cur)
            cur = word
    if cur:
        chunks.append(cur)
    return chunks


def write_subtitles_and_chapters(
    beats: list[Beat],
    artifacts: list[BeatArtifact],
    output_dir: Path,
    cfg: dict[str, Any],
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    max_chars = int(cfg.get("video", {}).get("subtitle_max_chars", 68))
    pad_start = float(cfg.get("tts", {}).get("pad_start_sec", 0.35))
    pad_end = float(cfg.get("tts", {}).get("pad_end_sec", 0.55))

    srt_lines: list[str] = []
    chapter_lines: list[str] = []
    cursor = 0.0
    sub_idx = 1

    for beat, art in zip(beats, artifacts):
        chapter_lines.append(f"{_fmt_chapter_time(cursor)} {beat.title}")
        dur = art.audio_duration_sec
        usable_start = cursor + min(pad_start, dur * 0.15)
        usable_dur = max(0.8, dur - pad_start - pad_end)
        chunks = _split_subtitle_chunks(beat.narration, max_chars=max_chars)
        total_chars = max(1, sum(len(c) for c in chunks))
        t = usable_start
        for ch in chunks:
            seg = usable_dur * (len(ch) / total_chars)
            srt_lines.append(f"{sub_idx}\n{_fmt_srt_time(t)} --> {_fmt_srt_time(t + seg)}\n{ch}\n")
            t += seg
            sub_idx += 1
        cursor += dur

    srt_path = output_dir / "subtitles.srt"
    chap_path = output_dir / "chapters.txt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    chap_path.write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")
    return srt_path, chap_path


def compose_final_video(
    beats: list[Beat],
    artifacts: list[BeatArtifact],
    build_dir: Path,
    output_dir: Path,
    cfg: dict[str, Any],
    output_name: str = "final_video.mp4",
) -> tuple[Path, Path, Path, float]:
    output_dir.mkdir(parents=True, exist_ok=True)
    mux_dir = build_dir / "muxed"
    mux_dir.mkdir(parents=True, exist_ok=True)

    encoder = resolve_video_encoder(cfg)
    target_lufs = float(cfg.get("video", {}).get("target_lufs", -16.0))
    sample_rate = int(cfg.get("video", {}).get("audio_sample_rate", 48000))

    muxed_paths: list[Path] = []
    expected_total = 0.0

    for art in artifacts:
        assert art.video_path and art.audio_path
        mux_mp4 = mux_dir / f"{art.beat_id}_{art.cache_hash}.mp4"
        expected_total += art.audio_duration_sec

        enc_args = (
            ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "22"]
            if encoder == "h264_nvenc"
            else ["-c:v", "libx264", "-preset", "fast", "-crf", "20"]
        )
        # Re-encode each beat cleanly so concat demuxer is frame/timebase exact
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                art.video_path,
                "-i",
                art.audio_path,
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                *enc_args,
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                str(sample_rate),
                "-shortest",
                str(mux_mp4),
            ],
            check=True,
        )
        muxed_paths.append(mux_mp4)

    concat_list = mux_dir / "concat_list.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in muxed_paths) + "\n",
        encoding="utf-8",
    )

    final_mp4 = output_dir / output_name
    raw_concat = mux_dir / "raw_concat.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(raw_concat),
        ],
        check=True,
    )

    # Optional podcast-style voice polish + loudness normalization across the full lecture
    voice_polish = bool(cfg.get("video", {}).get("voice_polish", True))
    af_chain = (
        f"highpass=f=80,acompressor=threshold=-20dB:ratio=2.5:attack=15:release=180,"
        f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11"
        if voice_polish
        else f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(raw_concat),
            "-c:v",
            "copy",
            "-af",
            af_chain,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            str(sample_rate),
            "-movflags",
            "+faststart",
            str(final_mp4),
        ],
        check=True,
    )

    srt_path, chap_path = write_subtitles_and_chapters(beats, artifacts, output_dir, cfg)
    actual_dur = probe_duration_sec(final_mp4)
    return final_mp4, srt_path, chap_path, actual_dur
