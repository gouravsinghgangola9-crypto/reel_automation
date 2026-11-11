#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "==> Setting up ReelForge in $ROOT_DIR"

mkdir -p scripts/batches output assets/fonts assets/music .cache

if ! command -v uv >/dev/null 2>&1; then
  echo "Error: 'uv' is required but not installed."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "==> Creating Python virtual environment (.venv)..."
  uv venv .venv
fi

echo "==> Installing Python dependencies into .venv..."
uv pip install --python .venv/bin/python \
  "edge-tts>=6.1.0" \
  "pillow>=10.0.0" \
  "imageio-ffmpeg>=0.5.1" \
  "resvg-py>=0.2.0" \
  "fastapi>=0.115.0" \
  "uvicorn>=0.30.0" \
  "jinja2>=3.1.4" \
  "python-multipart>=0.0.9"

echo "==> Downloading free fonts (Inter & JetBrains Mono) if not cached..."
if [ ! -f "assets/fonts/Inter-Bold.ttf" ] && command -v curl >/dev/null 2>&1; then
  curl -fsSL -o assets/fonts/Inter-Regular.ttf \
    "https://github.com/rsms/inter/raw/master/docs/font-files/Inter-Regular.ttf" 2>/dev/null || true
  curl -fsSL -o assets/fonts/Inter-Bold.ttf \
    "https://github.com/rsms/inter/raw/master/docs/font-files/Inter-Bold.ttf" 2>/dev/null || true
  curl -fsSL -o assets/fonts/JetBrainsMono-Regular.ttf \
    "https://github.com/JetBrains/JetBrainsMono/raw/master/fonts/ttf/JetBrainsMono-Regular.ttf" 2>/dev/null || true
fi

chmod +x "$ROOT_DIR/reel"

echo "==> Verifying installed binaries..."
.venv/bin/python - <<'PY'
import imageio_ffmpeg
from PIL import Image
print("Pillow:", Image.__version__)
print("FFmpeg:", imageio_ffmpeg.get_ffmpeg_exe())
try:
    import resvg_py
    print("resvg_py: OK")
except Exception as e:
    print("resvg_py warning:", e)
try:
    import edge_tts
    print("edge_tts: OK")
except Exception as e:
    print("edge_tts warning:", e)
PY

echo ""
echo "Setup complete! Try:"
echo "  ./reel topic \"Claude AI overview\""
echo "  ./reel script scripts/claude_ai_overview.json"
echo "  ./reel serve"
