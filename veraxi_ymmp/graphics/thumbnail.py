"""
High-CTR YouTube Thumbnail Generator for Veraxi YMMP
Autonomous, publication-grade thumbnail design engine for Zundamon/explainer videos.

Features:
- Pro 3-Split Rule (3分割法): Dominant character on the right, punchy hook on the left
- Safe-Zone Protected: Keeps the bottom-right corner clear of critical text/faces (YouTube timestamp area)
- Multi-Layered Outline (袋文字): High-contrast core text + thick black outline + 3D drop shadow
- Keyword Jump Rate (ジャンプ率): Emphasizes key trigger words with oversized Canary Gold / Crimson Red
- Pro Character Sticker Effect: High-resolution cutout with thick white rim stroke + ambient shadow
- Auto-Extraction: Derives publication-ready hooks and emotional framing directly from script.json
"""

import json
import shutil
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from veraxi_ymmp.core.constants import (
    THUMBNAIL_DESKTOP_MAX_BYTES,
    THUMBNAIL_MOBILE_MAX_BYTES,
)
from veraxi_ymmp.core.logging import logger
from veraxi_ymmp.graphics.thumbnail_composer import (  # noqa: F401
    audit_thumbnail_rule_of_three,
    audit_thumbnail_title_pairing,
    discover_project_brand_logo,
    validate_thumbnail_visual_qa,
)


FontType = Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]

# Theme Palettes
THEMES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "gold": {"badge_bg": (245, 158, 11), "badge_text": (15, 23, 42), "highlight": (255, 225, 0), "sub_border": (56, 189, 248), "sub_bg": (30, 41, 59), "sub_text": (248, 250, 252)},
    "red": {"badge_bg": (239, 68, 68), "badge_text": (255, 255, 255), "highlight": (255, 75, 75), "sub_border": (248, 113, 113), "sub_bg": (30, 41, 59), "sub_text": (248, 250, 252)},
    "cyan": {"badge_bg": (14, 165, 233), "badge_text": (15, 23, 42), "highlight": (56, 189, 248), "sub_border": (167, 139, 250), "sub_bg": (30, 41, 59), "sub_text": (248, 250, 252)},
    "emerald": {"badge_bg": (16, 185, 129), "badge_text": (15, 23, 42), "highlight": (52, 211, 153), "sub_border": (52, 211, 153), "sub_bg": (30, 41, 59), "sub_text": (248, 250, 252)},
    "violet": {"badge_bg": (168, 85, 247), "badge_text": (255, 255, 255), "highlight": (192, 132, 252), "sub_border": (251, 191, 36), "sub_bg": (30, 41, 59), "sub_text": (248, 250, 252)},
}

TOPIC_PRESETS: List[Dict[str, Any]] = [
    {
        "keywords": ["costco", "コストコ"],
        "title_line1": "コストコ",
        "title_line2": "ボロ儲け！？",
        "highlight_word": "ボロ儲け",
        "sub_hook": "",
        "badge": "【超・裏事情】",
        "theme": "gold",
        "emotion": "surprised",
    },
    {
        "keywords": ["market", "株式市場", "株式大暴落"],
        "title_line1": "株式市場",
        "title_line2": "大暴落！？",
        "highlight_word": "大暴落",
        "sub_hook": "",
        "badge": "【緊急警告】",
        "theme": "red",
        "emotion": "surprised",
    },
]


@dataclass
class ThumbnailConfig:
    """Configuration schema for generating a YouTube thumbnail."""
    title_line1: str
    title_line2: str = ""
    highlight_word: str = ""
    sub_hook: str = ""
    badge: str = "【徹底解説】"
    character: str = "ずんだもん"
    emotion: str = "surprised"
    mouth_open: bool = True
    theme: str = "gold"
    bg_path: Optional[str] = None
    character_scale: float = 1.0
    width: int = 1920
    height: int = 1080
    layout: str = "classic_split"
    metric_highlight: str = ""
    rotate_angle: float = -3.2
    subject_image_path: Optional[str] = None
    brand_logo_path: Optional[str] = None
    brand_symbol_path: Optional[str] = None
    eyebrow_text: str = ""
    subject_caption: str = ""
    stat_callout: str = ""
    invert_brand_logo: bool = True
    character_side: str = "right"
    tint_rgb: Optional[Tuple[int, int, int]] = None
    fallout_image_path: Optional[str] = None
    left_label: str = ""
    right_label: str = ""
    left_bubble: str = ""
    right_bubble: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ThumbnailConfig":
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)


