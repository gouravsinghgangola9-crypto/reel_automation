"""Configuration, paths, theme palette, and font/binary discovery."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT_DIR / "scripts"
BATCHES_DIR = SCRIPTS_DIR / "batches"
OUTPUT_DIR = ROOT_DIR / "output"
ASSETS_DIR = ROOT_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
MUSIC_DIR = ASSETS_DIR / "music"
CACHE_DIR = ROOT_DIR / ".cache"
LOGO_SVG_PATH = ROOT_DIR / "claude.svg"

# Instagram Reels 9:16 specification
WIDTH = 1080
HEIGHT = 1920
FPS = 30
SAFE_MARGIN_X = 88
SAFE_TOP = 160
SAFE_BOTTOM = 280

# Brand theme palette (matches claude.svg)
BG_DARK = (18, 17, 16)         # #121110
BG_MID = (27, 25, 23)          # #1B1917
BG_CARD = (45, 43, 40)         # #2D2B28
BORDER_SUBTLE = (72, 67, 62)   # #48433E
CORAL = (217, 119, 87)         # #D97757
CORAL_LIGHT = (244, 162, 132)  # #F4A284
CORAL_DARK = (197, 99, 67)     # #C56343
CREAM = (245, 237, 228)        # #F5EDE4
MUTED = (163, 158, 152)        # #A39E98
CODE_GREEN = (152, 195, 121)   # #98C379
CODE_BLUE = (97, 175, 239)     # #61AFEF

DEFAULT_VOICE = os.environ.get("REELFORGE_VOICE", "en-US-AndrewNeural")

AVAILABLE_VOICES = [
    ("en-US-AndrewNeural", "Andrew (US Male, Warm & Clear)"),
    ("en-US-AriaNeural", "Aria (US Female, Crisp & Natural)"),
    ("en-US-GuyNeural", "Guy (US Male, Energetic)"),
    ("en-US-EmmaNeural", "Emma (US Female, Modern)"),
    ("en-GB-RyanNeural", "Ryan (UK Male, Tech)"),
    ("en-IN-PrabhatNeural", "Prabhat (IN Male, Clear)"),
    ("en-IN-NeerjaNeural", "Neerja (IN Female, Clear)"),
]


def ensure_dirs() -> None:
    for d in (SCRIPTS_DIR, BATCHES_DIR, OUTPUT_DIR, ASSETS_DIR, FONTS_DIR, MUSIC_DIR, CACHE_DIR):
        d.mkdir(parents=True, exist_ok=True)


def slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    if not slug:
        slug = "reel"
    return slug[:max_len].strip("-") or "reel"


def get_ffmpeg_exe() -> str:
    """Return path to system ffmpeg or bundled imageio-ffmpeg binary."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "FFmpeg not found. Run `bash setup.sh` or install ffmpeg/imageio-ffmpeg."
        ) from exc


def find_font(kind: str = "bold") -> str | None:
    """Locate a reliable TTF font for sans/bold/mono text."""
    candidates_map = {
        "bold": [
            FONTS_DIR / "Inter-Bold.ttf",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
            Path("/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"),
        ],
        "regular": [
            FONTS_DIR / "Inter-Regular.ttf",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/freefont/FreeSans.ttf"),
        ],
        "mono": [
            FONTS_DIR / "JetBrainsMono-Regular.ttf",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"),
            Path("/usr/share/fonts/truetype/ubuntu/UbuntuMono-R.ttf"),
            Path("/usr/share/fonts/truetype/freefont/FreeMono.ttf"),
        ],
    }
    for path in candidates_map.get(kind, candidates_map["regular"]):
        if path.exists() and path.stat().st_size > 1000:
            return str(path)
    # Last resort: scan /usr/share/fonts
    fonts_root = Path("/usr/share/fonts")
    if fonts_root.exists():
        for ttf in fonts_root.rglob("*.ttf"):
            if kind == "mono" and "mono" in ttf.name.lower():
                return str(ttf)
            if kind == "bold" and ("bold" in ttf.name.lower() or "-b." in ttf.name.lower()):
                return str(ttf)
        for ttf in fonts_root.rglob("*.ttf"):
            return str(ttf)
    return None
