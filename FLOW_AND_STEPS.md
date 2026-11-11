# ReelForge — Complete System Flow & Step-by-Step Execution Guide

This document explains **every stage of how ReelForge runs** under the hood — from setup and input handling (Option 1 & Option 2) through voiceover synthesis, `1080×1920` frame rendering, FFmpeg encoding, batch automation, and the lightweight web dashboard.

---

## High-Level Architecture Diagram

```text
                        ┌────────────────────────────────────┐
                        │        USER ENTRY POINTS           │
                        │  CLI (./reel ...)  │  Web UI (/)   │
                        └─────────┬──────────┴───────┬───────┘
                                  │                  │
           ┌──────────────────────▼──┐            ┌──▼─────────────────────────┐
           │ OPTION 1: Topic Mode    │            │ OPTION 2: Full Script Mode │
           │ ./reel topic "<topic>"  │            │ ./reel script <file|text>  │
           │ POST /api/topic         │            │ POST /api/script           │
           └──────────────┬──────────┘            └──────────────┬─────────────┘
                          │                                      │
                          ▼                                      ▼
           ┌─────────────────────────┐            ┌────────────────────────────┐
           │ generator.py            │            │ parser.py                  │
           │ Generates 3 variants:   │            │ Normalizes JSON / Markdown │
           │ 1. Myth-Buster          │            │ / Plain Text -> Script     │
           │ 2. 3-Step Playbook      │            │ Saves to scripts/<id>.json │
           │ 3. Problem -> Payoff    │            └──────────────┬─────────────┘
           │ Saves batch in          │                           │
           │ scripts/batches/<id>/   │                           │
           └──────────────┬──────────┘                           │
                          │                                      │
                User approves 1 (or all)                         │
                via CLI prompt or Web UI                         │
                          │                                      │
                          ▼                                      │
              Saved as status="approved"                         │
                 in scripts/<id>.json                            │
                          │                                      │
                          └──────────────────┬───────────────────┘
                                             │
                                             ▼
                          ┌──────────────────────────────────────┐
                          │       pipeline.py: render_script     │
                          └──────────────────┬───────────────────┘
                                             │
        ┌────────────────────────────────────┼────────────────────────────────────┐
        │                                    │                                    │
        ▼                                    ▼                                    ▼
┌───────────────────┐              ┌───────────────────────┐            ┌────────────────────┐
│ STEP 3: tts.py    │              │ STEP 4: renderer.py   │            │ STEP 5: encoder.py │
│ Per-scene speech  │─────────────▶│ 1080x1920 @ 30fps RGB │───────────▶│ FFmpeg H.264 + AAC │
│ + word timestamps │              │ claude.svg + captions │  pipe:0    │ + optional music   │
│ -> voice_master   │              │ -> raw RGB24 bytes    │  stdin     │ -> output/<id>.mp4 │
└───────────────────┘              └───────────────────────┘            └────────────────────┘
```

---

## Project Files & Responsibilities

| File | Responsibility |
|---|---|
| `setup.sh` | One-shot setup: creates `.venv` via `uv`, installs dependencies, downloads `Inter` & `JetBrains Mono` fonts, verifies `imageio-ffmpeg` & `resvg-py`. |
| `reel` | Executable Bash wrapper that runs `.venv/bin/python cli.py "$@"`. |
| `cli.py` | CLI parser exposing `topic`, `script` (`render`), `batch`, `list`, and `serve`. |
| `reelforge/config.py` | Project paths (`scripts/`, `output/`, `assets/`, `.cache/`), `1080×1920` @ `30fps` constants, `#1B1917`/`#D97757` palette, font & FFmpeg resolution. |
| `reelforge/models.py` | `Scene` and `Script` dataclasses, duration estimation, JSON read/write helpers (`save_script`, `load_script`, `save_batch`). |
| `reelforge/generator.py` | **Option 1 engine** — creates 3 distinct Reel scripts from any topic (zero API key needed). |
| `reelforge/parser.py` | **Option 2 engine** — parses JSON, Markdown (`HOOK:` / `SCENE:` / `CTA:`), or plain paragraphs into a `Script`. |
| `reelforge/tts.py` | Generates per-scene voiceover + word-level timestamps (`edge-tts`, with `espeak-ng` and silent fallbacks) and builds `voice_master.wav`. |
| `reelforge/renderer.py` | Rasterizes `claude.svg` via `resvg_py`, draws HUD/cards/code/stats/word-highlighted captions at 30fps, streams RGB24 bytes. |
| `reelforge/encoder.py` | Normalizes WAV audio, pads scene segments, spawns FFmpeg to mux streamed frames + voice + optional ducked `.mp3` into `.mp4`. |
| `reelforge/pipeline.py` | Coordinates `tts.py` → `renderer.py` → `encoder.py`, saves `.cache/render_<id>/timings.json`, updates script status to `rendered`. |
| `web/app.py` | Lightweight FastAPI server with background `ThreadPoolExecutor(max_workers=1)` job queue and REST endpoints. |
| `web/templates/index.html` | Single-file Tailwind CDN dark dashboard for Option 1, Option 2, batch rendering, live job progress, and MP4 preview/download. |