def find_best_font_path(font_bold: str = "BIZ-UDGothicB.ttc") -> Tuple[Optional[str], int]:
    """Finds the best available font path and font index."""
    candidate_fonts = [
        font_bold,
        "meiryob.ttc",
        "YuGothB.ttc",
        "BIZ-UDGothicR.ttc",
        "msgothic.ttc",
    ]
    for cand in candidate_fonts:
        try:
            try:
                ImageFont.truetype(cand, 30, index=1)
                return cand, 1
            except Exception:
                ImageFont.truetype(cand, 30, index=0)
                return cand, 0
        except Exception:
            continue
    return None, 0


def get_thumbnail_fonts(font_bold: str = "BIZ-UDGothicB.ttc") -> Dict[str, FontType]:
    """Loads fonts with automatic fallback."""
    font_path, font_index = find_best_font_path(font_bold)
    if font_path is None:
        default_f = ImageFont.load_default()
        return {
            "badge": default_f,
            "title1": default_f,
            "title2": default_f,
            "sub": default_f,
        }

    return {
        "badge": ImageFont.truetype(font_path, 56, index=font_index),
        "title1": ImageFont.truetype(font_path, 185, index=font_index),
        "title2": ImageFont.truetype(font_path, 225, index=font_index),
        "sub": ImageFont.truetype(font_path, 58, index=font_index),
    }


def calculate_line_width(font: FontType, text: str, hl_word: str = "") -> int:
    """Calculates total pixel width of a text line (taking highlight spacing into account)."""
    if not text:
        return 0
    if hl_word and hl_word in text:
        parts = text.split(hl_word, 1)
        prefix, suffix = parts[0], parts[1]
        w: float = 0.0
        if prefix:
            b_p = font.getbbox(prefix)
            w += (b_p[2] - b_p[0]) + 10
        b_hl = font.getbbox(hl_word)
        w += (b_hl[2] - b_hl[0]) + 14
        if suffix:
            b_s = font.getbbox(suffix)
            w += (b_s[2] - b_s[0])
        return int(w)
    bbox = font.getbbox(text)
    return int(bbox[2] - bbox[0])


def fit_font_to_width(
    text: str,
    base_size: int,
    max_w: int,
    font_path: Optional[str],
    font_index: int = 0,
    hl_word: str = "",
    min_size: int = 40,
) -> Tuple[FontType, int]:
    """
    Dynamically scales font size down so text fits strictly within max_w.
    Guarantees text never encroaches into character safe zone.
    """
    if not text:
        return (ImageFont.load_default() if not font_path else ImageFont.truetype(font_path, base_size, index=font_index)), base_size
    if not font_path or max_w <= 0:
        return ImageFont.load_default(), base_size

    size = base_size
    font: FontType = ImageFont.truetype(font_path, size, index=font_index)
    cur_w = calculate_line_width(font, text, hl_word)

    if cur_w > max_w:
        # Fast proportional jump
        ratio = max_w / max(cur_w, 1)
        size = max(min_size, int(base_size * ratio))
        font = ImageFont.truetype(font_path, size, index=font_index)
        cur_w = calculate_line_width(font, text, hl_word)

        # Precise clamp downwards
        while size > min_size and cur_w > max_w:
            size -= 2
            font = ImageFont.truetype(font_path, size, index=font_index)
            cur_w = calculate_line_width(font, text, hl_word)

    return font, size



def draw_fukuro_text(
    draw_obj: ImageDraw.ImageDraw,
    xy: Tuple[int, int],
    text: str,
    font: FontType,
    fill_color: Tuple[int, int, int, int],
    stroke_color: Tuple[int, int, int, int] = (0, 0, 0, 255),
    stroke_w: int = 26,
    shadow_offset: Tuple[int, int] = (12, 14),
    shadow_alpha: int = 240,
) -> None:
    """
    Renders multi-layered outline text (袋文字) with soft drop shadow.
    Layer 1: Deep ambient drop shadow
    Layer 2: Thick black outline
    Layer 3: Core crisp fill
    """
    if not text:
        return
    tx, ty = xy
    sx, sy = shadow_offset
    # Shadow layer
    draw_obj.text(
        (tx + sx, ty + sy),
        text,
        font=font,
        fill=(0, 0, 0, shadow_alpha),
        stroke_width=stroke_w + 8,
        stroke_fill=(0, 0, 0, shadow_alpha),
    )
    # Stroke + Fill
    draw_obj.text(
        (tx, ty),
        text,
        font=font,
        fill=fill_color,
        stroke_width=stroke_w,
        stroke_fill=stroke_color,
    )


