"""FFmpeg helpers for audio normalization and streaming RGB frames -> Instagram-ready MP4."""

from __future__ import annotations

import subprocess
import wave
from pathlib import Path

from .config import FPS, HEIGHT, WIDTH, get_ffmpeg_exe


def audio_to_wav(src: Path, dst: Path, sample_rate: int = 44100) -> float:
    """Convert any audio file to 44.1kHz stereo 16-bit PCM WAV and return exact duration in seconds."""
    ffmpeg = get_ffmpeg_exe()
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(src),
        "-ar",
        str(sample_rate),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not dst.exists():
        raise RuntimeError(f"FFmpeg audio conversion failed: {proc.stderr[-500:]}")
    return wav_duration(dst)


def wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return frames / float(rate) if rate > 0 else 0.0


def write_silence_wav(dst: Path, duration_sec: float, sample_rate: int = 44100) -> None:
    """Write a silent stereo 16-bit PCM WAV file of the exact requested duration."""
    n_frames = max(1, int(round(duration_sec * sample_rate)))
    silence_block = b"\x00\x00\x00\x00" * 4096
    with wave.open(str(dst), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        remaining = n_frames
        while remaining > 0:
            chunk = min(remaining, 4096)
            if chunk == 4096:
                wf.writeframesraw(silence_block)
            else:
                wf.writeframesraw(b"\x00\x00\x00\x00" * chunk)
            remaining -= chunk


def concat_and_pad_wavs(
    segments: list[tuple[Path, float]],
    out_wav: Path,
    sample_rate: int = 44100,
) -> float:
    """Concatenate per-scene WAVs, padding each segment cleanly to its target scene duration."""
    total_frames = 0
    with wave.open(str(out_wav), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(sample_rate)

        for seg_path, target_sec in segments:
            target_frames = max(1, int(round(target_sec * sample_rate)))
            written = 0
            if seg_path.exists():
                with wave.open(str(seg_path), "rb") as inp:
                    # Copy PCM frames up to target_frames
                    raw = inp.readframes(target_frames)
                    written = len(raw) // 4
                    out.writeframesraw(raw)
            pad = max(0, target_frames - written)
            if pad > 0:
                out.writeframesraw(b"\x00\x00\x00\x00" * pad)
            total_frames += max(written, target_frames)

    return total_frames / float(sample_rate)


def open_ffmpeg_encoder(
    output_mp4: Path,
    voice_wav: Path,
    duration_sec: float,
    music_path: Path | None = None,
) -> subprocess.Popen[bytes]:
    """Launch FFmpeg reading raw 1080x1920 RGB24 frames on stdin and writing H.264/AAC MP4."""
    ffmpeg = get_ffmpeg_exe()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    cmd: list[str] = [
        ffmpeg,
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "pipe:0",
        "-i",
        str(voice_wav),
    ]

    if music_path and music_path.exists():
        cmd.extend(["-stream_loop", "-1", "-i", str(music_path)])
        cmd.extend(
            [
                "-filter_complex",
                "[1:a]volume=1.0[v];[2:a]volume=0.14[m];[v][m]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                "-map",
                "0:v:0",
                "-map",
                "[aout]",
            ]
        )
    else:
        cmd.extend(["-map", "0:v:0", "-map", "1:a:0"])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            f"{duration_sec:.3f}",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )

    return subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
