"""Vertical YouTube Shorts TV/news banner renderers for B-roll slides."""

from pathlib import Path
from typing import Any, Tuple, Union

from PIL import Image, ImageDraw, ImageFont

from veraxi_ymmp.core.logging import logger

ACCENT_BLUE = (56, 189, 248)
ACCENT_GREEN = (52, 211, 153)
ACCENT_AMBER = (251, 191, 36)
ACCENT_RED = (248, 113, 113)
VERTICAL_BROLL_WIDTH = 1080
VERTICAL_BROLL_HEIGHT = 720


def _load_broll_font(size: int, bold: bool = True) -> Any:
    """Load BIZ UDP Gothic font at a specific pixel size with fallback."""
    font_file = "BIZ-UDGothicB.ttc" if bold else "BIZ-UDGothicR.ttc"
    for idx in (1, None):
        try:
            return ImageFont.truetype(font_file, size, index=idx) if idx is not None else ImageFont.truetype(font_file, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    default_font: Any,
    max_width: float,
    base_size: int,
    min_size: int = 22,
    bold: bool = True,
) -> Any:
    """Automatically steps down font size if text width exceeds max_width."""
    if not text or max_width <= 0 or draw.textlength(text, font=default_font) <= max_width:
        return default_font
    sz = base_size - 2
    while sz >= min_size:
        cand = _load_broll_font(sz, bold=bold)
        if draw.textlength(text, font=cand) <= max_width:
            return cand
        sz -= 2
    return _load_broll_font(min_size, bold=bold)


def _light_card_colors(
    accent: Tuple[int, int, int],
) -> Tuple[Tuple[int, int, int, int], Tuple[int, int, int, int], Tuple[int, int, int, int]]:
    if accent == ACCENT_RED:
        return ((220, 38, 38, 255), (254, 242, 242, 255), (220, 38, 38, 255))
    if accent == ACCENT_GREEN:
        return ((5, 150, 105, 255), (236, 253, 245, 255), (4, 120, 87, 255))
    if accent == ACCENT_AMBER:
        return ((217, 119, 6, 255), (255, 251, 235, 255), (180, 83, 9, 255))
    return ((37, 99, 235, 255), (239, 246, 255, 255), (29, 78, 216, 255))