---

## Step-by-Step System Execution Flow

### Step 0 — Environment Bootstrap (`setup.sh` + `reelforge/config.py`)
**How it runs:**
1. `bash setup.sh` creates folders: `scripts/batches/`, `output/`, `assets/fonts/`, `assets/music/`, and `.cache/`.
2. Creates an isolated Python environment at `.venv/` using `uv venv .venv`.
3. Installs pure-wheel dependencies (`edge-tts`, `pillow`, `imageio-ffmpeg`, `resvg-py`, `fastapi`, `uvicorn`, `jinja2`, `python-multipart`).
4. Downloads `Inter-Regular.ttf`, `Inter-Bold.ttf`, and `JetBrainsMono-Regular.ttf` into `assets/fonts/` (gracefully skipped if offline; `config.py:find_font` automatically falls back to `/usr/share/fonts/`).
5. `config.py:get_ffmpeg_exe()` checks `shutil.which("ffmpeg")` first, and if no system `ffmpeg` is installed, automatically uses the bundled binary from `imageio_ffmpeg.get_ffmpeg_exe()` — **no `sudo apt` required**.

---

### Step 1A — Option 1: Topic → 3 Scripts → Approval (`generator.py`)
**Triggered by:**
- CLI: `./reel topic "Claude AI overview"` (optional `--pick 1|2|3|all`, `--no-render`, `--voice <voice_id>`)
- Web UI: Submitting the **Option 1 · Topic → 3 Scripts** form (`POST /api/topic`)

**How it runs:**
1. `generate_three_scripts(topic, voice)` normalizes the topic and generates a unique `batch_id` (`YYYYMMDD-HHMMSS-<hex>`).
2. It constructs **3 distinct `Script` objects**, each with `status = "pending"` and 5 timed scenes:
   - **Option 1 (`myth_buster`):** Bold Contrarian Hook → Key Stat → Core Principle → Compounding Shift → Save/Follow CTA.
   - **Option 2 (`three_points`):** Breakdown Opener → Point 1 → Point 2 → Point 3 (Stat/Proof) → CTA.
   - **Option 3 (`workflow_story`):** Problem Opener → Workflow Shift → Code/System Card → Payoff Metric → CTA.
   - *(Topics mentioning `claude` or `anthropic` get specialized Claude/Anthropic copy and `logo_splash` branding using `claude.svg`.)*
3. `save_batch()` writes:
   - `scripts/batches/<batch_id>/batch.json`
   - `scripts/batches/<batch_id>/option_1.json`, `option_2.json`, `option_3.json`
4. **Approval step:**
   - **CLI:** Prints all 3 previews with estimated duration and prompts `Approve which script? [1/2/3, (a)ll, (q)uit]` (or uses `--pick`).
   - **Web UI:** Displays 3 editable cards side-by-side. Clicking **Approve & Render** sends the (possibly edited) script to `POST /api/approve`.
5. The approved script gets `status = "approved"` and is saved to `scripts/<script_id>.json`, then handed to **Step 2 (`render_script`)**.

---

