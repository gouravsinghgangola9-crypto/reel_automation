"""Parse JSON, Markdown, or plain-text full scripts into a canonical Script."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .config import DEFAULT_VOICE, slugify
from .models import VALID_VISUALS, Scene, Script

_STAT_RE = re.compile(r"\b(\d+(?:\.\d+)?%|\d+[xX]|\$\d+[kKmMbB]?|\d{2,}\+?)\b")
_CODE_HINT_RE = re.compile(r"(`[^`]+`|def |import |const |npm |uv |pip |curl |git |python |claude )")


def _infer_visual(text: str, index: int, total: int) -> tuple[str, str, dict[str, Any]]:
    """Heuristically pick an attractive visual template for plain-text lines."""
    if index == 0:
        return "title_card", "WATCH THIS", {"badge": "REEL"}
    if index == total - 1:
        return "logo_splash", "FOLLOW FOR MORE", {}
    code_match = _CODE_HINT_RE.search(text)
    if code_match:
        snippet = text.replace("`", "")
        return "code_card", "IN PRACTICE", {"code": snippet}
    stat_match = _STAT_RE.search(text)
    if stat_match:
        stat_val = stat_match.group(1)
        return "stat_card", "KEY NUMBER", {"stat": stat_val, "label": text}
    return "text_card", f"STEP {index}", {}


def _split_plain_text_into_chunks(text: str) -> list[str]:
    """Split raw prose into short, high-retention Reel lines."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", text.strip()) if b.strip()]
    chunks: list[str] = []
    if len(blocks) >= 2:
        for block in blocks:
            lines = [ln.strip(" -*\t") for ln in block.splitlines() if ln.strip()]
            chunks.extend(lines)
    else:
        # Single block: split on sentence boundaries
        sentences = [
            s.strip()
            for s in re.split(r"(?<=[.!?])\s+", text.strip())
            if s.strip()
        ]
        chunks = sentences if len(sentences) >= 2 else [text.strip()]

    # Merge tiny orphan fragments (<3 words) or split overly long chunks (>22 words)
    normalized: list[str] = []
    for chunk in chunks:
        words = chunk.split()
        if len(words) <= 22:
            normalized.append(chunk)
        else:
            sub = [s.strip() for s in re.split(r"(?<=[,;:])\s+", chunk) if s.strip()]
            if len(sub) > 1:
                normalized.extend(sub)
            else:
                mid = len(words) // 2
                normalized.append(" ".join(words[:mid]))
                normalized.append(" ".join(words[mid:]))
    return [c for c in normalized if c]