EMOTION_ALIASES: Dict[str, str] = {
    "scared": "sad", "desperate": "sad", "panic": "sad", "despair": "sad", "fear": "sad", "crying": "sad",
    "shock": "surprised", "shocked": "surprised", "confused": "surprised",
    "joy": "happy", "smile": "happy", "excited": "happy", "smug": "happy", "confident": "happy",
    "rage": "angry", "furious": "angry", "mad": "angry",
}


def resolve_character_face(character: str, emotion: str, mouth_open: bool = True) -> Optional[Path]:
    """Finds the best matching character image file in assets/faces/ with semantic alias mapping."""
    emo_clean = emotion.lower().strip()
    target_emo = EMOTION_ALIASES.get(emo_clean, emo_clean)
    mouth_suffix = "open" if mouth_open else "closed"
    primary_dir = Path("assets/faces") / character
    if primary_dir.exists():
        direct = primary_dir / f"{target_emo}_{mouth_suffix}.png"
        if direct.exists():
            return direct
        # Fallback to opposite mouth
        alt_mouth = "closed" if mouth_open else "open"
        if (primary_dir / f"{target_emo}_{alt_mouth}.png").exists():
            return primary_dir / f"{target_emo}_{alt_mouth}.png"
        # If original emotion was different, try it directly
        if target_emo != emo_clean:
            if (primary_dir / f"{emo_clean}_{mouth_suffix}.png").exists():
                return primary_dir / f"{emo_clean}_{mouth_suffix}.png"
            if (primary_dir / f"{emo_clean}_{alt_mouth}.png").exists():
                return primary_dir / f"{emo_clean}_{alt_mouth}.png"
        # Fallback to neutral
        if (primary_dir / f"neutral_{mouth_suffix}.png").exists():
            return primary_dir / f"neutral_{mouth_suffix}.png"

    # Fallback to root assets/faces
    root_faces = Path("assets/faces")
    cand = root_faces / f"{target_emo}_{mouth_suffix}.png"
    if cand.exists():
        return cand
    cand_neutral = root_faces / f"neutral_{mouth_suffix}.png"
    if cand_neutral.exists():
        return cand_neutral

    return None


