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
    draw.rounded_rectangle([52, 230, 1044, 633], radius=24, fill=(15, 23, 42, 70))
    draw.rounded_rectangle([44, 220, 1036, 625], radius=24, fill=(255, 253, 248, 252), outline=(30, 41, 59, 255), width=6)
    rib_col = (29, 78, 216, 255) if theme_color == ACCENT_BLUE else ((220, 38, 38, 255) if theme_color == ACCENT_RED else (15, 118, 110, 255))
    draw.rounded_rectangle([44, 220, 1036, 302], radius=24, fill=rib_col)
    draw.rectangle([44, 272, 1036, 302], fill=rib_col)
    draw.line([(44, 302), (1036, 302)], fill=(30, 41, 59, 255), width=5)
    draw.rounded_rectangle([44, 220, 1036, 625], radius=24, outline=(30, 41, 59, 255), width=6)

    rib_txt = title or hero_metric or step_tag
    f_rib = _fit_font(draw, rib_txt, _load_broll_font(44), max_width=940.0, base_size=44, min_size=28)
    draw.text((540, 261), rib_txt, font=f_rib, fill=(255, 255, 255, 255), anchor="mm")

    l_name, l_metric, l_sub, l_col = left_parsed
    r_name, r_metric, r_sub, r_col = right_parsed
    for bx1, bx2, bname, bmetric, bsub, raw_col in [
        (74, 524, l_name, l_metric, l_sub, l_col),
        (556, 1006, r_name, r_metric, r_sub, r_col),
    ]:
        bcol, bg_tint, txt_col = _light_card_colors(raw_col)
        cx = (bx1 + bx2) / 2
        inner_w = float(bx2 - bx1 - 24)
        draw.rounded_rectangle([bx1, 322, bx2, 598], radius=18, fill=bg_tint, outline=bcol, width=4)
        fn_name = _fit_font(draw, bname, _load_broll_font(38), max_width=inner_w, base_size=38, min_size=26)
        draw.text((cx, 368), bname, font=fn_name, fill=(30, 41, 59, 255), anchor="mm")
        m_txt = bmetric or bname
        fn_m = _fit_font(draw, m_txt, _load_broll_font(76), max_width=inner_w, base_size=76, min_size=42)
        draw.text((cx, 462), m_txt, font=fn_m, fill=txt_col, anchor="mm")
        if bsub:
            fn_s = _fit_font(draw, bsub, _load_broll_font(30), max_width=inner_w, base_size=30, min_size=24)
            draw.text((cx, 552), bsub, font=fn_s, fill=(51, 65, 85, 255), anchor="mm")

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
    draw.rounded_rectangle([52, 230, 1044, 623], radius=24, fill=(15, 23, 42, 70))
    draw.rounded_rectangle([44, 220, 1036, 615], radius=24, fill=(255, 253, 248, 252), outline=(30, 41, 59, 255), width=6)
    rib_col = (220, 38, 38, 255) if theme_color in (ACCENT_AMBER, ACCENT_RED) else (29, 78, 216, 255)
    draw.rounded_rectangle([44, 220, 1036, 302], radius=24, fill=rib_col)
    draw.rectangle([44, 272, 1036, 302], fill=rib_col)
    draw.line([(44, 302), (1036, 302)], fill=(30, 41, 59, 255), width=5)
    draw.rounded_rectangle([44, 220, 1036, 615], radius=24, outline=(30, 41, 59, 255), width=6)

    rib_txt = f"{title}　{step_tag}".strip() if step_tag else title
    f_rib = _fit_font(draw, rib_txt, _load_broll_font(42), max_width=940.0, base_size=42, min_size=28)
    draw.text((540, 261), rib_txt, font=f_rib, fill=(255, 255, 255, 255), anchor="mm")

    f_hero = _fit_font(draw, hero_metric, _load_broll_font(128), max_width=920.0, base_size=128, min_size=64)
    draw.text((540, 415), hero_metric, font=f_hero, fill=(17, 24, 39, 255), anchor="mm")

    pill_txt = status_pill or impact_text
    if pill_txt:
        f_pill = _fit_font(draw, pill_txt, _load_broll_font(42), max_width=880.0, base_size=42, min_size=28)
        draw.rounded_rectangle([80, 504, 1000, 586], radius=16, fill=(254, 243, 199, 255), outline=(217, 119, 6, 255), width=4)
        draw.text((540, 545), pill_txt, font=f_pill, fill=(180, 83, 9, 255), anchor="mm")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    logger.info("Saved: %s", out_path)
