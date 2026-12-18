"""Broadcast-style framing helpers for opaque B-roll photos in horizontal renders."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

_PHOTO_EXTS = {".jpg", ".jpeg", ".webp"}


def is_opaque_photo(path: Path) -> bool:
    """Return True for photographic B-roll assets that benefit from card framing."""
    name = path.name.lower()
    if any(k in name for k in ("slide_", "kw_", "card", "disclaimer", "fullbleed")):
        return False
    return path.suffix.lower() in _PHOTO_EXTS


def frame_photo_card(
    rgba: Image.Image,
    radius: int = 22,
    border_width: int = 4,
    shadow_pad: int = 26,
    shadow_offset_y: int = 10,
) -> Image.Image:
    """Wrap a photo in rounded corners, a subtle white border, and a soft drop shadow."""
    w, h = rgba.size
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)

    rounded = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rounded.paste(rgba, (0, 0), mask)

    border_draw = ImageDraw.Draw(rounded)
    border_draw.rounded_rectangle(
        [0, 0, w - 1, h - 1],
        radius=radius,
        outline=(255, 255, 255, 215),
        width=border_width,
    )

    cw = w + shadow_pad * 2
    ch = h + shadow_pad * 2 + shadow_offset_y
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow)
    s_draw.rounded_rectangle(
        [shadow_pad, shadow_pad + shadow_offset_y, shadow_pad + w - 1, shadow_pad + shadow_offset_y + h - 1],
        radius=radius,
        fill=(2, 6, 23, 155),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=14))

    canvas.alpha_composite(shadow)
    canvas.alpha_composite(rounded, (shadow_pad, shadow_pad))
    return canvas