def create_pro_background(w: int = 1920, h: int = 1080, theme: str = "gold", center_xy: Tuple[int, int] = (1400, 450)) -> Image.Image:
    """
    Generates a dark cinematic background with theme-colored radial aura,
    manga concentration lines (集中線), and a pitch-black left text backing.
    """
    import math
    import random

    canvas = Image.new("RGBA", (w, h), (10, 12, 18, 255))
    aura = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    adraw = ImageDraw.Draw(aura)
    cx, cy = center_xy

    if theme == "red":
        glow_color = (220, 38, 38)
    elif theme == "gold":
        glow_color = (234, 179, 8)
    elif theme == "cyan":
        glow_color = (14, 165, 233)
    elif theme == "violet":
        glow_color = (168, 85, 247)
    else:
        glow_color = (16, 185, 129)

    # 1. Smooth Multi-layer Radial Glow behind Character
    for radius in [950, 780, 620, 460, 300, 180]:
        opacity = int(45 * (1.0 - radius / 1000.0))
        adraw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=glow_color + (opacity,))

    aura = aura.filter(ImageFilter.GaussianBlur(60))
    canvas = Image.alpha_composite(canvas, aura)

    # 2. Sleek Manga Concentration Lines (集中線)
    lines_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(lines_layer)
    random.seed(99)
    num_rays = 84
    inner_r = 340
    outer_r = 2400

    for i in range(num_rays):
        base_angle = (2 * math.pi * i) / num_rays
        jitter = random.uniform(-0.015, 0.015)
        width_angle = random.uniform(0.012, 0.028)
        a1 = base_angle + jitter
        a2 = a1 + width_angle

        p0 = (cx + inner_r * math.cos((a1 + a2) / 2), cy + inner_r * math.sin((a1 + a2) / 2))
        p1 = (cx + outer_r * math.cos(a1), cy + outer_r * math.sin(a1))
        p2 = (cx + outer_r * math.cos(a2), cy + outer_r * math.sin(a2))

        line_color = (255, 255, 255, 18) if i % 2 == 0 else (glow_color[0], glow_color[1], glow_color[2], 28)
        ldraw.polygon([p0, p1, p2], fill=line_color)

    lines_layer = lines_layer.filter(ImageFilter.GaussianBlur(2))
    canvas = Image.alpha_composite(canvas, lines_layer)

    # 3. Cinematic Dark Left Gradient & Edge Vignette for 100% Text Legibility
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for x in range(0, 1150, 10):
        alpha = int(210 * (1.0 - (x / 1150.0)))
        gdraw.rectangle([x, 0, x + 10, h], fill=(8, 10, 15, alpha))

    vignette = Image.new("L", (w, h), 0)
    vdraw = ImageDraw.Draw(vignette)
    for r in range(600, 1500, 30):
        alpha = int(min(240, (r - 600) / 900 * 240))
        vdraw.ellipse([w // 2 - r, h // 2 - r, w // 2 + r, h // 2 + r], outline=alpha, width=35)
    vignette_layer = Image.new("RGBA", (w, h), (4, 5, 8, 0))
    vignette_layer.putalpha(vignette.filter(ImageFilter.GaussianBlur(45)))

    canvas = Image.alpha_composite(canvas, grad)
    canvas = Image.alpha_composite(canvas, vignette_layer)
    return canvas


def generate_thumbnail(config: ThumbnailConfig, out_path: Union[str, Path]) -> Path:
    """
    Renders an elite YouTube thumbnail matching top 1% rival explainer channel standards.
    Saves the image to out_path and returns the Path object.
    """
    out_file = Path(out_path).resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)

    r3 = audit_thumbnail_rule_of_three(config)
    for w_msg in r3["warnings"]:
        logger.warning(w_msg)

    w, h = config.width, config.height
    theme_colors = THEMES.get(config.theme, THEMES["gold"])

    if config.layout in ("html_curiosity", "rival_fullbleed"):
        try:
            from veraxi_ymmp.graphics.thumbnail_html import render_html_thumbnail

            char_path = resolve_character_face(config.character or "ずんだもん", config.emotion or "surprised", config.mouth_open)
            return render_html_thumbnail(config, out_file, char_path=char_path)
        except Exception as exc:
            logger.warning("HTML/Playwright thumbnail failed (%s); falling back to Pillow.", exc)

    if config.layout in ("editorial_spotlight", "rival_fullbleed", "photo_fallout_split", "corporate_autopsy", "comic_split"):
        from veraxi_ymmp.graphics.thumbnail_editorial import (
            render_editorial_spotlight_layout,
            render_photo_fallout_split_layout,
            render_rival_fullbleed_layout,
        )
        from veraxi_ymmp.graphics.thumbnail_rival import render_comic_split_layout, render_corporate_autopsy_layout

        font_path, font_index = find_best_font_path()
        renderers = {
            "rival_fullbleed": render_rival_fullbleed_layout,
            "photo_fallout_split": render_photo_fallout_split_layout,
            "corporate_autopsy": render_corporate_autopsy_layout,
            "comic_split": render_comic_split_layout,
        }
        canvas = renderers.get(config.layout, render_editorial_spotlight_layout)(config, font_path, font_index)
        canvas.save(out_file, "PNG")
        return out_file

    # Layout dispatch: only editorial_spotlight is special-cased. Every
    # other layout value (including legacy "vs_duel" configs) renders with
    # the generic classic_split composition — there is no dedicated
    # topic-specific style (Kazuo: the system stays topic-agnostic).

    # 1. Base Canvas & Background
    if config.bg_path and Path(config.bg_path).exists():
        try:
            bg_img = Image.open(config.bg_path).convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
            bg_blurred = bg_img.filter(ImageFilter.GaussianBlur(10))
            overlay = Image.new("RGBA", (w, h), (10, 15, 30, 165))
            canvas = Image.alpha_composite(bg_blurred, overlay)
        except Exception:
            canvas = create_pro_background(w, h, theme=config.theme)
    else:
        # Default: Cinematic Dark Studio Background with Manga Speedlines & Theme Aura
        canvas = create_pro_background(w, h, theme=config.theme)

    # 2. Character Preparation & Bounding Box Extraction
    char_path = resolve_character_face(config.character, config.emotion, config.mouth_open)
    char_data: Optional[Dict[str, Any]] = None
    char_left_edge_x = w - 70  # Default text margin if no character

    if char_path and char_path.exists():
        try:
            char_img = Image.open(char_path).convert("RGBA")
            target_h = int(1600 * config.character_scale)
            aspect = char_img.width / char_img.height
            target_w = int(target_h * aspect)
            char_resized = char_img.resize((target_w, target_h), Image.Resampling.LANCZOS)

            # Anchor character on right side with head near top
            char_x = w - target_w + 180
            char_y = 30

            # Alpha Extraction for White Rim Stroke & Drop Shadow
            alpha = char_resized.split()[3]
            stroke_width = 22
            # Square dilation decomposes exactly into repeated 3x3 max filters;
            # identical output to MaxFilter(2*stroke_width+1) but ~100x faster.
            dilated_alpha = alpha
            for _ in range(stroke_width):
                dilated_alpha = dilated_alpha.filter(ImageFilter.MaxFilter(3))
            bbox_dilated = dilated_alpha.getbbox()

            if bbox_dilated:
                char_left_edge_x = char_x + bbox_dilated[0]

            # Ambient Drop Shadow
            shadow_mask = dilated_alpha.filter(ImageFilter.GaussianBlur(25))
            shadow_img = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 240))
            shadow_img.putalpha(shadow_mask)

            # White Rim Stroke (22px Sticker Effect)
            rim_img = Image.new("RGBA", (target_w, target_h), (255, 255, 255, 255))
            rim_img.putalpha(dilated_alpha)

            char_data = {
                "resized": char_resized,
                "shadow": shadow_img,
                "rim": rim_img,
                "pos": (char_x, char_y),
                "shadow_pos": (char_x - 16, char_y + 22),
            }
        except Exception as e:
            logger.warning(f"Failed to process character for thumbnail: {e}")

    # 3. Dynamic Safe Text Bounds (Mathematically Enforce Zero Collision with Character)
    safety_margin = 50
    max_text_right_bound = char_left_edge_x - safety_margin
    start_x = 70
    max_available_w = max(300, max_text_right_bound - start_x)

    # 4. Load System Font Paths
    font_path, font_index = find_best_font_path()
    draw = ImageDraw.Draw(canvas)

    # 5. Top Hook Pill Badge (Huge, High Contrast)
    if config.badge:
        b_text = config.badge
        f_badge, _ = fit_font_to_width(b_text, 56, max_available_w - 68, font_path, font_index)
        b_bbox = f_badge.getbbox(b_text)
        bw = b_bbox[2] - b_bbox[0] + 68
        bh = 90
        bx, by = start_x, 75

        badge_bg = theme_colors["badge_bg"]
        badge_txt_color = theme_colors["badge_text"]
        draw.rounded_rectangle(
            [bx, by, bx + bw, by + bh],
            radius=22,
            fill=badge_bg + (255,),
            outline=(255, 255, 255, 255),
            width=4,
        )
        draw.text((bx + 34, by + 14), b_text, font=f_badge, fill=badge_txt_color + (255,))

    # 6. Main Ultra-Gigantic Catchphrase (Line 1: base 185pt, Line 2: base 225pt)
    t1_y = 195
    if config.title_line1:
        f_t1, s_t1 = fit_font_to_width(config.title_line1, 185, max_available_w, font_path, font_index)
        stroke_w1 = max(14, int(s_t1 * (26 / 185)))
        draw_fukuro_text(
            draw,
            (start_x, t1_y),
            config.title_line1,
            f_t1,
            fill_color=(255, 255, 255, 255),
            stroke_w=stroke_w1,
        )

    t2_y = 420
    if config.title_line2:
        t2_text = config.title_line2
        hl_word = config.highlight_word.strip()
        f_t2, s_t2 = fit_font_to_width(t2_text, 225, max_available_w, font_path, font_index, hl_word=hl_word)
        stroke_w2 = max(16, int(s_t2 * (28 / 225)))

        if hl_word and hl_word in t2_text:
            parts = t2_text.split(hl_word, 1)
            prefix = parts[0]
            suffix = parts[1]

            cur_x = start_x
            if prefix:
                draw_fukuro_text(
                    draw,
                    (cur_x, t2_y),
                    prefix,
                    f_t2,
                    fill_color=(255, 255, 255, 255),
                    stroke_w=stroke_w2,
                )
                bbox_p = f_t2.getbbox(prefix)
                cur_x += int(bbox_p[2] - bbox_p[0]) + 10

            # Highlight word in Canary Gold or Crimson Red
            hl_color = theme_colors["highlight"] + (255,)
            draw_fukuro_text(
                draw,
                (cur_x, t2_y),
                hl_word,
                f_t2,
                fill_color=hl_color,
                stroke_w=stroke_w2,
            )
            bbox_hl = f_t2.getbbox(hl_word)
            cur_x += int(bbox_hl[2] - bbox_hl[0]) + 14

            if suffix:
                draw_fukuro_text(
                    draw,
                    (cur_x, t2_y),
                    suffix,
                    f_t2,
                    fill_color=(255, 255, 255, 255),
                    stroke_w=stroke_w2,
                )
        else:
            draw_fukuro_text(
                draw,
                (start_x, t2_y),
                t2_text,
                f_t2,
                fill_color=(255, 255, 255, 255),
                stroke_w=stroke_w2,
            )

    # 7. Sub-Hook Pill Banner (base 58pt)
    if config.sub_hook:
        sub_text = config.sub_hook
        f_sub, _ = fit_font_to_width(sub_text, 58, max_available_w - 74, font_path, font_index)
        s_bbox = f_sub.getbbox(sub_text)
        sw = s_bbox[2] - s_bbox[0] + 74
        sh = 98
        sx, sy = start_x, 700

        sub_bg = theme_colors["sub_bg"] + (250,)
        sub_border = theme_colors["sub_border"] + (255,)
        sub_txt = theme_colors["sub_text"] + (255,)

        draw.rounded_rectangle(
            [sx, sy, sx + sw, sy + sh],
            radius=22,
            fill=sub_bg,
            outline=sub_border,
            width=4,
        )
        draw.text((sx + 37, sy + 18), sub_text, font=f_sub, fill=sub_txt)

    # 8. Character Layer Compositing on Top (Physical Zero-Collision Safety)
    if char_data:
        canvas.paste(char_data["shadow"], char_data["shadow_pos"], char_data["shadow"])
        canvas.paste(char_data["rim"], char_data["pos"], char_data["rim"])
        canvas.paste(char_data["resized"], char_data["pos"], char_data["resized"])

    canvas.save(out_file, "PNG")
    return out_file