def render_vertical_clash_banner(
    out_path: Union[str, Path],
    title: str,
    step_tag: str,
    hero_metric: str,
    left_parsed: Tuple[str, str, str, Tuple[int, int, int]],
    right_parsed: Tuple[str, str, str, Tuple[int, int, int]],
    theme_color: Tuple[int, int, int],
) -> None:
    """Render a bright Shorts-safe TV-flipboard 2-column comparison banner."""
    img = Image.new("RGBA", (VERTICAL_BROLL_WIDTH, VERTICAL_BROLL_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([42, 40, 1048, 682], radius=26, fill=(15, 23, 42, 60))
    draw.rounded_rectangle([32, 30, 1040, 672], radius=26, fill=(255, 253, 248, 255), outline=(30, 41, 59, 255), width=6)
    rib_col = (29, 78, 216, 255) if theme_color == ACCENT_BLUE else ((220, 38, 38, 255) if theme_color == ACCENT_RED else (15, 118, 110, 255))
    draw.rounded_rectangle([32, 30, 1040, 130], radius=26, fill=rib_col)
    draw.rectangle([32, 95, 1040, 130], fill=rib_col)
    draw.line([(32, 130), (1040, 130)], fill=(30, 41, 59, 255), width=5)
    draw.rounded_rectangle([32, 30, 1040, 672], radius=26, outline=(30, 41, 59, 255), width=6)

    rib_txt = title or hero_metric or step_tag
    f_rib = _fit_font(draw, rib_txt, _load_broll_font(48), max_width=950.0, base_size=48, min_size=30)
    draw.text((536, 80), rib_txt, font=f_rib, fill=(255, 255, 255, 255), anchor="mm")

    l_name, l_metric, l_sub, l_col = left_parsed
    r_name, r_metric, r_sub, r_col = right_parsed
    for bx1, bx2, bname, bmetric, bsub, raw_col in [
        (60, 520, l_name, l_metric, l_sub, l_col),
        (552, 1012, r_name, r_metric, r_sub, r_col),
    ]:
        bcol, bg_tint, txt_col = _light_card_colors(raw_col)
        cx = (bx1 + bx2) / 2
        inner_w = float(bx2 - bx1 - 28)
        draw.rounded_rectangle([bx1, 154, bx2, 644], radius=20, fill=bg_tint, outline=bcol, width=5)
        fn_name = _fit_font(draw, bname, _load_broll_font(44), max_width=inner_w, base_size=44, min_size=30)
        draw.text((cx, 218), bname, font=fn_name, fill=(30, 41, 59, 255), anchor="mm")
        m_txt = bmetric or bname
        fn_m = _fit_font(draw, m_txt, _load_broll_font(92), max_width=inner_w, base_size=92, min_size=50)
        draw.text((cx, 376), m_txt, font=fn_m, fill=txt_col, anchor="mm")
        if bsub:
            fn_s = _fit_font(draw, bsub, _load_broll_font(38), max_width=inner_w, base_size=38, min_size=30)
            draw.text((cx, 545), bsub, font=fn_s, fill=(51, 65, 85, 255), anchor="mm")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    logger.info("Saved: %s", out_path)


def render_vertical_metric_banner(
    out_path: Union[str, Path],
    title: str,
    step_tag: str,
    hero_metric: str,
    status_pill: str,
    impact_text: str,
    theme_color: Tuple[int, int, int],
) -> None:
    """Render a bright Shorts-safe TV-flipboard single-metric banner."""
    img = Image.new("RGBA", (VERTICAL_BROLL_WIDTH, VERTICAL_BROLL_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([42, 40, 1048, 668], radius=26, fill=(15, 23, 42, 60))
    draw.rounded_rectangle([32, 30, 1040, 658], radius=26, fill=(255, 253, 248, 255), outline=(30, 41, 59, 255), width=6)
    rib_col = (220, 38, 38, 255) if theme_color in (ACCENT_AMBER, ACCENT_RED) else (29, 78, 216, 255)
    draw.rounded_rectangle([32, 30, 1040, 130], radius=26, fill=rib_col)
    draw.rectangle([32, 95, 1040, 130], fill=rib_col)
    draw.line([(32, 130), (1040, 130)], fill=(30, 41, 59, 255), width=5)
    draw.rounded_rectangle([32, 30, 1040, 658], radius=26, outline=(30, 41, 59, 255), width=6)

    rib_txt = f"{title}　{step_tag}".strip() if step_tag else title
    f_rib = _fit_font(draw, rib_txt, _load_broll_font(46), max_width=950.0, base_size=46, min_size=30)
    draw.text((536, 80), rib_txt, font=f_rib, fill=(255, 255, 255, 255), anchor="mm")

    f_hero = _fit_font(draw, hero_metric, _load_broll_font(148), max_width=920.0, base_size=148, min_size=72)
    draw.text((536, 336), hero_metric, font=f_hero, fill=(17, 24, 39, 255), anchor="mm")

    pill_txt = status_pill or impact_text
    if pill_txt:
        f_pill = _fit_font(draw, pill_txt, _load_broll_font(44), max_width=880.0, base_size=44, min_size=32)
        draw.rounded_rectangle([72, 490, 1000, 616], radius=18, fill=(254, 243, 199, 255), outline=(217, 119, 6, 255), width=5)
        draw.text((536, 553), pill_txt, font=f_pill, fill=(180, 83, 9, 255), anchor="mm")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    logger.info("Saved: %s", out_path)


def render_vertical_hook_banner(
    out_path: Union[str, Path],
    hook_text: str,
    image_path: Union[str, Path, None] = None,
    theme_color: Tuple[int, int, int] = ACCENT_RED,
) -> None:
    """Render a full-bleed 1080x1920 0-2s Shorts hook frame:
    100% sharp full-bleed background photo + thin translucent scrim behind text + 2-color bold hook type.
    """
    from PIL import ImageEnhance

    W, H = 1080, 1920
    canvas = Image.new("RGBA", (W, H), (15, 23, 42, 255))
    if image_path:
        src_p = Path(image_path)
        if src_p.exists():
            try:
                src = Image.open(src_p).convert("RGBA")
                scale = max(W / src.width, H / src.height)
                nw, nh = int(src.width * scale + 0.5), int(src.height * scale + 0.5)
                resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
                left = max(0, (nw - W) // 2)
                top = max(0, (nh - H) // 2)
                canvas = resized.crop((left, top, left + W, top + H))
                canvas = ImageEnhance.Contrast(canvas).enhance(1.06)
            except Exception as exc:
                logger.warning("Failed to load hook background %s: %s", src_p, exc)

    # Subtle top & bottom gradients for mobile status-bar and subtitle legibility
    scrim = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)
    for y in range(0, 200):
        alpha = int(135 * (1.0 - y / 200.0))
        sdraw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    for y in range(H - 380, H):
        alpha = int(145 * ((y - (H - 380)) / 380.0))
        sdraw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    canvas = Image.alpha_composite(canvas, scrim)

    raw_txt = (hook_text or "").strip()
    if raw_txt:
        if "\n" in raw_txt:
            lines = [ln.strip() for ln in raw_txt.splitlines() if ln.strip()]
        else:
            lines = [raw_txt[i : i + 7] for i in range(0, len(raw_txt), 7)][:4]
        lines = lines[:4]
        n = len(lines)

        draw_probe = ImageDraw.Draw(canvas)
        chosen_sz = 122 if n <= 3 else 104
        while chosen_sz > 62:
            f_test = _load_broll_font(chosen_sz, bold=True)
            if all(draw_probe.textlength(ln, font=f_test) <= 960.0 for ln in lines):
                break
            chosen_sz -= 4
        f_hook = _load_broll_font(chosen_sz, bold=True)

        line_h = int(chosen_sz * 1.26)
        total_txt_h = line_h * n
        center_y = 760
        band_pad = 54
        band_top = max(200, center_y - total_txt_h // 2 - band_pad)
        band_bottom = min(H - 420, center_y + total_txt_h // 2 + band_pad)

        # Thin translucent feathered scrim behind text only (photo stays sharp & visible)
        feather = 64
        max_scrim_alpha = 160
        band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bdraw = ImageDraw.Draw(band)
        bdraw.rectangle([0, band_top, W, band_bottom], fill=(0, 0, 0, max_scrim_alpha))
        for i in range(feather):
            alpha = int(max_scrim_alpha * ((i + 1) / float(feather + 1)) ** 1.3)
            bdraw.line([(0, band_top - feather + i), (W, band_top - feather + i)], fill=(0, 0, 0, alpha))
            bdraw.line([(0, band_bottom + feather - 1 - i), (W, band_bottom + feather - 1 - i)], fill=(0, 0, 0, alpha))
        canvas = Image.alpha_composite(canvas, band)
        draw = ImageDraw.Draw(canvas)

        yellow = (255, 224, 32, 255)
        white = (255, 255, 255, 255)
        accent = yellow if theme_color in (ACCENT_AMBER, ACCENT_RED, ACCENT_BLUE) else white
        start_y = center_y - total_txt_h // 2 + line_h // 2

        for idx, ln in enumerate(lines):
            cy = start_y + idx * line_h
            fill_col = accent if (n == 1 or idx % 2 == 1) else white
            draw.text((544, cy + 6), ln, font=f_hook, fill=(0, 0, 0, 175), anchor="mm")
            draw.text(
                (540, cy),
                ln,
                font=f_hook,
                fill=fill_col,
                anchor="mm",
                stroke_width=10,
                stroke_fill=(0, 0, 0, 255),
            )

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    logger.info("Saved full-bleed Shorts hook: %s", out_path)


def render_vertical_photo_beat(
    out_path: Union[str, Path],
    image_path: Union[str, Path, None] = None,
    caption_badge: str = "",
    theme_color: Tuple[int, int, int] = ACCENT_RED,
    zoom_crop: float = 1.0,
) -> None:
    """Render a 1080x720 Shorts middle-band real-photo beat card with 1 giant punchy badge."""
    W, H = VERTICAL_BROLL_WIDTH, VERTICAL_BROLL_HEIGHT
    x1, y1, x2, y2 = 32, 24, 1048, 696
    cw, ch = x2 - x1, y2 - y1

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([x1 + 10, y1 + 10, x2 + 8, y2 + 8], radius=24, fill=(15, 23, 42, 65))

    photo_layer = Image.new("RGBA", (cw, ch), (30, 41, 59, 255))
    if image_path:
        src_p = Path(image_path)
        if src_p.exists():
            try:
                src = Image.open(src_p).convert("RGBA")
                scale = max(cw / src.width, ch / src.height) * max(1.0, float(zoom_crop))
                nw, nh = int(src.width * scale + 0.5), int(src.height * scale + 0.5)
                resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
                left = max(0, (nw - cw) // 2)
                top = max(0, (nh - ch) // 2)
                photo_layer = resized.crop((left, top, left + cw, top + ch))
            except Exception as exc:
                logger.warning("Failed to load photo beat %s: %s", src_p, exc)

    # Bottom gradient inside photo for badge legibility
    badge = (caption_badge or "").strip()
    if badge:
        scrim = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(scrim)
        for y in range(ch - 180, ch):
            alpha = int(190 * ((y - (ch - 180)) / 180.0))
            sdraw.line([(0, y), (cw, y)], fill=(0, 0, 0, alpha))
        photo_layer = Image.alpha_composite(photo_layer, scrim)

    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, cw, ch], radius=24, fill=255)
    img.paste(photo_layer, (x1, y1), mask)

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([x1, y1, x2, y2], radius=24, outline=(30, 41, 59, 255), width=6)

    if badge:
        pill_col = (220, 38, 38, 245) if theme_color in (ACCENT_AMBER, ACCENT_RED) else ((29, 78, 216, 245) if theme_color == ACCENT_BLUE else (5, 150, 105, 245))
        f_badge = _fit_font(draw, badge, _load_broll_font(54), max_width=880.0, base_size=54, min_size=34)
        tw = draw.textlength(badge, font=f_badge)
        px1 = max(x1 + 32, int(540 - tw / 2 - 42))
        px2 = min(x2 - 32, int(540 + tw / 2 + 42))
        draw.rounded_rectangle([px1, y2 - 118, px2, y2 - 26], radius=18, fill=pill_col, outline=(255, 255, 255, 235), width=4)
        draw.text((540, y2 - 72), badge, font=f_badge, fill=(255, 255, 255, 255), anchor="mm")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    logger.info("Saved Shorts photo beat: %s", out_path)


def dispatch_vertical_special_slide(
    stype: str,
    spec: dict,
    dest: Path,
    proj_dir: Path,
    theme_color: Tuple[int, int, int],
) -> None:
    """Render vertical-only special slides (hook, photo_beat) from a manifest spec."""
    raw_img = spec.get("image_path") or spec.get("image") or spec.get("asset") or ""
    resolved_img = Path(str(raw_img)) if raw_img else None
    if resolved_img is not None and not resolved_img.is_absolute():
        resolved_img = proj_dir / resolved_img
    if stype in ("hook", "shorts_hook"):
        render_vertical_hook_banner(
            out_path=dest,
            hook_text=str(spec.get("hook_text") or spec.get("title") or spec.get("hero_metric") or ""),
            image_path=resolved_img,
            theme_color=theme_color,
        )
    else:
        render_vertical_photo_beat(
            out_path=dest,
            image_path=resolved_img,
            caption_badge=str(spec.get("caption_badge") or spec.get("badge") or spec.get("title") or spec.get("hero_metric") or ""),
            theme_color=theme_color,
            zoom_crop=float(spec.get("zoom_crop", 1.0)),
        )
