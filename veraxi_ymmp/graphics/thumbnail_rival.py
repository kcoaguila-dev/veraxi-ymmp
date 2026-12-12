"""
1M+ View Rival-Grade YouTube Thumbnail Layouts for Veraxi YMMP (Pure Pillow).

Modeled directly after top-performing Japanese corporate/economic explainer
thumbnails (2.7M / 2.27M / 1.85M / 1.54M views):
- `corporate_autopsy`: Full-bleed corporate/news photo with dramatic vignette,
  multi-color top headline, crisp white-card official brand logo, dual bust-up
  reaction characters, and giant bottom hook line (timestamp dead-zone safe).
- `comic_split`: Before/After 2-panel split with pitch-black top title band,
  bright vs. ominous purple/crimson panels, yellow stat pills, green/red speech
  bubbles, and triple gradient chevron arrows (>>>).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Tuple
from PIL import Image, ImageDraw, ImageEnhance

from veraxi_ymmp.graphics.thumbnail_composer import render_character_sticker
from veraxi_ymmp.graphics.thumbnail_editorial import (
    create_editorial_backdrop,
    crop_portrait_focus,
    draw_gradient_fukuro_text,
    prepare_brand_logo,
)


def _draw_pill_tag(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[int, int],
    text: str,
    font: Any,
    bg_rgba: Tuple[int, int, int, int],
    border_rgba: Tuple[int, int, int, int],
    text_rgba: Tuple[int, int, int, int],
    pad_x: int = 24,
    pad_y: int = 12,
    radius: int = 14,
    border_w: int = 5,
    max_x: Optional[int] = None,
) -> Tuple[int, int]:
    """Draw a high-contrast rounded pill tag and return its (width, height)."""
    if not text:
        return 0, 0
    bb = font.getbbox(text)
    tw = int(bb[2] - bb[0])
    th = int(bb[3] - bb[1])
    pw = tw + pad_x * 2
    ph = th + pad_y * 2
    x, y = xy
    if max_x is not None and x + pw > max_x:
        x = max(20, max_x - pw)
    draw.rounded_rectangle(
        [x + 4, y + 6, x + pw + 4, y + ph + 6],
        radius=radius,
        fill=(0, 0, 0, 180),
    )
    draw.rounded_rectangle(
        [x, y, x + pw, y + ph],
        radius=radius,
        fill=bg_rgba,
        outline=border_rgba,
        width=border_w,
    )
    draw.text((x + pad_x - bb[0], y + pad_y - bb[1]), text, font=font, fill=text_rgba)
    return pw, ph


def _draw_white_logo_card(
    canvas: Image.Image,
    logo_path: Path,
    xy: Tuple[int, int],
    max_w: int = 480,
    max_h: int = 150,
    pad_x: int = 28,
    pad_y: int = 18,
    radius: int = 22,
) -> Tuple[int, int]:
    """Place an official colored brand logo inside a crisp white rounded card."""
    logo = prepare_brand_logo(logo_path, max_w=max_w, max_h=max_h, invert_to_white=False)
    if not logo:
        return 0, 0
    cw = logo.width + pad_x * 2
    ch = logo.height + pad_y * 2
    x, y = xy
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        [x + 6, y + 8, x + cw + 6, y + ch + 8],
        radius=radius,
        fill=(0, 0, 0, 175),
    )
    draw.rounded_rectangle(
        [x, y, x + cw, y + ch],
        radius=radius,
        fill=(255, 255, 255, 250),
        outline=(15, 23, 42, 230),
        width=4,
    )
    canvas.paste(logo, (x + pad_x, y + pad_y), logo)
    return cw, ch


def _draw_multicolor_fukuro_line(
    canvas: Image.Image,
    y: int,
    text: str,
    hl_word: str,
    max_w: int,
    base_size: int,
    font_path: Optional[str],
    font_index: int,
    theme: str = "red",
    center_x: Optional[int] = None,
    start_x: int = 56,
) -> None:
    """Render a giant Fukuro-moji line with 2-color contrast for mobile pop."""
    from veraxi_ymmp.graphics.thumbnail import fit_font_to_width

    if not text:
        return
    f, s = fit_font_to_width(text, base_size, max_w, font_path, font_index, hl_word=hl_word)
    sw = max(14, int(s * 0.13))

    if hl_word and hl_word in text:
        prefix, suffix = text.split(hl_word, 1)
        hl_top = (255, 244, 100, 255) if theme != "red" else (255, 75, 75, 255)
        hl_bot = (255, 138, 0, 255) if theme != "red" else (220, 38, 38, 255)
        parts = [
            (prefix, (255, 255, 255, 255), (225, 232, 242, 255)),
            (hl_word, hl_top, hl_bot),
            (suffix, (255, 255, 255, 255), (225, 232, 242, 255)),
        ]
    elif len(text) >= 4:
        split_idx = max(2, min(len(text) - 2, len(text) // 2))
        parts = [
            (text[:split_idx], (80, 255, 110, 255), (22, 195, 65, 255)),
            (text[split_idx:], (255, 244, 100, 255), (255, 145, 0, 255)),
        ]
    else:
        parts = [(text, (255, 244, 100, 255), (255, 138, 0, 255))]

    total_w = 0
    widths = []
    for seg, _, _ in parts:
        if seg:
            bb = f.getbbox(seg)
            w_seg = int(bb[2] - bb[0])
            widths.append(w_seg)
            total_w += w_seg + 8
        else:
            widths.append(0)
    total_w = max(0, total_w - 8)

    cur_x = (center_x - total_w // 2) if center_x is not None else start_x
    cur_x = max(32, cur_x)

    for (seg, top_c, bot_c), w_seg in zip(parts, widths):
        if not seg:
            continue
        draw_gradient_fukuro_text(
            canvas,
            (cur_x, y),
            seg,
            f,
            top_color=top_c,
            bottom_color=bot_c,
            outer_rim_color=(255, 255, 255, 235),
            stroke_w=sw,
            outer_rim_w=5,
        )
        cur_x += w_seg + 8


def _prepare_autopsy_canvas(w: int, h: int, theme: str, bg_str: Optional[str]) -> Image.Image:
    """Build full-bleed darkened corporate photo or dark purple/crimson aura backdrop."""
    if bg_str and Path(bg_str).exists():
        with Image.open(bg_str) as bg_raw:
            canvas = crop_portrait_focus(bg_raw, w, h, focus_y=0.42)
        canvas = ImageEnhance.Contrast(canvas).enhance(1.18)
        canvas = ImageEnhance.Color(canvas).enhance(0.85)
        canvas = ImageEnhance.Brightness(canvas).enhance(0.76)
        scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(scrim)
        for row in range(0, 260):
            sdraw.line([(0, row), (w, row)], fill=(6, 8, 14, int(190 * (1.0 - row / 260.0))))
        for row in range(int(h * 0.58), h):
            alpha = int(220 * ((row - int(h * 0.58)) / max(1, h - int(h * 0.58))))
            sdraw.line([(0, row), (w, row)], fill=(6, 8, 14, alpha))
        return Image.alpha_composite(canvas, scrim)
    danger = (220, 38, 38) if theme == "red" else (234, 179, 8)
    return create_editorial_backdrop(w, h, accent_rgb=(139, 92, 246), danger_rgb=danger)


def _place_autopsy_characters(canvas: Image.Image, config: Any, has_brand_logo: bool) -> None:
    """Composite primary and optional secondary bust-up reaction characters."""
    from veraxi_ymmp.graphics.thumbnail import resolve_character_face

    w = config.width
    char_name = getattr(config, "character", "ずんだもん") or "ずんだもん"
    char_emo = getattr(config, "emotion", "surprised") or "surprised"
    char_mouth = getattr(config, "mouth_open", True)
    char_path = resolve_character_face(char_name, char_emo, char_mouth)

    if char_path and char_path.exists():
        sticker = render_character_sticker(
            char_path,
            target_h=int(860 * getattr(config, "character_scale", 1.0)),
            stroke_width=16,
            flip=False,
        )
        if sticker:
            cx = min(w - sticker["width"] - 220, 1140)
            cy = 240
            canvas.paste(sticker["shadow"], (cx - 10, cy + 16), sticker["shadow"])
            canvas.paste(sticker["rim"], (cx, cy), sticker["rim"])
            canvas.paste(sticker["resized"], (cx, cy), sticker["resized"])

    if not has_brand_logo:
        sec_char = "四国めたん" if char_name != "四国めたん" else "ずんだもん"
        sec_path = resolve_character_face(sec_char, "sad", False)
        if sec_path and sec_path.exists():
            sec_sticker = render_character_sticker(sec_path, target_h=660, stroke_width=14, flip=True)
            if sec_sticker:
                sx, sy = 760, 350
                canvas.paste(sec_sticker["shadow"], (sx - 8, sy + 12), sec_sticker["shadow"])
                canvas.paste(sec_sticker["rim"], (sx, sy), sec_sticker["rim"])
                canvas.paste(sec_sticker["resized"], (sx, sy), sec_sticker["resized"])


def render_corporate_autopsy_layout(
    config: Any,
    font_path: Optional[str],
    font_index: int,
) -> Image.Image:
    """
    1M+ View Corporate Autopsy Layout:
    - Full-bleed darkened corporate photo (or dark purple/crimson aura)
    - Giant multi-color top title (full width)
    - Official colored brand logo in clean white rounded card
    - Dual bust-up reaction characters (keeping bottom-right dead-zone safe)
    - Giant bottom hook line (left-aligned, clearing timestamp dead-zone)
    """
    from veraxi_ymmp.graphics.thumbnail import fit_font_to_width

    w, h = config.width, config.height
    theme = str(getattr(config, "theme", "red") or "red").lower()
    canvas = _prepare_autopsy_canvas(w, h, theme, getattr(config, "bg_path", None))

    t1 = (getattr(config, "title_line1", "") or "").strip()
    hl = (getattr(config, "highlight_word", "") or "").strip()
    if t1:
        _draw_multicolor_fukuro_line(
            canvas, y=28, text=t1, hl_word=hl if hl in t1 else "",
            max_w=w - 100, base_size=195, font_path=font_path, font_index=font_index,
            theme=theme, center_x=w // 2,
        )

    cur_y = 265
    brand_str = getattr(config, "brand_logo_path", None)
    has_brand_logo = bool(brand_str and Path(brand_str).exists())
    if brand_str and Path(brand_str).exists():
        _, ch = _draw_white_logo_card(canvas, Path(brand_str), (64, cur_y), max_w=460, max_h=140)
        if ch:
            cur_y += ch + 22

    tag_text = (getattr(config, "eyebrow_text", "") or getattr(config, "badge", "") or "").strip()
    if tag_text:
        f_tag, _ = fit_font_to_width(tag_text, 52, 560, font_path, font_index)
        _draw_pill_tag(
            ImageDraw.Draw(canvas), (64, cur_y), tag_text, f_tag,
            bg_rgba=(220, 38, 38, 245) if theme == "red" else (15, 23, 42, 245),
            border_rgba=(255, 255, 255, 255), text_rgba=(255, 255, 255, 255),
        )

    _place_autopsy_characters(canvas, config, has_brand_logo)

    t2 = (getattr(config, "title_line2", "") or "").strip()
    if t2:
        _draw_multicolor_fukuro_line(
            canvas, y=830, text=t2, hl_word=hl if hl in t2 else "",
            max_w=1470, base_size=185, font_path=font_path, font_index=font_index,
            theme=theme, start_x=56,
        )
    return canvas


def _draw_triple_chevron(canvas: Image.Image, cx: int, cy: int) -> None:
    """Draw the 3-color >>> transition chevron across the center split."""
    draw = ImageDraw.Draw(canvas)
    colors = [
        (239, 68, 68, 255),    # Red
        (249, 115, 22, 255),   # Orange
        (250, 204, 21, 255),   # Yellow
    ]
    offsets = [-72, 0, 72]
    for dx, col in zip(offsets, colors):
        ox = cx + dx
        pts = [
            (ox - 46, cy - 82),
            (ox + 2, cy - 82),
            (ox + 54, cy),
            (ox + 2, cy + 82),
            (ox - 46, cy + 82),
            (ox + 6, cy),
        ]
        draw.polygon(pts, fill=col, outline=(5, 7, 11, 255), width=6)


def _prepare_split_panels(w: int, h: int, band_h: int, bg_str: Optional[str]) -> Image.Image:
    """Create the 2-panel Before/After base with top black header band and center divider."""
    mid_x = w // 2
    canvas = Image.new("RGBA", (w, h), (5, 7, 11, 255))
    if bg_str and Path(bg_str).exists():
        with Image.open(bg_str) as bg_raw:
            left_bg = crop_portrait_focus(bg_raw, mid_x, h - band_h, focus_y=0.45)
            right_bg = left_bg.copy()
        left_bg = ImageEnhance.Brightness(ImageEnhance.Color(left_bg).enhance(1.22)).enhance(1.12)
        right_bg = ImageEnhance.Brightness(ImageEnhance.Contrast(right_bg).enhance(1.28)).enhance(0.50)
    else:
        left_bg = Image.new("RGBA", (mid_x, h - band_h), (219, 234, 254, 255))
        right_bg = Image.new("RGBA", (mid_x, h - band_h), (42, 10, 62, 255))

    right_bg = Image.alpha_composite(right_bg, Image.new("RGBA", (mid_x, h - band_h), (88, 28, 135, 110)))
    canvas.paste(left_bg, (0, band_h))
    canvas.paste(right_bg, (mid_x, band_h))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, w, band_h], fill=(5, 7, 11, 255))
    draw.rectangle([mid_x - 4, band_h, mid_x + 4, h], fill=(5, 7, 11, 255))
    return canvas


def render_comic_split_layout(
    config: Any,
    font_path: Optional[str],
    font_index: int,
) -> Image.Image:
    """
    2.27M-View Before/After Split Layout (Native Pillow):
    - Top pitch-black band with crimson/white-rim title
    - Left bright panel + yellow stat pill + happy character + green speech bubble
    - Right dark purple/crimson panel + yellow stat pill + panicked character + red bubble
    - Center >>> triple chevron arrow
    """
    from veraxi_ymmp.graphics.thumbnail import fit_font_to_width, resolve_character_face

    w, h = config.width, config.height
    band_h, mid_x = 165, w // 2
    canvas = _prepare_split_panels(w, h, band_h, getattr(config, "bg_path", None))

    t1 = (getattr(config, "title_line1", "") or "").strip()
    if t1:
        f_top, s_top = fit_font_to_width(t1, 138, w - 120, font_path, font_index)
        tb = f_top.getbbox(t1)
        tx = max(40, (w - int(tb[2] - tb[0])) // 2)
        draw_gradient_fukuro_text(
            canvas, (tx, 14), t1, f_top,
            top_color=(255, 65, 65, 255), bottom_color=(185, 28, 28, 255),
            inner_stroke_color=(5, 7, 11, 255), outer_rim_color=(255, 255, 255, 255),
            stroke_w=max(10, int(s_top * 0.08)), outer_rim_w=6,
        )

    char_name = getattr(config, "character", "ずんだもん") or "ずんだもん"
    l_path = resolve_character_face(char_name, "happy", True)
    r_path = resolve_character_face(char_name, "sad", True) or resolve_character_face(char_name, "surprised", True)
    if l_path and l_path.exists():
        l_st = render_character_sticker(l_path, target_h=560, stroke_width=12, flip=False)
        if l_st:
            lx, ly = 24, h - l_st["height"] + 60
            canvas.paste(l_st["rim"], (lx, ly), l_st["rim"])
            canvas.paste(l_st["resized"], (lx, ly), l_st["resized"])
    if r_path and r_path.exists():
        r_st = render_character_sticker(r_path, target_h=520, stroke_width=12, flip=True)
        if r_st:
            rx, ry = min(w - r_st["width"] - 260, 1260), 340
            canvas.paste(r_st["rim"], (rx, ry), r_st["rim"])
            canvas.paste(r_st["resized"], (rx, ry), r_st["resized"])

    draw = ImageDraw.Draw(canvas)
    left_pill = (getattr(config, "eyebrow_text", "") or getattr(config, "badge", "") or "").strip()
    if left_pill:
        f_lp, _ = fit_font_to_width(left_pill, 52, mid_x - 90, font_path, font_index)
        _draw_pill_tag(draw, (32, band_h + 24), left_pill, f_lp, (250, 204, 21, 255), (5, 7, 11, 255), (15, 23, 42, 255))

    right_pill = (getattr(config, "stat_callout", "") or "").strip()
    if right_pill:
        f_rp, _ = fit_font_to_width(right_pill, 52, mid_x - 90, font_path, font_index)
        _draw_pill_tag(draw, (w - 600, band_h + 24), right_pill, f_rp, (250, 204, 21, 255), (5, 7, 11, 255), (15, 23, 42, 255), max_x=w - 32)

    left_bub = (getattr(config, "sub_hook", "") or "").strip()
    if left_bub:
        f_lb, _ = fit_font_to_width(left_bub, 48, 560, font_path, font_index)
        _draw_pill_tag(draw, (330, h - 145), left_bub, f_lb, (255, 255, 255, 255), (34, 197, 94, 255), (15, 23, 42, 255), radius=24, border_w=7, max_x=mid_x - 24)

    right_bub = (getattr(config, "title_line2", "") or "").strip()
    if right_bub:
        f_rb, _ = fit_font_to_width(right_bub, 50, 520, font_path, font_index)
        _draw_pill_tag(draw, (mid_x + 36, h - 145), right_bub, f_rb, (255, 255, 255, 255), (239, 68, 68, 255), (15, 23, 42, 255), radius=24, border_w=7, max_x=w - 370)

    _draw_triple_chevron(canvas, mid_x, band_h + (h - band_h) // 2)
    return canvas