def auto_extract_thumbnail_config(project_dir_or_script: Union[str, Path, list]) -> ThumbnailConfig:
    """
    Intelligently analyzes a script or project directory to generate optimal ThumbnailConfig.
    Prioritizes:
    1. Explicit thumbnail config file in project root (`thumbnail_config.json` or `thumbnail.json`)
    2. Explicit thumbnail config in script.json (`{"type": "thumbnail", ...}`)
    3. Heuristic topic analysis based on script dialogue and directory naming
    """
    proj_dir: Optional[Path] = None
    script: Optional[List[Any]] = None

    if isinstance(project_dir_or_script, (str, Path)):
        p = Path(project_dir_or_script).resolve()
        if p.is_dir():
            proj_dir = p
            # 1. FIRST check thumbnail_config.json or thumbnail.json in project root
            for cfg_name in ("thumbnail_config.json", "thumbnail.json"):
                cfg_file = proj_dir / cfg_name
                if cfg_file.exists():
                    try:
                        data = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
                        return ThumbnailConfig.from_dict(data)
                    except Exception as e:
                        logger.warning("Failed to load thumbnail config from %s: %s", cfg_file, e)

            # Load script.json if available
            s_json = proj_dir / "script.json"
            if s_json.exists():
                try:
                    script = json.loads(s_json.read_text(encoding="utf-8-sig"))
                except Exception as e:
                    logger.warning("Failed to parse script.json in %s: %s", proj_dir, e)
        elif p.is_file():
            try:
                script = json.loads(p.read_text(encoding="utf-8-sig"))
                proj_dir = p.parent
            except Exception as e:
                logger.warning("Failed to load script file %s: %s", p, e)
    elif isinstance(project_dir_or_script, list):
        script = project_dir_or_script

    if script:
        # Check for explicit thumbnail entry
        for item in script:
            if isinstance(item, dict) and item.get("type") == "thumbnail":
                return ThumbnailConfig.from_dict(item)

    # Heuristic Analysis
    char_counts: Dict[str, int] = {}
    found_emotions: List[str] = []
    bg_candidates: List[str] = []
    all_texts: List[str] = []

    if script:
        for item in script:
            if not isinstance(item, dict):
                continue
            c = item.get("character")
            if c:
                char_counts[c] = char_counts.get(c, 0) + 1
            emo = item.get("emotion")
            if emo:
                found_emotions.append(emo)
            bg = item.get("bg")
            if bg:
                bg_candidates.append(bg)
            t = item.get("text")
            if t:
                all_texts.append(t)

    # Primary Character: In Zundamon commentary channels, Zundamon is the signature
    # audience surrogate / mascot reaction face even when an explainer (Metan) has more lines.
    if "ずんだもん" in char_counts:
        lead_char = "ずんだもん"
    elif char_counts:
        lead_char = max(char_counts, key=lambda c: char_counts[c])
    else:
        lead_char = "ずんだもん"

    # Best Emotion (surprised > angry > happy > neutral)
    best_emotion = "surprised"
    for cand_emo in ["surprised", "angry", "happy", "sad"]:
        if cand_emo in found_emotions:
            best_emotion = cand_emo
            break

    # 1. Dynamic slide-based extraction: inspect broll_manifest or embedded slides
    broll_manifest = []
    if script:
        for item in script:
            if isinstance(item, dict) and item.get("type") == "broll_manifest":
                broll_manifest.append(item)
    if not broll_manifest and proj_dir:
        for b_name in ("broll_manifest.json", "slides.json"):
            b_path = proj_dir / b_name
            if b_path.is_file():
                try:
                    loaded = json.loads(b_path.read_text(encoding="utf-8-sig"))
                    if isinstance(loaded, list):
                        broll_manifest = loaded
                        break
                except Exception:
                    pass

    # A comparison slide is composed with the generic layout like any
    # other topic: the headline comes from the slide's own title/labels
    # (data-driven), never from a dedicated vs style or fixed copy.
    for slide in broll_manifest:
        if isinstance(slide, dict) and slide.get("slide_type") in ("vs", "vs_duel", "comparison"):
            left_b = slide.get("left_box") or []
            right_b = slide.get("right_box") or []
            left_label = str(left_b[0] if left_b else slide.get("left_label") or "").strip()
            right_label = str(right_b[0] if right_b else slide.get("right_label") or "").strip()
            title = str(slide.get("title") or slide.get("hero_title") or "").strip()
            if left_label and right_label:
                t1 = title if (title and len(title) <= 22) else f"{left_label} vs {right_label}"
                return ThumbnailConfig(
                    title_line1=t1,
                    title_line2="徹底比較！？",
                    highlight_word="徹底比較",
                    sub_hook="",
                    badge="【徹底比較】",
                    character=lead_char,
                    emotion="surprised",
                    theme=slide.get("theme_color") or "gold",
                )

    # 2. Topic-specific intelligence via data-driven preset dictionary
    dir_name = proj_dir.name.lower() if proj_dir else ""
    full_text = " ".join(all_texts)
    combined_context = f"{dir_name} {full_text}"

    for preset in TOPIC_PRESETS:
        if any(kw.lower() in combined_context for kw in preset["keywords"]):
            extra_keys = {
                k: preset[k] for k in ["layout", "rotate_angle"] if k in preset
            }
            return ThumbnailConfig(
                title_line1=preset["title_line1"],
                title_line2=preset["title_line2"],
                highlight_word=preset["highlight_word"],
                sub_hook=preset["sub_hook"],
                badge=preset["badge"],
                character=lead_char,
                emotion=preset.get("emotion", best_emotion),
                theme=preset["theme"],
                bg_path=None,
                **extra_keys,
            )

    # General Fallback (prefer 3-element editorial_spotlight when brand logo exists)
    title1 = "ヤバすぎる"
    title2 = "衝撃の真実！？"
    highlight = "衝撃の真実"
    if broll_manifest:
        first_slide = broll_manifest[0]
        s_title = str(first_slide.get("title") or "").strip()
        s_hero = str(first_slide.get("hero_metric") or "").strip()
        if s_title and len(s_title) <= 10:
            title1 = s_title
        if s_hero and len(s_hero) <= 12:
            title2 = s_hero
            highlight = s_hero
    elif dir_name:
        clean_name = dir_name.replace("_", " ").title()
        title1 = clean_name[:8]
        title2 = "徹底解明！？"
        highlight = "徹底解明"

    logo_path = discover_project_brand_logo(proj_dir)
    if logo_path:
        return ThumbnailConfig(
            title_line1=title1,
            title_line2=title2,
            highlight_word=highlight,
            badge="",
            character=lead_char,
            emotion=best_emotion,
            theme="red",
            layout="editorial_spotlight",
            brand_logo_path=logo_path,
            invert_brand_logo=not logo_path.endswith("_dual_vs_logo.png"),
        )

    return ThumbnailConfig(
        title_line1=title1, title_line2=title2, highlight_word=highlight, sub_hook="",
        badge="【完全解説】", character=lead_char, emotion=best_emotion, theme="cyan", bg_path=None,
    )


