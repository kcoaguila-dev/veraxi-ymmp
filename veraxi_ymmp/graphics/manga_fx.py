"""
Programmatic manga visual effects for Veraxi YMMP.

Provides zero-AI-generation, PIL-native visual variety layers:
- Radial manga speed lines (集中線 / shuchusen) for high-impact cuts
- Rotated manga reaction stamps (衝撃！, 炎上！, 正気！？, 激震！)
- Framed or transparent NPC/prop cutout cards (npc_image slot)
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from veraxi_ymmp.graphics.typography import get_speech_font


def render_speed_lines_overlay(
    canvas_size: Tuple[int, int] = (1920, 1080),
    center: Optional[Tuple[float, float]] = None,
    line_color: Tuple[int, int, int, int] = (255, 255, 255, 195),
    accent_color: Tuple[int, int, int, int] = (251, 191, 36, 150),
    num_lines: int = 76,
    inner_radius: float = 340.0,
) -> Image.Image:
    """
    Render crisp radial manga speed lines (集中線) radiating from ``center``
    while keeping an inner elliptical clear zone around the focal subject.
    """
    w, h = canvas_size
    cx, cy = center if center is not None else (w * 0.5, h * 0.48)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    outer_r = math.hypot(max(cx, w - cx), max(cy, h - cy)) + 80.0
    step = (2.0 * math.pi) / max(1, num_lines)

    for i in range(num_lines):
        angle = i * step + ((i % 3) - 1) * (step * 0.14)
        # Vary inner start radius and angular thickness deterministically
        r_in = inner_radius + ((i * 37) % 130)
        half_ang = 0.011 + (0.008 if i % 4 == 0 else 0.0)
        col = accent_color if i % 5 == 0 else line_color

        x_in = cx + r_in * math.cos(angle)
        y_in = cy + r_in * math.sin(angle)
        x_out1 = cx + outer_r * math.cos(angle - half_ang)
        y_out1 = cy + outer_r * math.sin(angle - half_ang)
        x_out2 = cx + outer_r * math.cos(angle + half_ang)
        y_out2 = cy + outer_r * math.sin(angle + half_ang)

        draw.polygon([(x_in, y_in), (x_out1, y_out1), (x_out2, y_out2)], fill=col)

    return img


def pick_manga_stamp(
    text: str,
    emotion: str = "neutral",
    sfx: Optional[str] = None,
) -> Optional[Tuple[str, Tuple[int, int, int, int]]]:
    """
    Select a punchy manga impact stamp label and color based on dialogue text,
    speaker emotion, and SFX cue. Returns None when no stamp is warranted.
    """
    if any(k in text for k in ("炎上", "中止", "転売", "不買", "批判")):
        return ("炎上！", (220, 38, 38, 255))
    if any(k in text for k in ("うそ", "正気", "あり得", "本末転倒", "！？", "!?")):
        return ("正気！？", (245, 158, 11, 255))
    if any(k in text for k in ("減益", "赤字", "暴落", "損失", "吹き飛", "減損", "５億円")):
        return ("激震！", (234, 88, 12, 255))

    sfx_low = (sfx or "").lower()
    if any(k in sfx_low for k in ("don", "impact")) or emotion in ("surprised", "angry", "scared"):
        return ("衝撃！", (239, 68, 68, 255))

    return None


def render_manga_stamp(
    label: str,
    color: Tuple[int, int, int, int] = (239, 68, 68, 255),
    angle: float = -7.0,
    font_size: int = 58,
) -> Image.Image:
    """
    Render a tilted high-contrast manga impact stamp badge with dark outer frame,
    white inner border, and drop shadow.
    """
    font = get_speech_font(font_size)
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bbox = dummy.textbbox((0, 0), label, font=font)
    tw = int(bbox[2] - bbox[0])
    th = int(bbox[3] - bbox[1])

    pad_x, pad_y = 34, 22
    bw, bh = tw + pad_x * 2, th + pad_y * 2
    badge = Image.new("RGBA", (bw + 24, bh + 24), (0, 0, 0, 0))

    # Drop shadow
    shadow = Image.new("RGBA", badge.size, (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow)
    s_draw.rounded_rectangle([14, 16, bw + 14, bh + 16], radius=16, fill=(0, 0, 0, 145))
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    badge.alpha_composite(shadow)

    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle(
        [8, 8, bw + 8, bh + 8],
        radius=16,
        fill=color,
        outline=(255, 255, 255, 255),
        width=6,
    )
    tx = 8 + (bw - tw) / 2 - bbox[0]
    ty = 8 + (bh - th) / 2 - bbox[1]
    draw.text(
        (tx, ty),
        label,
        font=font,
        fill=(255, 255, 255, 255),
        stroke_width=6,
        stroke_fill=(15, 23, 42, 255),
    )

    return badge.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)


def render_npc_prop_card(
    img_path: Path,
    max_size: Tuple[int, int] = (460, 420),
) -> Optional[Image.Image]:
    """
    Load an NPC or prop image for overlay. Transparent cutouts keep their alpha
    with a subtle shadow; opaque images receive a clean rounded card frame.
    """
    if not img_path.exists():
        return None

    with Image.open(img_path) as im:
        rgba = im.convert("RGBA")

    iw, ih = rgba.size
    if iw <= 0 or ih <= 0:
        return None

    scale = min(max_size[0] / float(iw), max_size[1] / float(ih))
    nw = max(1, int(round(iw * scale)))
    nh = max(1, int(round(ih * scale)))
    resized = rgba.resize((nw, nh), Image.Resampling.LANCZOS)

    alpha_extrema = resized.getchannel("A").getextrema()
    min_alpha = alpha_extrema[0] if isinstance(alpha_extrema[0], (int, float)) else alpha_extrema[0][0]
    has_transparency = min_alpha < 245

    pad = 18
    out = Image.new("RGBA", (nw + pad * 2, nh + pad * 2), (0, 0, 0, 0))
    if has_transparency:
        shadow = Image.new("RGBA", out.size, (0, 0, 0, 0))
        alpha_mask = resized.getchannel("A")
        dark = Image.new("RGBA", resized.size, (0, 0, 0, 120))
        shadow.paste(dark, (pad + 4, pad + 6), mask=alpha_mask)
        shadow = shadow.filter(ImageFilter.GaussianBlur(6))
        out.alpha_composite(shadow)
        out.alpha_composite(resized, dest=(pad, pad))
        return out

    # Opaque asset: wrap in a crisp rounded card with border and shadow
    shadow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow)
    s_draw.rounded_rectangle([pad + 4, pad + 6, pad + nw + 4, pad + nh + 6], radius=18, fill=(0, 0, 0, 130))
    shadow = shadow.filter(ImageFilter.GaussianBlur(7))
    out.alpha_composite(shadow)

    mask = Image.new("L", (nw, nh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, nw - 1, nh - 1], radius=16, fill=255)
    out.paste(resized, (pad, pad), mask=mask)
    ImageDraw.Draw(out).rounded_rectangle(
        [pad, pad, pad + nw - 1, pad + nh - 1],
        radius=16,
        outline=(255, 255, 255, 240),
        width=5,
    )
    return out


def dim_character_sprite(rgba: Image.Image, factor: float = 0.72) -> Image.Image:
    """Dim RGB brightness of an inactive speaker sprite while preserving alpha."""
    base = rgba.convert("RGBA")
    r, g, b, a = base.split()
    rgb = Image.merge("RGB", (r, g, b))
    dim_rgb = ImageEnhance.Brightness(rgb).enhance(factor)
    dr, dg, db = dim_rgb.split()
    return Image.merge("RGBA", (dr, dg, db, a))


def build_pop_in_frames(
    overlay: Image.Image,
    base_x: int,
    base_y: int,
    start_t: float,
    end_t: float,
) -> List[Tuple[Image.Image, int, int, float, float]]:
    """Build a 3-step springy pop-in (0.84 -> 1.04 -> 1.00) for stamps and prop cards."""
    dur = end_t - start_t
    if dur < 0.35:
        return [(overlay, base_x, base_y, start_t, end_t)]
    ow, oh = overlay.size
    cx = base_x + ow // 2
    cy = base_y + oh // 2
    steps: List[Tuple[float, float, float]] = [
        (0.84, start_t, start_t + 0.06),
        (1.04, start_t + 0.06, start_t + 0.12),
    ]
    events: List[Tuple[Image.Image, int, int, float, float]] = []
    for sc, s_t, e_t in steps:
        nw = max(1, int(round(ow * sc)))
        nh = max(1, int(round(oh * sc)))
        scaled = overlay.resize((nw, nh), Image.Resampling.BILINEAR)
        events.append((scaled, cx - nw // 2, cy - nh // 2, s_t, e_t))
    events.append((overlay, base_x, base_y, start_t + 0.12, end_t))
    return events


def build_slide_motion_frames(
    slide: Image.Image,
    base_x: int,
    base_y: int,
    start_t: float,
    end_t: float,
    is_bg: bool,
) -> List[Tuple[Image.Image, int, int, float, float, bool]]:
    """Add entrance pop-in (0.95 -> 1.00) and periodic optical motion every ~3.8s on long B-roll holds."""
    dur = end_t - start_t
    if is_bg or dur < 1.0:
        return [(slide, base_x, base_y, start_t, end_t, is_bg)]
    ow, oh = slide.size
    cx = base_x + ow // 2
    cy = base_y + oh // 2
    nw_in = max(1, int(round(ow * 0.95)))
    nh_in = max(1, int(round(oh * 0.95)))
    pop_in = slide.resize((nw_in, nh_in), Image.Resampling.BILINEAR)
    events: List[Tuple[Image.Image, int, int, float, float, bool]] = [
        (pop_in, cx - nw_in // 2, cy - nh_in // 2, start_t, start_t + 0.07, is_bg),
    ]
    if dur < 3.2:
        events.append((slide, base_x, base_y, start_t + 0.07, end_t, is_bg))
        return events

    # Build cached zoom variants to keep long holds visually alive every ~3.8s
    zoom_cycle = (1.0, 1.028, 1.012, 1.042)
    variant_cache: dict[float, Tuple[Image.Image, int, int]] = {1.0: (slide, base_x, base_y)}
    for sc in zoom_cycle[1:]:
        nw_z = max(1, int(round(ow * sc)))
        nh_z = max(1, int(round(oh * sc)))
        im_z = slide.resize((nw_z, nh_z), Image.Resampling.BILINEAR)
        variant_cache[sc] = (im_z, cx - nw_z // 2, cy - nh_z // 2)

    cur_t = start_t + 0.07
    step_idx = 0
    first_hold = 2.2
    while cur_t < end_t - 0.05:
        seg_dur = first_hold if step_idx == 0 else 3.8
        next_t = min(end_t, cur_t + seg_dur)
        sc = zoom_cycle[step_idx % len(zoom_cycle)]
        im_v, vx, vy = variant_cache[sc]
        events.append((im_v, vx, vy, cur_t, next_t, is_bg))
        cur_t = next_t
        step_idx += 1
    return events
