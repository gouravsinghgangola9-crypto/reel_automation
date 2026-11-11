"""Free neural TTS (edge-tts) + word-boundary timing extraction with offline fallbacks."""

from __future__ import annotations

import asyncio
import inspect
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import DEFAULT_VOICE
from .encoder import audio_to_wav, concat_and_pad_wavs, write_silence_wav
from .models import Scene


@dataclass
class WordTiming:
    word: str
    start_sec: float
    end_sec: float
    scene_idx: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "word": self.word,
            "start_sec": round(self.start_sec, 3),
            "end_sec": round(self.end_sec, 3),
            "scene_idx": self.scene_idx,
        }


@dataclass
class SceneTiming:
    scene_idx: int
    start_sec: float
    end_sec: float
    duration_sec: float
    audio_sec: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_idx": self.scene_idx,
            "start_sec": round(self.start_sec, 3),
            "end_sec": round(self.end_sec, 3),
            "duration_sec": round(self.duration_sec, 3),
            "audio_sec": round(self.audio_sec, 3),
        }


@dataclass
class SynthesizedAudio:
    master_wav: Path
    total_duration_sec: float
    scene_timings: list[SceneTiming]
    word_timings: list[WordTiming]
    provider: str


def _estimate_word_timings(
    text: str, start_offset: float, audio_duration: float, scene_idx: int
) -> list[WordTiming]:
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    # Weight slightly by character length so longer words hold highlight longer
    weights = [max(2, len(w)) for w in words]
    total_w = float(sum(weights))
    usable_dur = max(0.4, audio_duration - 0.1)
    cursor = start_offset + 0.05
    out: list[WordTiming] = []
    for word, wt in zip(words, weights):
        span = usable_dur * (wt / total_w)
        out.append(
            WordTiming(
                word=word,
                start_sec=cursor,
                end_sec=cursor + span,
                scene_idx=scene_idx,
            )
        )
        cursor += span
    return out


async def _synth_scene_edge_tts(
    text: str, voice: str, mp3_out: Path
) -> list[tuple[str, float, float]]:
    import edge_tts

    sig = inspect.signature(edge_tts.Communicate.__init__)
    kwargs: dict[str, Any] = {}
    if "boundary" in sig.parameters:
        kwargs["boundary"] = "WordBoundary"

    comm = edge_tts.Communicate(text, voice, **kwargs)
    words: list[tuple[str, float, float]] = []
    audio_bytes = bytearray()

    async for chunk in comm.stream():
        ctype = chunk.get("type")
        if ctype == "audio":
            audio_bytes.extend(chunk["data"])
        elif ctype == "WordBoundary":
            offset_sec = float(chunk.get("offset", 0)) / 10_000_000.0
            dur_sec = float(chunk.get("duration", 0)) / 10_000_000.0
            w_text = str(chunk.get("text", "")).strip()
            if w_text:
                words.append((w_text, offset_sec, offset_sec + max(0.12, dur_sec)))

    if not audio_bytes:
        raise RuntimeError("edge-tts returned empty audio stream.")
    mp3_out.write_bytes(bytes(audio_bytes))
    return words


def _synth_scene_espeak(text: str, wav_out: Path) -> float | None:
    espeak = shutil.which("espeak-ng") or shutil.which("espeak")
    if not espeak:
        return None
    proc = subprocess.run(
        [espeak, "-s", "160", "-w", str(wav_out), text],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not wav_out.exists():
        return None
    # Normalize to 44.1kHz stereo
    norm_wav = wav_out.with_suffix(".norm.wav")
    dur = audio_to_wav(wav_out, norm_wav)
    norm_wav.replace(wav_out)
    return dur


def synthesize_narration(
    scenes: list[Scene],
    work_dir: Path,
    voice: str = DEFAULT_VOICE,
) -> SynthesizedAudio:
    """Synthesize voiceover for every scene and compute exact synchronized timings."""
    work_dir.mkdir(parents=True, exist_ok=True)

    segments: list[tuple[Path, float]] = []
    scene_timings: list[SceneTiming] = []
    all_words: list[WordTiming] = []

    cursor_sec = 0.0
    used_providers: set[str] = set()

    for idx, scene in enumerate(scenes):
        raw_mp3 = work_dir / f"scene_{idx:02d}.mp3"
        seg_wav = work_dir / f"scene_{idx:02d}.wav"

        raw_words: list[tuple[str, float, float]] = []
        audio_sec = 0.0
        provider = "edge-tts"

        try:
            raw_words = asyncio.run(_synth_scene_edge_tts(scene.text, voice, raw_mp3))
            audio_sec = audio_to_wav(raw_mp3, seg_wav)
            used_providers.add("edge-tts")
        except Exception:
            # Offline fallback 1: espeak-ng if installed
            espeak_dur = _synth_scene_espeak(scene.text, seg_wav)
            if espeak_dur and espeak_dur > 0:
                audio_sec = espeak_dur
                provider = "espeak-ng"
                used_providers.add("espeak-ng")
            else:
                # Offline fallback 2: clean silent pacing track
                word_count = max(1, len(scene.text.split()))
                audio_sec = max(2.2, word_count / 2.6 + 0.3)
                write_silence_wav(seg_wav, audio_sec)
                provider = "silent-fallback"
                used_providers.add("silent-fallback")

        # Give each scene breathing room after narration finishes
        target_dur = max(2.2, scene.duration, audio_sec + 0.35)
        segments.append((seg_wav, target_dur))

        scene_timings.append(
            SceneTiming(
                scene_idx=idx,
                start_sec=cursor_sec,
                end_sec=cursor_sec + target_dur,
                duration_sec=target_dur,
                audio_sec=audio_sec,
            )
        )

        if raw_words:
            for w_text, w_start, w_end in raw_words:
                all_words.append(
                    WordTiming(
                        word=w_text,
                        start_sec=cursor_sec + w_start,
                        end_sec=cursor_sec + w_end,
                        scene_idx=idx,
                    )
                )
        else:
            all_words.extend(
                _estimate_word_timings(scene.text, cursor_sec, audio_sec, idx)
            )

        cursor_sec += target_dur

    master_wav = work_dir / "voice_master.wav"
    total_duration = concat_and_pad_wavs(segments, master_wav)

    provider_summary = ", ".join(sorted(used_providers)) or "edge-tts"
    return SynthesizedAudio(
        master_wav=master_wav,
        total_duration_sec=total_duration,
        scene_timings=scene_timings,
        word_timings=all_words,
        provider=provider_summary,
    )