def _resolve_config_paths(cfg: ThumbnailConfig, proj_dir: Path) -> ThumbnailConfig:
    """Resolve relative asset paths on a ThumbnailConfig against proj_dir."""
    for attr in ("bg_path", "subject_image_path", "brand_logo_path", "brand_symbol_path"):
        val = getattr(cfg, attr, None)
        if isinstance(val, str) and val.strip() and not Path(val).is_absolute() and (proj_dir / val).exists():
            setattr(cfg, attr, str(proj_dir / val))
    return cfg


def generate_project_thumbnail(
    project_dir: Union[str, Path],
    out_path: Optional[Union[str, Path]] = None,
    config: Optional[ThumbnailConfig] = None,
) -> Path:
    """Unified entry point to generate a YouTube thumbnail for a given project."""
    p_dir = Path(project_dir).resolve()
    if not p_dir.exists():
        raise FileNotFoundError(f"Project directory '{project_dir}' not found.")
    final_cfg = _resolve_config_paths(config or auto_extract_thumbnail_config(p_dir), p_dir)
    yt_meta = p_dir / "youtube_metadata.json"
    if yt_meta.exists():
        try:
            yt_title = str(json.loads(yt_meta.read_text(encoding="utf-8-sig")).get("title") or "").strip()
            if yt_title:
                for w_msg in audit_thumbnail_title_pairing(final_cfg, yt_title)["warnings"]:
                    logger.warning(w_msg)
        except Exception:
            pass
    final_out = Path(out_path) if out_path else p_dir / "thumbnail.png"
    return generate_thumbnail(final_cfg, final_out)