### Step 1B — Option 2: Full Script → Immediate Automation (`parser.py`)
**Triggered by:**
- CLI: `./reel script <file.json|.md|.txt>` or `./reel script --text "..."` (alias: `./reel render ...`)
- Web UI: Submitting the **Option 2 · Full Script → Auto Render** form (`POST /api/script`)

**How it runs:**
1. `parse_script_input(raw_or_path, title, voice, music)` detects the input format automatically:
   - **JSON (`{...}`):** Loaded directly into `Script.from_dict()`.
   - **Structured Markdown (`HOOK:` / `SCENE [...]` / `CTA:`):** Parsed block-by-block, extracting optional frontmatter (`title`, `voice`, `music`) and bracket tags like `SCENE [3s | stat_card | stat=200K+ | label=...]`.
   - **Plain Text:** `_split_plain_text_into_chunks()` splits paragraphs or sentences into 3–22 word scenes and `_infer_visual()` auto-assigns `title_card` (first scene), `stat_card` (numbers/percentages), `code_card` (code/CLI hints), `text_card`, and `logo_splash` (last scene).
2. Sets `status = "approved"`, writes `scripts/<script_id>.json`, and immediately launches **Step 2 (`render_script`)**.

---

### Step 2 — Pipeline Orchestration (`reelforge/pipeline.py`)
**How `render_script(script, script_path, on_progress)` runs:**
1. Cleans/creates a temporary workspace `.cache/render_<script.id>/`.
2. Sets output destination to `output/<script.id>.mp4`.
3. Reports progress via callback (`5% tts` → `25%–95% rendering` → `96% encoding` → `100% done`) so both CLI stdout and Web UI progress bars stay live.
4. Saves `.cache/render_<script.id>/timings.json` with exact audio duration, scene intervals, and word timestamps for debugging.
5. Upon successful FFmpeg exit, updates `script.status = "rendered"` and `script.output_file = "<id>.mp4"` in `scripts/<script.id>.json`.

---

### Step 3 — Voiceover & Word-Boundary Timing (`reelforge/tts.py`)
**How `synthesize_narration(scenes, work_dir, voice)` runs:**
1. Loops through each `Scene` in order:
   - **Primary (free online neural TTS):** Calls `edge_tts.Communicate(scene.text, voice, boundary="WordBoundary")`, capturing both raw MP3 audio bytes (`scene_XX.mp3`) and exact `WordBoundary` microsecond offsets (`offset / 10_000_000`).
   - Converts `scene_XX.mp3` → `scene_XX.wav` (44.1 kHz, 16-bit stereo PCM) via `encoder.audio_to_wav()` to measure exact spoken duration.
   - **Offline Fallback 1 (`espeak-ng`):** If offline/network fails and `espeak-ng` is installed, generates local speech WAV and estimates per-word spans weighted by word length.
   - **Offline Fallback 2 (`silent-fallback`):** If offline with no local TTS binary, generates clean timed silence (`max(2.2, words / 2.6 + 0.3)` sec) + estimated word timings so renders never crash.
2. Computes each scene's target duration:
   `target_dur = max(2.2, scene.duration, audio_sec + 0.35)` (gives 0.35s breathing room between scenes).
3. Offsets every word's `(start_sec, end_sec)` by the cumulative `cursor_sec` of preceding scenes.
4. `concat_and_pad_wavs()` joins and pads every `scene_XX.wav` to its exact `target_dur` into a single sample-accurate `.cache/render_<id>/voice_master.wav`.

---

### Step 4 — 1080×1920 Frame Rendering (`reelforge/renderer.py`)
**How `ReelRenderer.stream_frames(...)` runs:**
1. **One-time asset prep (`__init__`):**
   - Pre-renders the `1080×1920` dark gradient + warm terracotta ambient glow (`#121110` → `#1B1917`, `#D97757` glow).
   - Rasterizes `/home/gourav/Documents/sideproject/claude.svg` into crisp RGBA (`460×460` splash + `56×56` header mark) via `resvg_py` (with `cairosvg` and geometric starburst fallbacks).
   - Loads `bold`, `regular`, and `mono` TTF fonts.
