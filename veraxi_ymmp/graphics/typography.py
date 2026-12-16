"""
Typography and plate rendering utilities for Veraxi YMMP.

Provides a single source of truth for:
- Japanese semantic line wrapping (BudouX + Kinsoku Shori + 2-line balancing)
- Character theme colors
- System font loading for subtitles/speech plates
- Speech plate geometry calculations and PIL rendering
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Union
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from veraxi_ymmp.core.constants import DEFAULT_SUBTITLE_CENTER_Y

FontType = Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]

_budoux_parser: Any = None


def _get_budoux_parser() -> Any:
    """Lazily load and cache the BudouX Japanese parser."""
    global _budoux_parser
    if _budoux_parser is None:
        try:
            import budoux

            _budoux_parser = budoux.load_default_japanese_parser()
        except Exception:
            _budoux_parser = False
    return _budoux_parser if _budoux_parser is not False else None


def wrap_japanese(text: str, width: int = 20) -> str:
    """
    Wraps Japanese text cleanly using BudouX semantic phrase segmentation,
    unbreakable token protection, Kinsoku Shori (forbidden line start/end rules),
    and 2-line length balancing.

    Guarantees:
    - Numbers and units (e.g. 100, 100ドル, 4.0%, 5000億) are NEVER split across lines.
    - English words and acronyms (e.g. ROI, AI, GPU) are kept unbroken.
    - If text fits in 2 lines, divides at the most balanced phrase boundary.
    - Strict Japanese Kinsoku Shori (never starts line with punct, never ends line with opening bracket).
    """
    if not text:
        return ""
    if len(text) <= width:
        return text

    parser = _get_budoux_parser()
    if parser is not None:
        raw_chunks = parser.parse(text)
    else:
        import re

        # Fallback regex that treats alphanumeric/numbers + units as atomic tokens
        # and segments Japanese text at natural particle/clausal boundaries
        pattern = (
            r"[0-9０-９]+(?:[.,．][0-9０-９]+)*[%％ドル円バレル万億兆人個点]*"
            r"|[a-zA-Z]+"
            r"|[一-龥ぁ-んァ-ヶー]*?(?:は|が|を|に|で|と|の|も|へ|から|より|まで|など|て|ば)"
            r"|[一-龥ぁ-んァ-ヶー]+"
            r"|[、。！？!?…]+"
            r"|\s+|."
        )
        raw_chunks = [m.group(0) for m in re.finditer(pattern, text) if m.group(0)]

    if not raw_chunks:
        return text

    # Merge punctuation / brackets to obey Kinsoku Shori (禁則処理)
    forbidden_starts = set("！!？?。、…・ー)」』％%")
    forbidden_ends = set("「『（(")

    chunks: List[str] = []
    for c in raw_chunks:
        if chunks and (c[0] in forbidden_starts or chunks[-1][-1] in forbidden_ends):
            chunks[-1] += c
        else:
            chunks.append(c)

    total_len = sum(len(c) for c in chunks)

    # 1. Optimal 2-Line Balancing: If the text fits in 2 lines (<= width * 2),
    # find the semantic chunk boundary that minimizes line length difference
    if total_len <= width * 2:
        best_diff = 9999
        best_split_idx = -1
        cum_len = 0
        for i in range(len(chunks) - 1):
            cum_len += len(chunks[i])
            rem_len = total_len - cum_len
            if cum_len <= width and rem_len <= width:
                diff = abs(cum_len - rem_len)
                if diff < best_diff:
                    best_diff = diff
                    best_split_idx = i
        if best_split_idx != -1:
            line1 = "".join(chunks[: best_split_idx + 1]).strip()
            line2 = "".join(chunks[best_split_idx + 1 :]).strip()
            return f"{line1}\n{line2}"

    # 2. Multi-line Greedy Packing
    lines = []
    curr = ""
    for c in chunks:
        if len(curr) + len(c) > width and curr:
            lines.append(curr.strip())
            curr = c
        else:
            curr += c
    if curr:
        lines.append(curr.strip())

    return "\n".join(lines)


# Centralized Character Colors (RGBA)
DEFAULT_CHAR_COLOR: Tuple[int, int, int, int] = (100, 116, 139, 255)  # Slate 500 default

CHAR_COLORS: Dict[str, Tuple[int, int, int, int]] = {
    "ずんだもん": (34, 197, 94, 255),  # Vibrant Zunda Green (#22C55E)
    "四国めたん": (236, 72, 153, 255),  # Vibrant Pink (#EC4899)
    "春日部つむぎ": (249, 115, 22, 255),  # Vibrant Orange (#F97316)
    "波音リツ": (225, 29, 72, 255),  # Crimson Rose (#E11D48)
    "雨晴はう": (14, 165, 233, 255),  # Sky Blue (#0EA5E9)
    "玄野武宏": (59, 130, 246, 255),  # Cobalt Blue (#3B82F6)
    "白上虎太郎": (234, 179, 8, 255),  # Amber Gold (#EAB308)
    "青山龍星": (20, 184, 166, 255),  # Deep Teal (#14B8A6)
    "冥鳴ひまり": (168, 85, 247, 255),  # Violet (#A855F7)
    "剣崎雌雄": (99, 102, 241, 255),  # Indigo (#6366F1)
    "default": DEFAULT_CHAR_COLOR,
}


def get_char_color(
    character: str, default: Optional[Union[Tuple[int, int, int], Tuple[int, int, int, int]]] = None
) -> Tuple[int, int, int, int]:
    """Return the RGBA border/accent color for a character."""
    if character in CHAR_COLORS:
        return CHAR_COLORS[character]
    if default is not None:
        if len(default) == 3:
            return (default[0], default[1], default[2], 255)
        return (default[0], default[1], default[2], default[3])
    return DEFAULT_CHAR_COLOR


def get_speech_font(font_size: int = 52) -> FontType:
    """Load system Japanese font (Meiryo Bold, Meiryo, or default)."""
    try:
        try:
            return ImageFont.truetype("meiryob.ttc", font_size)
        except Exception:
            return ImageFont.truetype("meiryo.ttc", font_size)
    except Exception:
        return ImageFont.load_default()


@dataclass
class SpeechPlateGeometry:
    """Geometric dimensions and text layout for a speech bubble plate."""

    box_x: float
    box_y: float
    box_w: float
    box_h: float
    text_w: float
    text_h: float
    bbox: Tuple[float, float, float, float]
    font: FontType
    wrapped_text: str
    font_size: float = 44.0
    line_count: int = 1
    voice_y_offset: float = 0.0


def calculate_ymm4_voice_y_offset(line_count: int = 1, font_size: float = 44.0) -> float:
    """
    Calculate the YMM4 VoiceItem Y-coordinate offset relative to the speech plate center.

    With BasePoint='CenterCenter' and JimakuVisibility='Custom', the text block is already
    concentric with the speech plate ImageItem, yielding equal top and bottom margins (offset=0.0).
    """
    return 0.0



def calculate_speech_plate_geometry(
    text: str,
    font_size: int = 40,
    canvas_w: int = 1920,
    canvas_h: int = 360,
    wrap_width: int = 20,
    spacing: int = 10,
    auto_scale_down: bool = True,
    bottom_margin: Optional[int] = None,
    pad_x: int = 72,
    pad_y: int = 44,
    min_box_w: int = 480,
    min_box_h: int = 136,
    max_box_w: int = 1600,
) -> SpeechPlateGeometry:
    """Calculate speech bubble plate bounding box and text positioning."""
    wrapped_text = wrap_japanese(text, width=wrap_width)
    effective_font_size = float(font_size)
    effective_spacing = spacing
    font = get_speech_font(font_size)

    dummy_draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    bbox = dummy_draw.multiline_textbbox((0, 0), wrapped_text, font=font, spacing=effective_spacing)
    text_w = float(bbox[2] - bbox[0])
    text_h = float(bbox[3] - bbox[1])
    line_count = len(wrapped_text.splitlines())

    if auto_scale_down and text_w > 1500:
        scaled_size = max(font_size - 4, 36) if line_count < 5 else max(font_size - 8, 32)
        effective_font_size = float(scaled_size)
        effective_spacing = 8 if line_count >= 4 else spacing
        font = get_speech_font(scaled_size)
        bbox = dummy_draw.multiline_textbbox(
            (0, 0), wrapped_text, font=font, spacing=effective_spacing
        )
        text_w = float(bbox[2] - bbox[0])
        text_h = float(bbox[3] - bbox[1])

    effective_layout_h = text_h
    box_w = min(max(text_w + pad_x * 2, min_box_w), max_box_w)
    box_h = min(max(effective_layout_h + pad_y * 2, min_box_h), 288.0)

    box_x = (canvas_w - box_w) / 2
    if bottom_margin is not None:
        box_y = canvas_h - box_h - bottom_margin
    else:
        box_y = (canvas_h - box_h) / 2

    voice_y_offset = calculate_ymm4_voice_y_offset(line_count, effective_font_size)

    return SpeechPlateGeometry(
        box_x=box_x,
        box_y=box_y,
        box_w=box_w,
        box_h=box_h,
        text_w=text_w,
        text_h=text_h,
        bbox=bbox,
        font=font,
        wrapped_text=wrapped_text,
        font_size=effective_font_size,
        line_count=line_count,
        voice_y_offset=voice_y_offset,
    )


def calculate_ymm4_subtitle_y(
    box_h: float = 0.0,
    canvas_h: int = 1080,
    bottom_safe_margin: float = 50.0,
) -> float:
    """Calculate the YMM4 Y coordinate (centered space) for concentric speech bubble & subtitle text.

    With concentric layout, both the subtitle text (Character.Y) and the speech plate (ImageItem.Y)
    share the center coordinate DEFAULT_SUBTITLE_CENTER_Y (345.0).
    Guarantees >= 50px safe margin from the bottom of the canvas (+540.0) for all text lengths.
    """
    base_center_y = 500.0 if canvas_h > 1080 else DEFAULT_SUBTITLE_CENTER_Y
    if box_h > 0.0:
        max_allowed_center_y = (canvas_h / 2.0) - bottom_safe_margin - (box_h / 2.0)
        return float(min(base_center_y, max_allowed_center_y))
    return float(base_center_y)


def draw_rounded_speech_bubble(
    canvas_size: Tuple[int, int],
    geometry: SpeechPlateGeometry,
    border_color: Union[Tuple[int, int, int], Tuple[int, int, int, int]] = (46, 139, 87, 255),
    fill_color: Tuple[int, int, int, int] = (255, 255, 255, 248),
    border_width: int = 7,
    corner_radius: int = 24,
    shadow_offset: Tuple[int, int] = (3, 4),
    shadow_color: Tuple[int, int, int, int] = (0, 0, 0, 85),
    shadow_blur: int = 8,
    draw_text: bool = True,
    text_color: Tuple[int, int, int, int] = (24, 24, 27, 255),
    text_spacing: int = 12,
    tail_direction: Optional[str] = None,
) -> Image.Image:
    """Render a rounded speech bubble with drop shadow, border, optional comic tail, and centered text."""
    canvas_w, canvas_h = canvas_size
    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))

    if len(border_color) == 3:
        b_color = (border_color[0], border_color[1], border_color[2], 255)
    else:
        b_color = border_color  # type: ignore

    bx0, by0 = geometry.box_x, geometry.box_y
    bx1, by1 = bx0 + geometry.box_w, by0 + geometry.box_h
    mid_y = (by0 + by1) * 0.5
    tail_pts: Optional[List[Tuple[float, float]]] = None
    if tail_direction == "left":
        tx0 = max(2.0, bx0 - 34.0)
        tail_pts = [(bx0 + 4.0, mid_y - 16.0), (tx0, mid_y + 10.0), (bx0 + 4.0, mid_y + 18.0)]
    elif tail_direction == "right":
        tx1 = min(float(canvas_w - 2), bx1 + 34.0)
        tail_pts = [(bx1 - 4.0, mid_y - 16.0), (tx1, mid_y + 10.0), (bx1 - 4.0, mid_y + 18.0)]
    elif tail_direction == "bottom_left":
        ty1 = min(float(canvas_h - 2), by1 + 28.0)
        tail_pts = [(bx0 + 64.0, by1 - 4.0), (bx0 + 36.0, ty1), (bx0 + 96.0, by1 - 4.0)]
    elif tail_direction == "bottom_right":
        ty1 = min(float(canvas_h - 2), by1 + 28.0)
        tail_pts = [(bx1 - 96.0, by1 - 4.0), (bx1 - 36.0, ty1), (bx1 - 64.0, by1 - 4.0)]

    # 1. Soft drop shadow
    if len(shadow_color) == 4 and shadow_color[3] > 0 and shadow_blur >= 0:
        shadow = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        s_draw = ImageDraw.Draw(shadow)
        sx, sy = shadow_offset
        s_draw.rounded_rectangle(
            [bx0 + sx, by0 + sy, bx1 + sx, by1 + sy],
            radius=corner_radius,
            fill=shadow_color,
        )
        if tail_pts is not None:
            s_draw.polygon([(px + sx, py + sy) for px, py in tail_pts], fill=shadow_color)
        if shadow_blur > 0:
            shadow = shadow.filter(ImageFilter.GaussianBlur(shadow_blur))
        img.alpha_composite(shadow)

    # 2. Main rounded speech bubble (+ optional directional tail)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [bx0, by0, bx1, by1],
        radius=corner_radius,
        fill=fill_color,
        outline=b_color,
        width=border_width,
    )
    if tail_pts is not None:
        # Draw outer border triangle, then inner fill triangle so seam merges cleanly into bubble interior
        draw.polygon(tail_pts, fill=fill_color)
        draw.line([tail_pts[0], tail_pts[1], tail_pts[2]], fill=b_color, width=border_width, joint="curve")
        # Cover the segment of the bubble border inside the tail base with fill_color
        base_inset = 2.0
        if tail_direction == "left":
            draw.line([(bx0 + base_inset, mid_y - 12.0), (bx0 + base_inset, mid_y + 14.0)], fill=fill_color, width=border_width + 4)
        elif tail_direction == "right":
            draw.line([(bx1 - base_inset, mid_y - 12.0), (bx1 - base_inset, mid_y + 14.0)], fill=fill_color, width=border_width + 4)
        elif tail_direction in ("bottom_left", "bottom_right"):
            draw.line([(tail_pts[0][0] + 4.0, by1 - base_inset), (tail_pts[2][0] - 4.0, by1 - base_inset)], fill=fill_color, width=border_width + 4)

    # 3. Optional Centered Text
    if draw_text and geometry.wrapped_text:
        text_x = geometry.box_x + (geometry.box_w - geometry.text_w) / 2 - geometry.bbox[0]
        text_y = geometry.box_y + (geometry.box_h - geometry.text_h) / 2 - geometry.bbox[1]
        draw.multiline_text(
            (text_x, text_y),
            geometry.wrapped_text,
            font=geometry.font,
            fill=text_color,
            spacing=text_spacing,
            align="center",
        )

    return img