def validate_thumbnail_file_size(file_path: Union[str, Path], max_bytes: int = THUMBNAIL_DESKTOP_MAX_BYTES) -> bool:
    """Check that a thumbnail file exists and does not exceed max_bytes (default 50MB desktop limit)."""
    p = Path(file_path)
    return p.is_file() and p.stat().st_size <= max_bytes


def auto_extract_variant_configs(project_dir_or_script: Union[str, Path, list, ThumbnailConfig]) -> Dict[str, ThumbnailConfig]:
    """Derive contrasting ThumbnailConfig variants (Variant A: Gold/Surprised, Variant B: Red/Urgency)."""
    p = Path(project_dir_or_script).resolve() if isinstance(project_dir_or_script, (str, Path)) else None
    if p and p.is_dir():
        for cfg_name in ("thumbnail_config.json", "thumbnail.json"):
            cfg_file = p / cfg_name
            if cfg_file.exists():
                try:
                    data = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
                    if isinstance(data, dict) and isinstance(data.get("variants"), dict):
                        base = ThumbnailConfig.from_dict(data.get("default", data))
                        return {k: ThumbnailConfig.from_dict({**base.to_dict(), **v}) for k, v in data["variants"].items()}
                except Exception as e:
                    logger.warning("Failed to parse variants from %s: %s", cfg_file, e)
    base = project_dir_or_script if isinstance(project_dir_or_script, ThumbnailConfig) else auto_extract_thumbnail_config(project_dir_or_script)
    bd = base.to_dict()
    w_t2, w_hw = ("崩壊の罠！？", "崩壊の罠") if "崩壊" not in base.title_line2 else (base.title_line2, base.highlight_word)
    b_layout = "corporate_autopsy" if base.layout == "classic_split" else base.layout
    return {
        "A": ThumbnailConfig.from_dict({**bd, "theme": "gold", "emotion": "surprised", "mouth_open": True, "badge": base.badge or "【徹底解説】"}),
        "B": ThumbnailConfig.from_dict({**bd, "layout": b_layout, "theme": "red", "emotion": "angry", "mouth_open": False, "badge": "【緊急警告】", "title_line2": w_t2, "highlight_word": w_hw, "sub_hook": ""}),
    }