2. **Per-frame loop (`frame_idx` from `0` to `total_duration * 30`):**
   - Maps `global_t = frame_idx / 30.0` to the active `SceneTiming` and `local_t = global_t - st.start_sec`.
   - Draws the **Top HUD**: overall video progress bar (`y=86`), pill badge (`y=128`), scene counter (`01/05`), and mini `claude.svg` mark.
   - Draws the **Active Scene Card** (with cubic ease-out slide-in over the first `0.38s`):
     - `logo_splash`: gently pulsing `claude.svg` + headline + subtitle.
     - `title_card`: full-width hero headline + supporting subtext.
     - `stat_card`: large coral metric (`scene.data["stat"]`) + wrapped explanation.
     - `code_card`: macOS-style dark terminal card that types/reveals lines progressively (`local_t`).
     - `text_card`: left coral accent strip + bold readable body text.
   - Draws **Synced Karaoke Captions (`_draw_captions`):**
     - Groups that scene's `WordTiming` list into width-safe rows (max 4 words, max `900px` wide) centered at `y=1320` (Instagram Reels UI-safe zone).
     - Highlights the currently spoken word in a coral pill (`#D97757` fill, `#121110` text); previously spoken words appear in cream (`#F5EDE4`), upcoming words in muted gray (`#A39E98`).
   - Emits `frame.tobytes()` (`RGB24`, `1080 * 1920 * 3` bytes/frame) directly into FFmpeg's `stdin` pipe — **zero temporary PNG files written to disk**.

---

### Step 5 — FFmpeg Encoding & Audio Mixing (`reelforge/encoder.py`)
**How `open_ffmpeg_encoder(...)` runs:**
1. Spawns FFmpeg reading two/three inputs:
   - Input `0`: raw `rgb24` video stream from `pipe:0` (`1080x1920`, `30fps`).
   - Input `1`: `voice_master.wav`.
   - Input `2` *(optional)*: `assets/music/<track>.mp3` looped via `-stream_loop -1` and mixed at `volume=0.14` underneath the `volume=1.0` voiceover using `amix=inputs=2:duration=first`.
2. Encodes with Instagram-compatible settings:
   - Video: `libx264`, `-preset medium`, `-crf 20`, `-pix_fmt yuv420p`
   - Audio: `aac`, `192k`
   - Container: `-movflags +faststart` (instant web/mobile playback)
3. Writes the final file to `output/<script.id>.mp4`.

---

### Step 6 — Multi-Script Batch & Web Dashboard (`cli.py` + `web/app.py`)
1. **Multi-Script / Batch CLI (`./reel batch`):**
   - With no arguments, scans `scripts/*.json` for scripts with `status` in `{"approved", "pending"}` (or all with `--all`) and renders them one by one.
   - With arguments (`./reel batch scripts/batches/<batch_id>/` or `./reel batch a.md b.json`), parses and renders every listed file sequentially.
   - Any `.json` or `.md` script generated in chat by Claude Code and saved into `scripts/` shows up immediately in `./reel list`, `./reel batch`, and the Web Dashboard.
2. **Lightweight Web Dashboard (`./reel serve` → `http://127.0.0.1:8000`):**
   - `GET /` serves `web/templates/index.html` (Tailwind CDN + vanilla JS, no build step).
   - `GET /api/state` returns live `scripts`, `batches`, `jobs`, `outputs`, and available `voices`.
   - Render requests (`POST /api/approve`, `POST /api/script`, `POST /api/render/{id}`, `POST /api/batch`) enqueue jobs onto a single-worker `ThreadPoolExecutor(max_workers=1)` so multiple renders execute cleanly in FIFO order without CPU contention.
   - While any job is `queued` or `running`, the UI polls `/api/state` every `1.2s` to update progress bars, and as soon as `status == "done"`, displays the inline `<video>` player and Download button via `GET /output/<filename>`.

---

## Quick Verification Checklist

```bash
# 1. Install environment (one-time)
bash setup.sh

# 2. Test Option 1 (Topic -> 3 scripts -> pick #1 -> MP4)
./reel topic "Claude AI overview" --pick 1

# 3. Test Option 2 (Full script -> MP4)
./reel script scripts/claude_ai_overview.json

# 4. Inspect saved scripts, batches, and outputs
./reel list

# 5. Start Web Dashboard on http://127.0.0.1:8000
./reel serve
```
