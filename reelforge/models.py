"""Data models and JSON persistence helpers for ReelForge."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import BATCHES_DIR, DEFAULT_VOICE, SCRIPTS_DIR, ensure_dirs, slugify

VALID_VISUALS = ("logo_splash", "title_card", "stat_card", "code_card", "text_card")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Scene:
    text: str
    visual: str = "text_card"
    headline: str = ""
    duration: float = 0.0
    data: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.text = str(self.text).strip()
        if self.visual not in VALID_VISUALS:
            self.visual = "text_card"
        self.headline = str(self.headline).strip()
        try:
            self.duration = float(self.duration or 0.0)
        except (TypeError, ValueError):
            self.duration = 0.0
        if not isinstance(self.data, dict):
            self.data = {}

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Scene":
        return cls(
            text=raw.get("text", ""),
            visual=raw.get("visual", "text_card"),
            headline=raw.get("headline", ""),
            duration=raw.get("duration", 0.0),
            data=raw.get("data") or {},
        )


@dataclass
class Script:
    id: str
    title: str
    scenes: list[Scene]
    topic: str = ""
    angle: str = "custom"
    angle_label: str = "Custom Script"
    hook: str = ""
    cta: str = ""
    voice: str = DEFAULT_VOICE
    music: str | None = None
    status: str = "pending"  # pending | approved | rendered
    batch_id: str | None = None
    option_index: int | None = None
    output_file: str | None = None
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    def __post_init__(self) -> None:
        self.title = str(self.title or "Untitled Reel").strip()
        self.id = slugify(self.id or self.title)
        self.scenes = [
            s if isinstance(s, Scene) else Scene.from_dict(s)
            for s in self.scenes
            if (s.text if isinstance(s, Scene) else str(s.get("text", "")).strip())
        ]
        if not self.hook and self.scenes:
            self.hook = self.scenes[0].text
        if not self.voice:
            self.voice = DEFAULT_VOICE

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["scenes"] = [s.to_dict() for s in self.scenes]
        return data

    def estimated_duration(self) -> float:
        total = 0.0
        for s in self.scenes:
            words = max(1, len(s.text.split()))
            est = max(2.2, words / 2.6 + 0.4)
            total += max(s.duration, est)
        return round(total, 1)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Script":
        scenes_raw = raw.get("scenes") or []
        return cls(
            id=raw.get("id") or slugify(raw.get("title", "reel")),
            title=raw.get("title", "Untitled Reel"),
            scenes=[Scene.from_dict(s) for s in scenes_raw],
            topic=raw.get("topic", ""),
            angle=raw.get("angle", "custom"),
            angle_label=raw.get("angle_label", "Custom Script"),
            hook=raw.get("hook", ""),
            cta=raw.get("cta", ""),
            voice=raw.get("voice") or DEFAULT_VOICE,
            music=raw.get("music"),
            status=raw.get("status", "pending"),
            batch_id=raw.get("batch_id"),
            option_index=raw.get("option_index"),
            output_file=raw.get("output_file"),
            created_at=raw.get("created_at") or now_iso(),
            updated_at=raw.get("updated_at") or now_iso(),
        )


def save_script(script: Script, path: Path | None = None) -> Path:
    ensure_dirs()
    script.updated_at = now_iso()
    if path is None:
        path = SCRIPTS_DIR / f"{script.id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(script.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_script(path: Path) -> Script:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Script.from_dict(raw)


def save_batch(batch_id: str, topic: str, options: list[Script]) -> Path:
    ensure_dirs()
    batch_dir = BATCHES_DIR / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "batch_id": batch_id,
        "topic": topic,
        "created_at": now_iso(),
        "options": [opt.to_dict() for opt in options],
    }
    meta_path = batch_dir / "batch.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    for idx, opt in enumerate(options, start=1):
        save_script(opt, batch_dir / f"option_{idx}.json")
    return meta_path


def list_all_scripts() -> list[dict[str, Any]]:
    ensure_dirs()
    items: list[dict[str, Any]] = []
    for path in sorted(SCRIPTS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            script = load_script(path)
            d = script.to_dict()
            d["path"] = str(path)
            d["estimated_duration"] = script.estimated_duration()
            items.append(d)
        except Exception:
            continue
    return items


def list_all_batches() -> list[dict[str, Any]]:
    ensure_dirs()
    batches: list[dict[str, Any]] = []
    for meta_path in sorted(
        BATCHES_DIR.glob("*/batch.json"), key=lambda p: p.stat().st_mtime, reverse=True
    ):
        try:
            batches.append(json.loads(meta_path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return batches
