# ReelForge — 100% Free Local Instagram Reel Automation

Generate ready-to-upload **1080×1920 `.mp4` Instagram Reels** completely free on your own machine — via CLI or a lightweight web dashboard.

## What You Get ($0 Stack)
- **Script Generation (Option 1):** Enter any topic → auto-generates **3 distinct script options** (Myth-Buster, 3-Step Playbook, Problem → Workflow) → approve 1 (or all) → auto-renders.
- **Direct Script Automation (Option 2):** Paste or pass a full script (plain text, Markdown `HOOK: / SCENE: / CTA:`, or JSON) → renders immediately.
- **Voiceover + Word Sync:** Free neural voiceover via `edge-tts` with word-level highlighted captions (plus `espeak-ng` / silent offline fallback).
- **Studio Visuals + SVG Support:** Pillow 1080×1920 @ 30fps renderer featuring `claude.svg` via `resvg-py`, stat cards, terminal/code cards, title cards, and progress HUD.
- **FFmpeg Export:** H.264 + AAC MP4 (`1080×1920`, Instagram-ready) using system `ffmpeg` or bundled `imageio-ffmpeg` (no `sudo` needed).

---

## 1. One-Time Setup

```bash
bash setup.sh
```

---

## 2. CLI Usage (`./reel`)

### Option 1: Topic → 3 Scripts → Approve → Video
```bash
./reel topic "Claude AI overview"
```
Non-interactive / auto-pick:
```bash
./reel topic "Claude AI overview" --pick 1
```

### Option 2: Full Script → Auto-Render
```bash
./reel script scripts/claude_ai_overview.json
```
Or pass inline text or a `.md` / `.txt` file:
```bash
./reel script my_script.md
./reel script --text "Most devs waste hours editing Reels. Build a local script once. Render in seconds." --title "Local Reel Flow"
```

### Batch Render Multiple Scripts
```bash
./reel batch
```
*(Or pass specific files/folders: `./reel batch scripts/batches/<batch_id>/`)*

### List Scripts, Batches & Finished Reels
```bash
./reel list
```

---

## 3. Lightweight Web Dashboard

```bash
./reel serve
```
Open **http://127.0.0.1:8000** in your browser to:
- Run **Option 1** (Topic → 3 editable script cards → Approve & Render)
- Run **Option 2** (Paste full script → Start Automation)
- Manage saved scripts in `scripts/` and batch-render them
- Watch live render progress and preview/download finished `.mp4` Reels

---

## Optional Background Music
Drop any royalty-free `.mp3` inside `assets/music/` and reference its filename in `"music": "track.mp3"` (or `--music track.mp3`). It automatically loops and ducks quietly underneath the voiceover.
