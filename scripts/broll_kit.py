"""Reusable B-Roll & Chart Generator for veraxi-ymmp (1480x620 safe-zone).

Usage examples:
  # 1) Kaka-style 1-line pure-white title card + optional progressive _p1
  python scripts/broll_kit.py title --bg photo.jpg --title "NV1(1995年)の誤算" --sub "25万個 → 24.9万個返品" --out broll/slide_06.png --p1

  # 2) 2-panel comparison chart (with optional _p1 blank right panel)
  python scripts/broll_kit.py chart --spec chart_spec.json --out broll/kw_10.png --p1
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

SAFE_W = 1480
SAFE_H = 620
FONT_CANDIDATES = [
    "C:/Windows/Fonts/YuGothB.ttc",
    "C:/Windows/Fonts/meiryob.ttc",
    "C:/Windows/Fonts/msgothic.ttc",
]


def _pick_font(size: int) -> ImageFont.FreeTypeFont:
    font_path = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[-1])
    return ImageFont.truetype(font_path, size)


def _cover_crop(img: Image.Image, w: int = SAFE_W, h: int = SAFE_H, brightness: float = 0.55) -> Image.Image:
    rgb = img.convert("RGB")
    sw, sh = rgb.size
    scale = max(w / sw, h / sh)
    nw, nh = int(sw * scale), int(sh * scale)
    resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
    left, top = (nw - w) // 2, (nh - h) // 2
    cropped = resized.crop((left, top, left + w, top + h))
    return ImageEnhance.Brightness(cropped).enhance(brightness).convert("RGBA")


def _draw_outlined_centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    y: int,
    font: ImageFont.FreeTypeFont,
    fill: Tuple[int, int, int, int],
    w: int = SAFE_W,
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=10)
    tw = bbox[2] - bbox[0]
    x = (w - tw) // 2
    draw.text((x, y), text, font=font, fill=fill, stroke_width=10, stroke_fill=(0, 0, 0, 255))


def build_title_card(
    bg_path: Optional[Path],
    title: str,
    sub: Optional[str],
    out_path: Path,
    make_p1: bool = False,
) -> None:
    """Generate a Kaka-style 1480x620 title card (and optional _p1 progressive reveal)."""
    if bg_path and bg_path.exists():
        bg = _cover_crop(Image.open(bg_path))
    else:
        bg = Image.new("RGBA", (SAFE_W, SAFE_H), (15, 23, 42, 235))

    f_big = _pick_font(96)
    f_sub = _pick_font(80)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if make_p1 and sub:
        p1 = bg.copy()
        d_p1 = ImageDraw.Draw(p1)
        _draw_outlined_centered(d_p1, title, 250, f_big, (255, 255, 255, 255))
        p1_path = out_path.with_name(f"{out_path.stem}_p1{out_path.suffix}")
        p1.save(p1_path)

    full = bg.copy()
    d_full = ImageDraw.Draw(full)
    if sub:
        _draw_outlined_centered(d_full, title, 170, f_big, (255, 255, 255, 255))
        _draw_outlined_centered(d_full, sub, 330, f_sub, (255, 70, 70, 255))
    else:
        _draw_outlined_centered(d_full, title, 250, f_big, (255, 255, 255, 255))
    full.save(out_path)


def build_two_panel_chart(spec: Dict[str, Any], out_path: Path, make_p1: bool = False) -> None:
    """Generate a 1472x640 2-panel Matplotlib comparison chart from JSON spec."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "MS Gothic"]
    plt.rcParams["axes.unicode_minus"] = False

    def _render(show_right: bool, target: Path) -> None:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.72, 6.40), dpi=100)
        fig.patch.set_facecolor("white")
        fig.suptitle(spec["suptitle"], fontsize=21, fontweight="bold", y=0.96, color="#111827")

        x_labels = spec["x_labels"]
        left = spec["left"]
        bars1 = ax1.bar(x_labels, left["values"], color=left["colors"], width=0.45)
        ax1.set_title(left["title"], fontsize=17, fontweight="bold", pad=14)
        ax1.set_ylim(*left["ylim"])
        ax1.grid(axis="y", linestyle="--", alpha=0.4)
        ax1.spines["top"].set_visible(False)
        ax1.spines["right"].set_visible(False)
        ax1.tick_params(axis="both", labelsize=14)
        for bar, lbl, col in zip(bars1, left["labels"], left["colors"]):
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + left.get("label_offset", 35),
                lbl,
                ha="center",
                va="bottom",
                fontsize=16,
                fontweight="bold",
                color=col,
            )

        right = spec["right"]
        ax2.set_title(right["title"], fontsize=17, fontweight="bold", pad=14)
        ax2.set_ylim(*right["ylim"])
        ax2.axhline(0, color="#374151", linewidth=1.2)
        ax2.grid(axis="y", linestyle="--", alpha=0.4)
        ax2.spines["top"].set_visible(False)
        ax2.spines["right"].set_visible(False)
        ax2.set_xticks(range(len(x_labels)))
        ax2.set_xticklabels(x_labels)
        ax2.set_xlim(-0.5, len(x_labels) - 0.5)
        ax2.tick_params(axis="both", labelsize=14)
        if show_right:
            ax2.bar(range(len(x_labels)), right["values"], color=right["colors"], width=0.45)
            for idx, (val, lbl, col) in enumerate(zip(right["values"], right["labels"], right["colors"])):
                va = "bottom" if val >= 0 else "top"
                off = right.get("label_offset", 35) * (1 if val >= 0 else -1)
                ax2.text(idx, val + off, lbl, ha="center", va=va, fontsize=15, fontweight="bold", color=col)

        plt.tight_layout(rect=[0.02, 0.02, 0.98, 0.90])
        target.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(target, dpi=100)
        plt.close(fig)

    if make_p1:
        _render(False, out_path.with_name(f"{out_path.stem}_p1{out_path.suffix}"))
    _render(True, out_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Reusable B-roll & chart kit for veraxi-ymmp.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_title = sub.add_parser("title", help="Generate Kaka-style 1480x620 title card")
    p_title.add_argument("--bg", type=Path, default=None)
    p_title.add_argument("--title", required=True)
    p_title.add_argument("--sub", default=None)
    p_title.add_argument("--out", type=Path, required=True)
    p_title.add_argument("--p1", action="store_true")

    p_chart = sub.add_parser("chart", help="Generate 2-panel comparison chart")
    p_chart.add_argument("--spec", type=Path, required=True)
    p_chart.add_argument("--out", type=Path, required=True)
    p_chart.add_argument("--p1", action="store_true")

    args = parser.parse_args()
    if args.cmd == "title":
        build_title_card(args.bg, args.title, args.sub, args.out, make_p1=args.p1)
    elif args.cmd == "chart":
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        build_two_panel_chart(spec, args.out, make_p1=args.p1)


if __name__ == "__main__":
    main()
