"""End-to-end ReelForge pipeline orchestrator."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import CACHE_DIR, MUSIC_DIR, OUTPUT_DIR, ensure_dirs
from .encoder import open_ffmpeg_encoder
from .models import Script, save_script
from .renderer import ReelRenderer
from .tts import synthesize_narration

ProgressCallback = Callable[[str, int, str], None]


@dataclass
class RenderResult:
    script: Script
    output_mp4: Path
    duration_sec: float
    total_frames: int
    tts_provider: str
    script_path: Path


def _resolve_music(music_name: str | None) -> Path | None:
    if not music_name:
        return None
    p = Path(music_name)
    if p.exists():
        return p
    candidate = MUSIC_DIR / music_name
    if candidate.exists():
        return candidate
    return None


def render_script(
    script: Script,
    script_path: Path | None = None,
    output_name: str | None = None,
    on_progress: ProgressCallback | None = None,
) -> RenderResult:
    """Execute TTS -> word timings -> frame stream -> H.264/AAC MP4."""
    ensure_dirs()

    def report(step: str, pct: int, message: str) -> None:
        if on_progress:
            on_progress(step, pct, message)

    work_dir = CACHE_DIR / f"render_{script.id}"
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    out_stem = output_name or script.id
    output_mp4 = OUTPUT_DIR / f"{out_stem}.mp4"

    report("tts", 5, f"Generating voiceover ({script.voice})...")
    audio = synthesize_narration(script.scenes, work_dir, voice=script.voice)

    # Save debug timing manifest alongside cache
    timings_path = work_dir / "timings.json"
    timings_path.write_text(
        json.dumps(
            {
                "provider": audio.provider,
                "total_duration_sec": round(audio.total_duration_sec, 3),
                "scenes": [s.to_dict() for s in audio.scene_timings],
                "words": [w.to_dict() for w in audio.word_timings],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    report("rendering", 25, "Initializing 1080x1920 frame renderer & launching FFmpeg...")
    music_path = _resolve_music(script.music)
    proc = open_ffmpeg_encoder(
        output_mp4=output_mp4,
        voice_wav=audio.master_wav,
        duration_sec=audio.total_duration_sec,
        music_path=music_path,
    )

    assert proc.stdin is not None
    renderer = ReelRenderer(script)

    def handle_frame_pct(pct: int) -> None:
        # Map 0..100 frame rendering into 25..95 overall progress
        overall = 25 + int(pct * 0.70)
        report("rendering", overall, f"Rendering frames: {pct}%")

    try:
        total_frames = renderer.stream_frames(
            scene_timings=audio.scene_timings,
            word_timings=audio.word_timings,
            total_duration=audio.total_duration_sec,
            write_frame=proc.stdin.write,
            on_progress=handle_frame_pct,
        )
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass

    report("encoding", 96, "Finalizing MP4 container...")
    stderr_bytes = proc.stderr.read() if proc.stderr else b""
    ret = proc.wait()
    if ret != 0 or not output_mp4.exists():
        err_tail = stderr_bytes.decode("utf-8", errors="replace")[-800:]
        raise RuntimeError(f"FFmpeg encode failed (code {ret}): {err_tail}")

    script.status = "rendered"
    script.output_file = output_mp4.name
    saved_path = save_script(script, script_path)

    report("done", 100, f"Reel ready: {output_mp4.name}")
    return RenderResult(
        script=script,
        output_mp4=output_mp4,
        duration_sec=round(audio.total_duration_sec, 2),
        total_frames=total_frames,
        tts_provider=audio.provider,
        script_path=saved_path,
    )
