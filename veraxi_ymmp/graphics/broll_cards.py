"""Dual-Combatant Clash Board renderer for veraxi_ymmp (16:9 & 9:16)."""
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from PIL import Image, ImageDraw

from veraxi_ymmp.core.logging import logger
from veraxi_ymmp.graphics.broll_shorts import (
    _fit_font,
    _light_card_colors,
    _load_broll_font,
    render_vertical_clash_banner,
)

ACCENT_BLUE = (29, 78, 216)
ACCENT_GREEN = (5, 150, 105)
ACCENT_AMBER = (217, 119, 6)
ACCENT_RED = (220, 38, 38)


def _parse_clash_entity(
    e: Any, def_col: Tuple[int, int, int], resolve_color_fn: Any
) -> Tuple[str, str, str, Tuple[int, int, int]]:
    if isinstance(e, dict):
        return (
            str(e.get("name") or e.get("title") or ""),
            str(e.get("metric") or e.get("value") or ""),
            str(e.get("sub") or e.get("note") or ""),
            resolve_color_fn(e.get("color") or def_col),
        )
    if isinstance(e, (list, tuple)):
        n = str(e[0]) if len(e) > 0 else ""
        m = str(e[1]) if len(e) > 1 else ""
        s = str(e[2]) if len(e) > 2 and isinstance(e[2], str) else ""
        c = resolve_color_fn(e[-1]) if len(e) >= 3 and not isinstance(e[-1], str) else def_col
        return (n, m, s, c)
    s_val = str(e).strip()
    m_match = re.search(r"^(.+?)([\d,\.]+[億万千兆]?ドル?.*)$", s_val)
    if m_match:
        return (m_match.group(1).strip(), m_match.group(2).strip(), "", def_col)
    return (s_val, "", "", def_col)