def parse_markdown_script(raw: str, fallback_title: str = "Custom Reel") -> Script:
    """Parse structured Markdown or frontmatter + HOOK/SCENE/CTA syntax."""
    text = raw.strip()
    meta: dict[str, str] = {}

    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            fm_lines = parts[1].strip().splitlines()
            for line in fm_lines:
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip().strip('"').strip("'")
            text = parts[2].strip()

    title = meta.get("title") or fallback_title
    voice = meta.get("voice") or DEFAULT_VOICE
    music = meta.get("music") or None

    # Detect explicit HOOK: / SCENE ...: / CTA: blocks
    has_markers = bool(re.search(r"^(HOOK|SCENE|CTA)\b", text, flags=re.MULTILINE | re.IGNORECASE))
    if not has_markers:
        return parse_plain_text_script(
            text,
            title=title,
            voice=voice,
            music=music,
        )

    scenes: list[Scene] = []
    hook_text = ""
    cta_text = ""

    current_header: dict[str, Any] | None = None
    current_lines: list[str] = []

    def flush_block() -> None:
        nonlocal hook_text, cta_text
        if current_header is None:
            return
        body = " ".join(ln.strip() for ln in current_lines if ln.strip()).strip()
        if not body:
            return
        kind = current_header["kind"]
        if kind == "HOOK":
            hook_text = body
            scenes.append(
                Scene(
                    text=body,
                    visual=current_header.get("visual") or "title_card",
                    headline=current_header.get("headline") or title,
                    duration=current_header.get("duration") or 0.0,
                    data=current_header.get("data") or {"badge": "HOOK"},
                )
            )
        elif kind == "CTA":
            cta_text = body
            scenes.append(
                Scene(
                    text=body,
                    visual=current_header.get("visual") or "logo_splash",
                    headline=current_header.get("headline") or "NEXT STEP",
                    duration=current_header.get("duration") or 0.0,
                    data=current_header.get("data") or {},
                )
            )
        else:
            scenes.append(
                Scene(
                    text=body,
                    visual=current_header.get("visual") or "text_card",
                    headline=current_header.get("headline") or f"SCENE {len(scenes) + 1}",
                    duration=current_header.get("duration") or 0.0,
                    data=current_header.get("data") or {},
                )
            )

    marker_re = re.compile(
        r"^(HOOK|SCENE|CTA)\s*(?:\[(.*?)\])?\s*:?\s*(.*)$", re.IGNORECASE
    )

    for line in text.splitlines():
        m = marker_re.match(line.strip())
        if m:
            flush_block()
            kind = m.group(1).upper()
            opts_str = m.group(2) or ""
            inline_text = (m.group(3) or "").strip()
            header_info: dict[str, Any] = {"kind": kind, "data": {}}
            if opts_str:
                for token in [t.strip() for t in opts_str.split("|") if t.strip()]:
                    if re.fullmatch(r"\d+(?:\.\d+)?s", token, re.IGNORECASE):
                        header_info["duration"] = float(token[:-1])
                    elif token in VALID_VISUALS:
                        header_info["visual"] = token
                    elif "=" in token:
                        k, v = token.split("=", 1)
                        k = k.strip().lower()
                        v = v.strip()
                        if k == "headline":
                            header_info["headline"] = v
                        elif k == "visual" and v in VALID_VISUALS:
                            header_info["visual"] = v
                        else:
                            header_info["data"][k] = v
                    elif "headline" not in header_info:
                        header_info["headline"] = token
            current_header = header_info
            current_lines = [inline_text] if inline_text else []
        else:
            if current_header is None and line.strip():
                current_header = {"kind": "SCENE", "data": {}}
            current_lines.append(line)

    flush_block()

    return Script(
        id=slugify(meta.get("id") or title),
        title=title,
        scenes=scenes,
        topic=meta.get("topic") or title,
        angle="custom",
        angle_label="Full Script",
        hook=hook_text or (scenes[0].text if scenes else ""),
        cta=cta_text or (scenes[-1].text if scenes else ""),
        voice=voice,
        music=music,
        status="approved",
    )


def parse_plain_text_script(
    raw: str,
    title: str = "",
    voice: str = DEFAULT_VOICE,
    music: str | None = None,
) -> Script:
    """Turn raw multi-line or paragraph script text into structured Scenes."""
    chunks = _split_plain_text_into_chunks(raw)
    if not title:
        first = chunks[0] if chunks else "Custom Reel"
        words = first.split()[:6]
        title = " ".join(words).rstrip(".,!?:;") or "Custom Reel"

    scenes: list[Scene] = []
    total = len(chunks)
    for idx, chunk in enumerate(chunks):
        visual, headline, data = _infer_visual(chunk, idx, total)
        scenes.append(Scene(text=chunk, visual=visual, headline=headline, data=data))

    return Script(
        id=slugify(title),
        title=title,
        scenes=scenes,
        topic=title,
        angle="custom",
        angle_label="Full Script",
        hook=scenes[0].text if scenes else "",
        cta=scenes[-1].text if scenes else "",
        voice=voice,
        music=music,
        status="approved",
    )


def parse_script_input(
    raw_or_path: str | Path,
    title: str | None = None,
    voice: str = DEFAULT_VOICE,
    music: str | None = None,
) -> Script:
    """Accept a path (.json/.md/.txt) OR raw script text (JSON/Markdown/plain text)."""
    source_name = ""
    if isinstance(raw_or_path, Path) or (
        isinstance(raw_or_path, str)
        and "\n" not in raw_or_path
        and len(raw_or_path) < 300
        and Path(raw_or_path).exists()
    ):
        p = Path(raw_or_path)
        source_name = p.stem.replace("_", " ").replace("-", " ").title()
        content = p.read_text(encoding="utf-8")
    else:
        content = str(raw_or_path)

    stripped = content.strip()
    if not stripped:
        raise ValueError("Script input is empty.")

    effective_title = title or source_name or ""

    # 1. JSON script
    if stripped.startswith("{"):
        data = json.loads(stripped)
        if effective_title and not data.get("title"):
            data["title"] = effective_title
        if voice and not data.get("voice"):
            data["voice"] = voice
        if music and not data.get("music"):
            data["music"] = music
        data.setdefault("status", "approved")
        return Script.from_dict(data)

    # 2. Markdown / structured markers / plain text
    return parse_markdown_script(
        stripped,
        fallback_title=effective_title or "Custom Reel",
    )