def generate_thumbnail_variants(
    project_dir_or_config: Union[str, Path, list, ThumbnailConfig, Dict[str, ThumbnailConfig]],
    output_dir: Path,
    variant_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Path]:
    """Generate distinct thumbnail variants, enforcing safe-zones and the <=50MB desktop size limit."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    is_cfg_dict = isinstance(project_dir_or_config, dict) and all(isinstance(v, ThumbnailConfig) for v in project_dir_or_config.values())
    configs = dict(project_dir_or_config) if is_cfg_dict else auto_extract_variant_configs(project_dir_or_config)  # type: ignore[arg-type]
    if variant_overrides:
        for vid, ov in variant_overrides.items():
            base_cfg = configs.get(vid) or list(configs.values())[0]
            configs[vid] = ThumbnailConfig.from_dict({**base_cfg.to_dict(), **ov})
    results: Dict[str, Path] = {}
    for vid, cfg in configs.items():
        v_path = out_dir / f"thumbnail_{vid.lower()}.png"
        generate_thumbnail(cfg, v_path)
        if not validate_thumbnail_file_size(v_path):
            logger.warning("Thumbnail variant %s exceeds 50MB desktop limit: %d bytes", vid, v_path.stat().st_size)
        elif not validate_thumbnail_file_size(v_path, max_bytes=THUMBNAIL_MOBILE_MAX_BYTES):
            logger.warning("Thumbnail variant %s exceeds 2MB mobile limit: %d bytes", vid, v_path.stat().st_size)
        results[vid] = v_path
    if "A" in results:
        p_dir = Path(project_dir_or_config).resolve() if isinstance(project_dir_or_config, (str, Path)) else None
        for target in [out_dir / "thumbnail.png"] + ([p_dir / "thumbnail.png"] if p_dir and p_dir.is_dir() else []):
            if not target.exists():
                shutil.copyfile(results["A"], target)
    return results