def _draw_clash_side_card(
    draw: ImageDraw.ImageDraw,
    cx1: int,
    cx2: int,
    content_top: int,
    content_bot: int,
    cname: str,
    crows: List[Tuple[str, str, Optional[float]]],
    csub: str,
    raw_col: Tuple[int, int, int],
    row_max_vals: List[float],
    wrap_ja_fn: Any,
) -> None:
    bcol, bg_tint, txt_col = _light_card_colors(raw_col)
    inner_w = float(cx2 - cx1 - 56)
    draw.rounded_rectangle([cx1, content_top, cx2, content_bot], radius=20, fill=bg_tint, outline=bcol, width=4)
    draw.rounded_rectangle([cx1, content_top, cx2, content_top + 64], radius=20, fill=bcol)
    draw.rectangle([cx1, content_top + 36, cx2, content_top + 64], fill=bcol)

    fn_name = _fit_font(draw, cname, _load_broll_font(34), max_width=inner_w, base_size=34, min_size=22)
    draw.text(((cx1 + cx2) / 2, content_top + 32), cname, font=fn_name, fill=(255, 255, 255, 255), anchor="mm")

    body_top = content_top + 84
    body_bot = content_bot - (54 if csub else 20)
    avail_h = max(120, body_bot - body_top)

    if any(r[2] is not None for r in crows):
        slot_h = avail_h // max(1, len(crows))
        for idx, (lbl, val_str, num_val) in enumerate(crows[:3]):
            ry = body_top + idx * slot_h + slot_h // 2 - (12 if num_val is not None else 0)
            if lbl:
                f_lbl = _fit_font(draw, lbl, _load_broll_font(26), max_width=140.0, base_size=26, min_size=20)
                draw.text((cx1 + 28, ry), lbl, font=f_lbl, fill=(51, 65, 85, 255), anchor="lm")
                val_x, val_max_w = cx1 + 170, float(cx2 - (cx1 + 170) - 28)
            else:
                val_x, val_max_w = cx1 + 28, inner_w
            is_neg = num_val is not None and num_val < 0
            val_col = (220, 38, 38, 255) if is_neg else txt_col
            f_val = _fit_font(draw, val_str, _load_broll_font(56), max_width=val_max_w, base_size=56, min_size=28)
            draw.text((val_x, ry), val_str, font=f_val, fill=val_col, anchor="lm")
            if num_val is not None:
                bar_y, bar_w_full = ry + 42, cx2 - cx1 - 56
                draw.rounded_rectangle([cx1 + 28, bar_y, cx1 + 28 + bar_w_full, bar_y + 18], radius=9, fill=(226, 232, 240, 255))
                ratio = min(1.0, max(0.04, abs(num_val) / row_max_vals[idx]))
                fill_w = max(18, int(bar_w_full * ratio))
                draw.rounded_rectangle([cx1 + 28, bar_y, cx1 + 28 + fill_w, bar_y + 18], radius=9, fill=(220, 38, 38, 255) if is_neg else bcol)
    else:
        full_txt = " / ".join(r[1] for r in crows) if crows else cname
        f_txt = _load_broll_font(34)
        lines = wrap_ja_fn(draw, full_txt, f_txt, inner_w)
        if len(lines) > 4:
            f_txt = _load_broll_font(28)
            lines = wrap_ja_fn(draw, full_txt, f_txt, inner_w)
        line_h = 46
        start_y = body_top + max(0, (avail_h - len(lines) * line_h) // 2) + line_h // 2
        for li, line in enumerate(lines[:5]):
            draw.text(((cx1 + cx2) / 2, start_y + li * line_h), line, font=f_txt, fill=(30, 41, 59, 255), anchor="mm")

    if csub:
        f_sub = _fit_font(draw, csub, _load_broll_font(24), max_width=inner_w, base_size=24, min_size=18)
        draw.text(((cx1 + cx2) / 2, content_bot - 26), csub, font=f_sub, fill=(71, 85, 105, 255), anchor="mm")


def render_clash_slide(
    out_path: Union[str, Path],
    title: str,
    step_tag: str,
    hero_metric: str,
    left_entity: Union[Tuple[str, str, Any], Dict[str, Any], str],
    right_entity: Union[Tuple[str, str, Any], Dict[str, Any], str],
    impact_tag: str = "リスク",
    impact_text: str = "",
    theme_color: Tuple[int, int, int] = ACCENT_AMBER,
    is_vertical: bool = False,
    show_vs: Optional[bool] = None,
) -> None:
    """Renders a High-Contrast Dual Combatant Clash Board (16:9 & 9:16)."""
    from veraxi_ymmp.graphics.broll import (
        MAX_SLIDE_CHARS, _format_jp_metric_token, _is_actual_vs_comparison,
        _wrap_ja_lines, check_cognitive_load, resolve_color,
    )

    l_name, l_metric, l_sub, l_col = _parse_clash_entity(left_entity, ACCENT_AMBER, resolve_color)
    r_name, r_metric, r_sub, r_col = _parse_clash_entity(right_entity, ACCENT_BLUE, resolve_color)

    if is_vertical:
        render_vertical_clash_banner(
            out_path=out_path, title=title, step_tag=step_tag, hero_metric=hero_metric,
            left_parsed=(l_name, l_metric, l_sub, l_col), right_parsed=(r_name, r_metric, r_sub, r_col),
            theme_color=theme_color,
        )
        return

    check_cognitive_load(
        title, [title, step_tag, hero_metric, l_name, l_metric, l_sub, r_name, r_metric, r_sub, impact_tag, impact_text],
        max_chars=MAX_SLIDE_CHARS + 25, max_elements=12,
    )

    W, H = 1400, 720
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bx1, by1, bx2, by2 = 30, 18, 1370, 702
    draw.rounded_rectangle([bx1 + 8, by1 + 10, bx2 + 8, by2 + 10], radius=28, fill=(15, 23, 42, 75))
    draw.rounded_rectangle([bx1, by1, bx2, by2], radius=28, fill=(255, 253, 248, 250), outline=(30, 41, 59, 255), width=5)

    rib_col = (
        (5, 150, 105, 255) if theme_color == ACCENT_GREEN
        else ((220, 38, 38, 255) if theme_color == ACCENT_RED else ((217, 119, 6, 255) if theme_color == ACCENT_AMBER else (29, 78, 216, 255)))
    )
    rib_h = 104
    draw.rounded_rectangle([bx1, by1, bx2, by1 + rib_h], radius=28, fill=rib_col)
    draw.rectangle([bx1, by1 + rib_h - 32, bx2, by1 + rib_h], fill=rib_col)
    draw.line([(bx1, by1 + rib_h), (bx2, by1 + rib_h)], fill=(30, 41, 59, 255), width=4)
    draw.rounded_rectangle([bx1, by1, bx2, by2], radius=28, outline=(30, 41, 59, 255), width=5)

    rib_txt = title or hero_metric or step_tag
    if step_tag and step_tag not in rib_txt:
        rib_txt = f"【{step_tag}】{rib_txt}"
    f_rib = _fit_font(draw, rib_txt, _load_broll_font(42), max_width=1240.0, base_size=42, min_size=26)
    draw.text(((bx1 + bx2) / 2, by1 + rib_h / 2), rib_txt, font=f_rib, fill=(255, 255, 255, 255), anchor="mm")

    content_top = by1 + rib_h + 24
    if bool(hero_metric and hero_metric.strip() != title.strip()):
        f_hero = _fit_font(draw, hero_metric, _load_broll_font(38), max_width=1240.0, base_size=38, min_size=24)
        draw.text(((bx1 + bx2) / 2, content_top + 22), hero_metric, font=f_hero, fill=(30, 41, 59, 255), anchor="mm")
        content_top += 54

    content_bot, pad_x, split_gap = by2 - (104 if impact_text else 24), 60, 56
    card_w = (bx2 - bx1 - pad_x * 2 - split_gap) // 2
    left_cx1, left_cx2 = bx1 + pad_x, bx1 + pad_x + card_w
    right_cx1, right_cx2 = left_cx2 + split_gap, bx2 - pad_x

    l_rows = [_format_jp_metric_token(p) for p in (l_metric or l_name).split("/") if p.strip()]
    r_rows = [_format_jp_metric_token(p) for p in (r_metric or r_name).split("/") if p.strip()]
    row_max_vals: List[float] = []
    for idx in range(max(len(l_rows), len(r_rows))):
        l_val = l_rows[idx][2] if idx < len(l_rows) else None
        r_val = r_rows[idx][2] if idx < len(r_rows) else None
        row_max_vals.append(max(abs(l_val) if l_val is not None else 0.0, abs(r_val) if r_val is not None else 0.0, 1e-6))

    for cx1, cx2, cname, crows, csub, raw_col in [
        (left_cx1, left_cx2, l_name, l_rows, l_sub, l_col),
        (right_cx1, right_cx2, r_name, r_rows, r_sub, r_col),
    ]:
        _draw_clash_side_card(draw, cx1, cx2, content_top, content_bot, cname, crows, csub, raw_col, row_max_vals, _wrap_ja_lines)

    if _is_actual_vs_comparison(title, hero_metric, show_vs):
        vs_cx, vs_cy = (left_cx2 + right_cx1) // 2, (content_top + content_bot) // 2
        draw.ellipse([vs_cx - 36, vs_cy - 36, vs_cx + 36, vs_cy + 36], fill=(220, 38, 38, 255), outline=(255, 255, 255, 255), width=4)
        draw.text((vs_cx, vs_cy), "VS", font=_load_broll_font(30), fill=(255, 255, 255, 255), anchor="mm")

    if impact_text:
        bot_y1, bot_y2 = by2 - 84, by2 - 20
        draw.rounded_rectangle([bx1 + pad_x, bot_y1, bx2 - pad_x, bot_y2], radius=14, fill=(254, 243, 199, 255), outline=(217, 119, 6, 255), width=3)
        f_imp = _fit_font(draw, impact_text, _load_broll_font(28), max_width=float(bx2 - bx1 - pad_x * 2 - 48), base_size=28, min_size=20)
        draw.text(((bx1 + bx2) / 2, (bot_y1 + bot_y2) / 2), impact_text, font=f_imp, fill=(146, 64, 14, 255), anchor="mm")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    logger.info("Saved: %s", out_path)
