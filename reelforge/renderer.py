"""1080x1920 Pillow frame renderer with claude.svg support and word-synced captions."""

from __future__ import annotations

import io
import math
import textwrap
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw, ImageFont

from .config import (
    BG_CARD,
    BG_DARK,
    BG_MID,
    BORDER_SUBTLE,
    CODE_BLUE,
    CODE_GREEN,
    CORAL,
    CORAL_DARK,
    CORAL_LIGHT,
    CREAM,
    FPS,
    HEIGHT,
    LOGO_SVG_PATH,
    MUTED,
    SAFE_MARGIN_X,
    WIDTH,
    find_font,
)
from .models import Scene, Script
from .tts import SceneTiming, WordTiming


def _ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _load_font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = find_font(kind)
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def _render_svg_logo(size_px: int = 500) -> Image.Image:
    """Rasterize claude.svg cleanly via resvg_py (with geometric Pillow fallback)."""
    if LOGO_SVG_PATH.exists():
        svg_text = LOGO_SVG_PATH.read_text(encoding="utf-8")
        try:
            import resvg_py

            try:
                png_bytes = resvg_py.svg_to_bytes(
                    svg_string=svg_text, width=size_px, height=size_px
                )
            except TypeError:
                png_bytes = resvg_py.svg_to_bytes(svg_text)
            img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
            if img.size != (size_px, size_px):
                img = img.resize((size_px, size_px), Image.Resampling.LANCZOS)
            return img
        except Exception:
            pass
        try:
            import cairosvg

            png_bytes = cairosvg.svg2png(
                bytestring=svg_text.encode("utf-8"),
                output_width=size_px,
                output_height=size_px,
            )
            return Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        except Exception:
            pass

    # Fallback: crisp 14-spoke coral starburst matching claude.svg
    img = Image.new("RGBA", (size_px, size_px), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx, cy = size_px // 2, size_px // 2
    r_hub = int(size_px * 0.08)
    draw.ellipse((cx - r_hub, cy - r_hub, cx + r_hub, cy + r_hub), fill=CORAL + (255,))
    for i in range(14):
        ang = math.radians(i * (360.0 / 14.0))
        spoke_len = size_px * (0.34 if i % 2 == 0 else 0.26)
        x2 = cx + math.cos(ang) * spoke_len
        y2 = cy + math.sin(ang) * spoke_len
        draw.line((cx, cy, x2, y2), fill=CORAL + (255,), width=max(6, size_px // 24))
    return img


def _build_base_background() -> Image.Image:
    """Pre-compute the 1080x1920 warm dark gradient + subtle terracotta glow once per render."""
    bg = Image.new("RGB", (WIDTH, HEIGHT), BG_DARK)
    draw = ImageDraw.Draw(bg)

    # Vertical gradient from BG_MID at center to BG_DARK at top/bottom
    for y in range(0, HEIGHT, 4):
        dist = abs((y / HEIGHT) - 0.45) * 1.9
        t = min(1.0, dist)
        r = int(BG_MID[0] * (1 - t) + BG_DARK[0] * t)
        g = int(BG_MID[1] * (1 - t) + BG_DARK[1] * t)
        b = int(BG_MID[2] * (1 - t) + BG_DARK[2] * t)
        draw.rectangle((0, y, WIDTH, y + 4), fill=(r, g, b))

    # Soft terracotta ambient radial glow in upper-center
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx, cy = WIDTH // 2, int(HEIGHT * 0.38)
    for radius, alpha in ((480, 14), (360, 22), (240, 28), (140, 32)):
        gdraw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            fill=(CORAL[0], CORAL[1], CORAL[2], alpha),
        )
    merged = Image.alpha_composite(bg.convert("RGBA"), glow)

    # Subtle decorative grid dots in upper/lower margins
    mdraw = ImageDraw.Draw(merged)
    for gx in range(72, WIDTH - 60, 72):
        for gy in (130, 1780):
            mdraw.ellipse((gx - 2, gy - 2, gx + 2, gy + 2), fill=(72, 67, 62, 110))
    return merged.convert("RGB")


def _wrap_lines(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int
) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        trial = f"{cur} {word}"
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines


class ReelRenderer:
    def __init__(self, script: Script) -> None:
        self.script = script
        self.base_bg = _build_base_background()
        self.logo_large = _render_svg_logo(460)
        self.logo_small = _render_svg_logo(56)

        self.font_hero = _load_font("bold", 82)
        self.font_stat = _load_font("bold", 168)
        self.font_title = _load_font("bold", 62)
        self.font_body = _load_font("bold", 46)
        self.font_sub = _load_font("regular", 34)
        self.font_badge = _load_font("bold", 26)
        self.font_code = _load_font("mono", 30)
        self.font_caption = _load_font("bold", 48)

    def _draw_top_hud(
        self,
        frame: Image.Image,
        draw: ImageDraw.ImageDraw,
        scene_idx: int,
        total_scenes: int,
        global_progress: float,
        badge_text: str,
    ) -> None:
        # Top progress bar
        bar_x0, bar_x1, bar_y = SAFE_MARGIN_X, WIDTH - SAFE_MARGIN_X, 86
        draw.rounded_rectangle((bar_x0, bar_y, bar_x1, bar_y + 8), radius=4, fill=BG_CARD)
        fill_w = max(12, int((bar_x1 - bar_x0) * max(0.0, min(1.0, global_progress))))
        draw.rounded_rectangle((bar_x0, bar_y, bar_x0 + fill_w, bar_y + 8), radius=4, fill=CORAL)

        # Left pill badge
        pill_label = (badge_text or self.script.title or "REELFORGE").upper()[:28]
        tb = draw.textbbox((0, 0), pill_label, font=self.font_badge)
        pw = (tb[2] - tb[0]) + 66
        ph = 52
        px, py = SAFE_MARGIN_X, 128
        draw.rounded_rectangle(
            (px, py, px + pw, py + ph),
            radius=26,
            fill=BG_CARD,
            outline=BORDER_SUBTLE,
            width=2,
        )
        draw.ellipse((px + 20, py + 19, px + 34, py + 33), fill=CORAL)
        draw.text((px + 44, py + 11), pill_label, font=self.font_badge, fill=CREAM)

        # Right scene counter + mini logo
        counter = f"{scene_idx + 1:02d}/{total_scenes:02d}"
        cb = draw.textbbox((0, 0), counter, font=self.font_badge)
        cw = cb[2] - cb[0]
        draw.text((WIDTH - SAFE_MARGIN_X - cw - 72, py + 12), counter, font=self.font_badge, fill=MUTED)
        frame.paste(self.logo_small, (WIDTH - SAFE_MARGIN_X - 56, py - 2), self.logo_small)

    def _draw_scene_visual(
        self,
        frame: Image.Image,
        draw: ImageDraw.ImageDraw,
        scene: Scene,
        local_t: float,
        scene_dur: float,
    ) -> None:
        anim = _ease_out_cubic(min(1.0, local_t / 0.38))
        y_offset = int((1.0 - anim) * 44)
        max_w = WIDTH - (SAFE_MARGIN_X * 2) - 80

        if scene.visual == "logo_splash":
            pulse = 1.0 + 0.03 * math.sin(local_t * 3.2)
            scale = (0.78 + 0.22 * anim) * pulse
            side = max(120, int(440 * scale))
            logo = self.logo_large.resize((side, side), Image.Resampling.LANCZOS)
            lx = (WIDTH - side) // 2
            ly = 370 + y_offset + (440 - side) // 2
            frame.paste(logo, (lx, ly), logo)

            headline = (scene.headline or self.script.title).upper()
            lines = _wrap_lines(draw, headline, self.font_title, max_w)
            ty = 870 + y_offset
            for line in lines[:2]:
                bb = draw.textbbox((0, 0), line, font=self.font_title)
                draw.text(((WIDTH - (bb[2] - bb[0])) // 2, ty), line, font=self.font_title, fill=CREAM)
                ty += 76

            sub = str(scene.data.get("sub") or self.script.topic or "AUTOMATED WITH REELFORGE")
            sb = draw.textbbox((0, 0), sub, font=self.font_sub)
            draw.text(((WIDTH - (sb[2] - sb[0])) // 2, ty + 14), sub, font=self.font_sub, fill=CORAL_LIGHT)
            return

        # Shared glass-like dark card container for non-splash scenes
        card_x0, card_y0 = SAFE_MARGIN_X, 340 + y_offset
        card_x1, card_y1 = WIDTH - SAFE_MARGIN_X, 1140 + y_offset
        draw.rounded_rectangle(
            (card_x0, card_y0, card_x1, card_y1),
            radius=36,
            fill=BG_CARD,
            outline=BORDER_SUBTLE,
            width=2,
        )
        # Top coral accent bar on card
        draw.rounded_rectangle(
            (card_x0 + 48, card_y0 + 36, card_x0 + 180, card_y0 + 46),
            radius=5,
            fill=CORAL,
        )

        if scene.visual == "stat_card":
            headline = (scene.headline or "KEY METRIC").upper()
            draw.text((card_x0 + 48, card_y0 + 76), headline, font=self.font_badge, fill=CORAL_LIGHT)

            stat_val = str(scene.data.get("stat") or "10x")
            sb = draw.textbbox((0, 0), stat_val, font=self.font_stat)
            sw = sb[2] - sb[0]
            draw.text(
                ((WIDTH - sw) // 2, card_y0 + 210),
                stat_val,
                font=self.font_stat,
                fill=CORAL,
            )

            label = str(scene.data.get("label") or scene.text)
            lines = _wrap_lines(draw, label, self.font_body, max_w)
            ly = card_y0 + 455
            for line in lines[:4]:
                lb = draw.textbbox((0, 0), line, font=self.font_body)
                draw.text(((WIDTH - (lb[2] - lb[0])) // 2, ly), line, font=self.font_body, fill=CREAM)
                ly += 60
            return

        if scene.visual == "code_card":
            headline = (scene.headline or "WORKFLOW").upper()
            draw.text((card_x0 + 48, card_y0 + 76), headline, font=self.font_badge, fill=CORAL_LIGHT)

            term_x0, term_y0 = card_x0 + 44, card_y0 + 150
            term_x1, term_y1 = card_x1 - 44, card_y1 - 56
            draw.rounded_rectangle(
                (term_x0, term_y0, term_x1, term_y1),
                radius=24,
                fill=BG_DARK,
                outline=BORDER_SUBTLE,
                width=2,
            )
            # Terminal window dots
            for di, dot_col in enumerate(((224, 108, 117), (229, 192, 123), (152, 195, 121))):
                dx = term_x0 + 34 + di * 28
                dy = term_y0 + 32
                draw.ellipse((dx - 8, dy - 8, dx + 8, dy + 8), fill=dot_col)

            code_raw = str(scene.data.get("code") or scene.text)
            wrapped_code: list[str] = []
            for raw_ln in code_raw.splitlines():
                wrapped_code.extend(textwrap.wrap(raw_ln, width=38) or [""])

            visible_lines = max(1, int(math.ceil(len(wrapped_code) * min(1.0, local_t / max(0.7, scene_dur * 0.45)))))
            cy = term_y0 + 82
            for ln in wrapped_code[:visible_lines][:11]:
                color = CREAM
                stripped = ln.strip()
                if stripped.startswith(("$", ">", "->")):
                    color = CORAL_LIGHT
                elif stripped.startswith(("✓", "OK", "+")):
                    color = CODE_GREEN
                elif stripped.startswith("#"):
                    color = MUTED
                elif ":" in stripped:
                    color = CODE_BLUE
                draw.text((term_x0 + 34, cy), ln, font=self.font_code, fill=color)
                cy += 48
            return

        if scene.visual == "title_card":
            headline = (scene.headline or self.script.title).upper()
            lines = _wrap_lines(draw, headline, self.font_hero, max_w)
            total_h = len(lines[:4]) * 98
            ty = card_y0 + max(130, (card_y1 - card_y0 - total_h) // 2 - 40)
            for line in lines[:4]:
                bb = draw.textbbox((0, 0), line, font=self.font_hero)
                draw.text(((WIDTH - (bb[2] - bb[0])) // 2, ty), line, font=self.font_hero, fill=CREAM)
                ty += 98

            sub_text = scene.text if len(scene.text) < 90 else ""
            if sub_text and sub_text.upper() != headline:
                sub_lines = _wrap_lines(draw, sub_text, self.font_sub, max_w)
                sy = ty + 28
                for sl in sub_lines[:2]:
                    sb = draw.textbbox((0, 0), sl, font=self.font_sub)
                    draw.text(((WIDTH - (sb[2] - sb[0])) // 2, sy), sl, font=self.font_sub, fill=MUTED)
                    sy += 44
            return

        # Default: text_card
        headline = (scene.headline or "KEY POINT").upper()
        draw.text((card_x0 + 48, card_y0 + 76), headline, font=self.font_badge, fill=CORAL_LIGHT)

        # Left vertical coral accent strip inside card
        draw.rounded_rectangle(
            (card_x0 + 48, card_y0 + 180, card_x0 + 58, card_y1 - 120),
            radius=5,
            fill=CORAL,
        )

        body_lines = _wrap_lines(draw, scene.text, self.font_title, max_w - 40)
        by = card_y0 + max(190, (card_y1 - card_y0 - len(body_lines[:6]) * 78) // 2)
        for ln in body_lines[:6]:
            draw.text((card_x0 + 88, by), ln, font=self.font_title, fill=CREAM)
            by += 78

    def _draw_captions(
        self,
        draw: ImageDraw.ImageDraw,
        scene_words: list[WordTiming],
        global_t: float,
    ) -> None:
        if not scene_words:
            return

        # Group into width-safe chunks of up to 4 words
        gap = 18
        max_row_w = WIDTH - 180
        chunks: list[list[WordTiming]] = []
        cur_chunk: list[WordTiming] = []
        cur_w = 0
        for wt in scene_words:
            wb = draw.textbbox((0, 0), wt.word, font=self.font_caption)
            w_px = wb[2] - wb[0]
            projected = cur_w + (gap if cur_chunk else 0) + w_px
            if cur_chunk and (len(cur_chunk) >= 4 or projected > max_row_w):
                chunks.append(cur_chunk)
                cur_chunk = [wt]
                cur_w = w_px
            else:
                cur_chunk.append(wt)
                cur_w = projected
        if cur_chunk:
            chunks.append(cur_chunk)

        active_chunk = chunks[-1]
        for ch in chunks:
            if global_t <= ch[-1].end_sec + 0.12:
                active_chunk = ch
                break

        # Measure row width so caption pill centers cleanly
        padding_x = 16
        widths = []
        for wt in active_chunk:
            bb = draw.textbbox((0, 0), wt.word, font=self.font_caption)
            widths.append(bb[2] - bb[0])

        total_w = sum(widths) + gap * (len(active_chunk) - 1)
        box_w = min(WIDTH - 100, total_w + 64)
        box_x0 = (WIDTH - box_w) // 2
        box_y0 = 1320
        box_y1 = box_y0 + 114

        draw.rounded_rectangle(
            (box_x0, box_y0, box_x0 + box_w, box_y1),
            radius=28,
            fill=(18, 17, 16),
            outline=BORDER_SUBTLE,
            width=2,
        )

        cursor_x = (WIDTH - total_w) // 2
        text_y = box_y0 + 26
        for wt, w_px in zip(active_chunk, widths):
            is_active = wt.start_sec <= global_t <= wt.end_sec + 0.08
            is_spoken = global_t > wt.end_sec + 0.08
            if is_active:
                draw.rounded_rectangle(
                    (cursor_x - padding_x // 2, text_y - 6, cursor_x + w_px + padding_x // 2, text_y + 62),
                    radius=14,
                    fill=CORAL,
                )
                color = BG_DARK
            elif is_spoken:
                color = CREAM
            else:
                color = MUTED

            draw.text((cursor_x, text_y), wt.word, font=self.font_caption, fill=color)
            cursor_x += w_px + gap

    def stream_frames(
        self,
        scene_timings: list[SceneTiming],
        word_timings: list[WordTiming],
        total_duration: float,
        write_frame: Callable[[bytes], None],
        on_progress: Callable[[int], None] | None = None,
    ) -> int:
        """Render every frame at 30fps and pass raw RGB24 bytes to `write_frame`."""
        total_frames = max(1, int(round(total_duration * FPS)))
        total_scenes = len(self.script.scenes)

        words_by_scene: dict[int, list[WordTiming]] = {}
        for wt in word_timings:
            words_by_scene.setdefault(wt.scene_idx, []).append(wt)

        timing_idx = 0
        last_pct = -1

        for frame_idx in range(total_frames):
            global_t = frame_idx / float(FPS)
            while (
                timing_idx + 1 < len(scene_timings)
                and global_t >= scene_timings[timing_idx].end_sec
            ):
                timing_idx += 1

            st = scene_timings[timing_idx]
            scene = self.script.scenes[st.scene_idx]
            local_t = max(0.0, global_t - st.start_sec)

            frame = self.base_bg.copy()
            draw = ImageDraw.Draw(frame)

            badge = str(scene.data.get("badge") or scene.headline or self.script.title)
            self._draw_top_hud(
                frame,
                draw,
                st.scene_idx,
                total_scenes,
                global_t / max(0.1, total_duration),
                badge,
            )
            self._draw_scene_visual(frame, draw, scene, local_t, st.duration_sec)
            self._draw_captions(draw, words_by_scene.get(st.scene_idx, []), global_t)

            write_frame(frame.tobytes())

            if on_progress:
                pct = int((frame_idx + 1) * 100 / total_frames)
                if pct != last_pct and (pct % 5 == 0 or pct == 100):
                    last_pct = pct
                    on_progress(pct)

        return total_frames
