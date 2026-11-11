"""ReelForge CLI — Option 1 (Topic -> 3 Scripts -> Approve), Option 2 (Full Script -> Render), Batch & Web UI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from reelforge.config import DEFAULT_VOICE, OUTPUT_DIR, SCRIPTS_DIR, ensure_dirs
from reelforge.generator import generate_three_scripts
from reelforge.models import Script, list_all_batches, list_all_scripts, load_script, save_script
from reelforge.parser import parse_script_input
from reelforge.pipeline import render_script


def _print_script_preview(idx: int, s: Script) -> None:
    print(f"\n[{idx}] {s.angle_label}  (~{s.estimated_duration()}s)")
    print(f"    Title : {s.title}")
    print(f"    Hook  : {s.hook}")
    for si, sc in enumerate(s.scenes, start=1):
        print(f"    Scene {si} ({sc.visual}): {sc.text}")


def _progress_cli(step: str, pct: int, msg: str) -> None:
    print(f"  [{pct:3d}%] {step.upper()}: {msg}")


def cmd_topic(args: argparse.Namespace) -> int:
    ensure_dirs()
    topic = " ".join(args.topic).strip()
    if not topic:
        print("Error: please provide a topic.", file=sys.stderr)
        return 1

    print(f"\nGenerating 3 Reel script options for: {topic!r}")
    batch_id, options = generate_three_scripts(topic, voice=args.voice)
    print(f"Saved batch {batch_id} to scripts/batches/{batch_id}/")

    for idx, opt in enumerate(options, start=1):
        _print_script_preview(idx, opt)

    if args.no_render:
        print("\n--no-render set. Exiting after generating 3 scripts.")
        return 0

    picks: list[int] = []
    if args.pick:
        raw_pick = args.pick.strip().lower()
        if raw_pick == "all":
            picks = [1, 2, 3]
        elif raw_pick in {"1", "2", "3"}:
            picks = [int(raw_pick)]
        else:
            print(f"Invalid --pick {args.pick!r}. Use 1, 2, 3, or all.", file=sys.stderr)
            return 1
    else:
        print()
        choice = input("Approve which script? [1/2/3, (a)ll, (q)uit]: ").strip().lower()
        if choice in {"", "q", "quit"}:
            print("Stopped before rendering. Scripts remain saved in the batch.")
            return 0
        if choice in {"a", "all"}:
            picks = [1, 2, 3]
        elif choice in {"1", "2", "3"}:
            picks = [int(choice)]
        else:
            print(f"Unrecognized choice: {choice!r}", file=sys.stderr)
            return 1

    for p_idx in picks:
        chosen = options[p_idx - 1]
        chosen.status = "approved"
        saved_path = save_script(chosen)
        print(f"\n==> Rendering approved Option {p_idx}: {saved_path.name}")
        res = render_script(chosen, script_path=saved_path, on_progress=_progress_cli)
        print(
            f"Done! {res.output_mp4} ({res.duration_sec}s, {res.total_frames} frames, tts={res.tts_provider})"
        )
    return 0


def cmd_script(args: argparse.Namespace) -> int:
    ensure_dirs()
    raw_input = args.text if args.text else args.source
    if not raw_input:
        print("Error: pass a script file path or --text '...'", file=sys.stderr)
        return 1

    script = parse_script_input(
        raw_input,
        title=args.title,
        voice=args.voice,
        music=args.music,
    )
    script.status = "approved"
    saved_path = save_script(script)
    print(f"Parsed full script -> {saved_path}")

    if args.no_render:
        print("--no-render set. Script saved without rendering.")
        return 0

    print(f"==> Rendering {script.title!r}...")
    res = render_script(script, script_path=saved_path, on_progress=_progress_cli)
    print(
        f"Done! {res.output_mp4} ({res.duration_sec}s, {res.total_frames} frames, tts={res.tts_provider})"
    )
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    ensure_dirs()
    targets: list[Path] = []
    if args.paths:
        for p_str in args.paths:
            p = Path(p_str)
            if p.is_dir():
                targets.extend(sorted(p.glob("*.json")))
                targets.extend(sorted(p.glob("*.md")))
                targets.extend(sorted(p.glob("*.txt")))
            elif p.exists():
                targets.append(p)
            else:
                print(f"Warning: skipping missing path {p}", file=sys.stderr)
    else:
        for p in sorted(SCRIPTS_DIR.glob("*.json")):
            try:
                s = load_script(p)
                if s.status in {"approved", "pending"} or args.all:
                    targets.append(p)
            except Exception:
                continue

    if not targets:
        print("No matching scripts found to render.")
        return 0

    print(f"Batch rendering {len(targets)} script(s)...")
    for i, path in enumerate(targets, start=1):
        print(f"\n[{i}/{len(targets)}] Loading {path.name}...")
        script = parse_script_input(path) if path.suffix.lower() != ".json" else load_script(path)
        saved_path = save_script(script, path if path.suffix.lower() == ".json" else None)
        res = render_script(script, script_path=saved_path, on_progress=_progress_cli)
        print(f"  -> Output: {res.output_mp4} ({res.duration_sec}s)")
    return 0


def cmd_list(_args: argparse.Namespace) -> int:
    ensure_dirs()
    scripts = list_all_scripts()
    batches = list_all_batches()
    mp4s = sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)

    print(f"\nScripts ({len(scripts)} in scripts/):")
    if not scripts:
        print("  (none yet)")
    for s in scripts:
        out_note = f" -> output/{s['output_file']}" if s.get("output_file") else ""
        print(f"  - [{s['status']:8s}] {s['id']} | {s['title']} (~{s['estimated_duration']}s){out_note}")

    print(f"\nTopic Batches ({len(batches)} in scripts/batches/):")
    if not batches:
        print("  (none yet)")
    for b in batches[:10]:
        print(f"  - {b['batch_id']} | topic={b['topic']!r} ({len(b.get('options', []))} options)")

    print(f"\nRendered Reels ({len(mp4s)} in output/):")
    if not mp4s:
        print("  (none yet)")
    for m in mp4s:
        kb = m.stat().st_size // 1024
        print(f"  - {m.name} ({kb} KB)")
    print()
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    ensure_dirs()
    import uvicorn

    print(f"Starting ReelForge Dashboard at http://{args.host}:{args.port}")
    uvicorn.run("web.app:app", host=args.host, port=args.port, reload=args.reload)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reel",
        description="ReelForge — Free local Instagram Reel automation (CLI + Web Dashboard).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # Option 1: Topic -> 3 scripts -> Approve -> Render
    p_topic = sub.add_parser("topic", help="Option 1: Generate 3 scripts for a topic, approve 1, and render.")
    p_topic.add_argument("topic", nargs="+", help="Topic phrase for the Reel")
    p_topic.add_argument("--voice", default=DEFAULT_VOICE, help="edge-tts voice name")
    p_topic.add_argument("--pick", help="Auto-approve option (1, 2, 3, or all)")
    p_topic.add_argument("--no-render", action="store_true", help="Only generate 3 scripts without rendering")
    p_topic.set_defaults(func=cmd_topic)

    # Option 2: Full script -> Auto-render
    p_script = sub.add_parser("script", aliases=["render"], help="Option 2: Parse a full script (.json/.md/.txt) and render.")
    p_script.add_argument("source", nargs="?", help="Path to .json, .md, or .txt script file")
    p_script.add_argument("--text", help="Inline script text instead of file path")
    p_script.add_argument("--title", help="Override Reel title")
    p_script.add_argument("--voice", default=DEFAULT_VOICE, help="edge-tts voice name")
    p_script.add_argument("--music", help="Background MP3 filename inside assets/music/ or path")
    p_script.add_argument("--no-render", action="store_true", help="Save parsed JSON without rendering")
    p_script.set_defaults(func=cmd_script)

    # Batch multi-script render
    p_batch = sub.add_parser("batch", help="Render multiple scripts from files, a folder, or approved scripts/.")
    p_batch.add_argument("paths", nargs="*", help="Script files or folders (defaults to approved/pending in scripts/)")
    p_batch.add_argument("--all", action="store_true", help="Include already-rendered scripts")
    p_batch.set_defaults(func=cmd_batch)

    # List status
    p_list = sub.add_parser("list", help="List saved scripts, topic batches, and rendered MP4s.")
    p_list.set_defaults(func=cmd_list)

    # Web dashboard
    p_serve = sub.add_parser("serve", help="Start the lightweight web dashboard.")
    p_serve.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=8000, help="Port (default 8000)")
    p_serve.add_argument("--reload", action="store_true", help="Enable dev auto-reload")
    p_serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
