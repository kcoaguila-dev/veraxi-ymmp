"""
16:9 Long-Form Rival-Grade Visual Cards for veraxi-ymmp.

Provides center-stage (1080x640) and full-bleed (1920x1080) PIL generators
modeled on top-performing Japanese Zundamon corporate/economic explainers:
  - 2-second opening disclaimer card (disclaimer_fullbleed.png)
  - Center-stage metric/headline card (fits between left/right characters)
  - Closing "Net Reactions" (ネットの反応) stacked comment card
"""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Optional, Sequence, Tuple, Union

from PIL import Image, ImageDraw

from veraxi_ymmp.graphics.broll_shorts import _fit_font, _load_broll_font

CENTER_STAGE_W = 1320
CENTER_STAGE_H = 700

COLOR_CARD_BG = (15, 23, 42, 242)
COLOR_CARD_SURFACE = (30, 41, 59, 255)
COLOR_CARD_BORDER = (71, 85, 105, 255)
COLOR_TEXT_MAIN = (248, 250, 252, 255)
COLOR_TEXT_MUTED = (148, 163, 184, 255)


def render_disclaimer_card(
    out_path: Union[str, Path],
    headline: str = "⚠ ちうい ⚠",
    lines: Sequence[str] = (
        "この動画は公開情報・統計データをもとに",
        "分かりやすく構成したエンタメ解説です。",
        "特定の企業・個人を誹謗中傷する意図はありません。",
    ),
) -> Path:
    """Render a 1920x1080 black-screen opening disclaimer card (0:00-0:02)."""
    img = Image.new("RGBA", (1920, 1080), (8, 10, 14, 255))
    draw = ImageDraw.Draw(img)

    h_font = _load_broll_font(84, bold=True)
    b_font = _load_broll_font(48, bold=True)

    draw.text((960, 270), headline, font=h_font, fill=(250, 204, 21, 255), anchor="mm", stroke_width=6, stroke_fill=(0, 0, 0, 255))

    start_y = 440
    for idx, line in enumerate(lines[:4]):
        draw.text(
            (960, start_y + idx * 92),
            line,
            font=b_font,
            fill=(248, 250, 252, 255),
            anchor="mm",
            stroke_width=4,
            stroke_fill=(0, 0, 0, 255),
        )

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, "PNG")
    return out


def render_center_stage_card(
    out_path: Union[str, Path],
    title: str,
    hero_value: str,
    sub_label: str = "",
    badge_text: str = "",
    accent_color: Tuple[int, int, int] = (56, 189, 248),
) -> Path:
    """Render a 1080x640 center-stage data/callout card for 16:9 dual-character framing."""
    img = Image.new("RGBA", (CENTER_STAGE_W, CENTER_STAGE_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [16, 16, CENTER_STAGE_W - 16, CENTER_STAGE_H - 16],
        radius=28,
        fill=COLOR_CARD_BG,
        outline=(*accent_color, 220),
        width=4,
    )

    if badge_text:
        b_font = _load_broll_font(28, bold=True)
        bw = int(draw.textlength(badge_text, font=b_font)) + 44
        draw.rounded_rectangle([52, 46, 52 + bw, 102], radius=14, fill=(*accent_color, 255))
        draw.text((52 + bw / 2, 74), badge_text, font=b_font, fill=(15, 23, 42, 255), anchor="mm")

    t_font = _fit_font(draw, title, _load_broll_font(44, bold=True), max_width=960, base_size=44, min_size=28)
    title_y = 160 if badge_text else 120
    draw.text((CENTER_STAGE_W // 2, title_y), title, font=t_font, fill=COLOR_TEXT_MAIN, anchor="mm")

    h_font = _fit_font(draw, hero_value, _load_broll_font(104, bold=True), max_width=960, base_size=104, min_size=48)
    draw.text((CENTER_STAGE_W // 2, 345), hero_value, font=h_font, fill=(*accent_color, 255), anchor="mm")

    if sub_label:
        s_font = _fit_font(draw, sub_label, _load_broll_font(34, bold=True), max_width=960, base_size=34, min_size=22)
        draw.text((CENTER_STAGE_W // 2, 510), sub_label, font=s_font, fill=COLOR_TEXT_MUTED, anchor="mm")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG")
    return out


def render_net_reactions_card(
    out_path: Union[str, Path],
    comments: Sequence[str],
    header: str = "ネットの反応",
) -> Path:
    """Render a 1080x640 stacked SNS/forum reactions board for the closing segment."""
    img = Image.new("RGBA", (CENTER_STAGE_W, CENTER_STAGE_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [16, 16, CENTER_STAGE_W - 16, CENTER_STAGE_H - 16],
        radius=28,
        fill=COLOR_CARD_BG,
        outline=COLOR_CARD_BORDER,
        width=3,
    )

    h_font = _load_broll_font(36, bold=True)
    draw.rounded_rectangle([48, 38, 330, 96], radius=14, fill=(249, 115, 22, 255))
    draw.text((189, 67), header, font=h_font, fill=(255, 255, 255, 255), anchor="mm")

    c_font = _load_broll_font(28, bold=True)
    y_cursor = 122
    for idx, raw in enumerate(comments[:3]):
        wrapped = "\n".join(textwrap.wrap(raw.strip(), width=30)[:2])
        box_h = 142
        draw.rounded_rectangle(
            [48, y_cursor, CENTER_STAGE_W - 48, y_cursor + box_h],
            radius=18,
            fill=COLOR_CARD_SURFACE,
            outline=COLOR_CARD_BORDER,
            width=2,
        )
        draw.text((76, y_cursor + 24), f"匿名ユーザー {idx + 1}", font=_load_broll_font(22, bold=True), fill=COLOR_TEXT_MUTED, anchor="lm")
        draw.multiline_text((76, y_cursor + 52), wrapped, font=c_font, fill=COLOR_TEXT_MAIN, spacing=8)
        y_cursor += box_h + 18

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG")
    return out


def render_financial_trend_chart(
    out_path: Union[str, Path],
    title: str,
    labels: Sequence[str],
    revenue_values: Sequence[float],
    profit_values: Optional[Sequence[float]] = None,
    revenue_label: str = "売上高",
    profit_label: str = "純利益",
    unit_label: str = "億円",
    highlight_index: Optional[int] = None,
    highlight_label: str = "",
) -> Path:
    """Render a 1320x700 dual-axis financial trend chart (bars + profit line)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    for fname in ("C:/Windows/Fonts/BIZ-UDPGothicB.ttc", "C:/Windows/Fonts/meiryob.ttc", "C:/Windows/Fonts/YuGothB.ttc"):
        if Path(fname).exists():
            font_manager.fontManager.addfont(fname)
            prop = font_manager.FontProperties(fname=fname)
            plt.rcParams["font.family"] = prop.get_name()
            break

    fig, ax1 = plt.subplots(figsize=(12.6, 6.2), dpi=100)
    fig.patch.set_facecolor("#F8FAFC")
    ax1.set_facecolor("#FFFFFF")

    x = list(range(len(labels)))
    bars = ax1.bar(x, revenue_values, width=0.58, color="#60A5FA", alpha=0.88, label=revenue_label, zorder=2)
    ax1.set_ylabel(f"{revenue_label}（{unit_label}）", fontsize=13, fontweight="bold", color="#1E3A8A")
    ax1.grid(axis="y", linestyle="--", alpha=0.45, color="#CBD5E1", zorder=1)
    ax1.set_xticks(x)
    step = max(1, len(labels) // 14)
    ax1.set_xticklabels([lbl if i % step == 0 else "" for i, lbl in enumerate(labels)], fontsize=11, color="#334155")

    if profit_values is not None and len(profit_values) == len(labels):
        ax2 = ax1.twinx()
        ax2.plot(x, profit_values, color="#DC2626", marker="o", linewidth=2.8, markersize=5, label=profit_label, zorder=4)
        ax2.set_ylabel(f"{profit_label}（{unit_label}）", fontsize=13, fontweight="bold", color="#991B1B")
        ax2.axhline(0, color="#64748B", linewidth=1.0, linestyle=":")
        lines_1, labels_1 = ax1.get_legend_handles_labels()
        lines_2, labels_2 = ax2.get_legend_handles_labels()
        ax1.legend(lines_1 + lines_2, labels_1 + labels_2, loc="upper left", frameon=True, facecolor="#FFFFFF")
    else:
        ax1.legend(loc="upper left", frameon=True, facecolor="#FFFFFF")

    if bars:
        max_idx = max(range(len(revenue_values)), key=lambda i: revenue_values[i])
        ax1.annotate(
            f"{revenue_values[max_idx]:,.0f}",
            xy=(max_idx, revenue_values[max_idx]),
            xytext=(0, 8),
            textcoords="offset points",
            ha="center",
            fontsize=11,
            fontweight="bold",
            color="#1E40AF",
        )

    if highlight_index is not None and 0 <= highlight_index < len(bars):
        from matplotlib.patches import Rectangle

        hb = bars[highlight_index]
        pad_x = 0.16
        y_lo = min(0.0, float(hb.get_y()))
        y_hi = max(0.0, float(hb.get_height()))
        y_span = max(1.0, max(revenue_values) - min(0.0, min(revenue_values)))
        rect = Rectangle(
            (hb.get_x() - pad_x, y_lo - y_span * 0.03),
            hb.get_width() + pad_x * 2,
            (y_hi - y_lo) + y_span * 0.08,
            linewidth=3.2,
            edgecolor="#DC2626",
            facecolor=(220 / 255.0, 38 / 255.0, 38 / 255.0, 0.10),
            zorder=5,
        )
        ax1.add_patch(rect)
        if highlight_label:
            ax1.annotate(
                highlight_label,
                xy=(highlight_index, y_hi),
                xytext=(0, 14),
                textcoords="offset points",
                ha="center",
                fontsize=12,
                fontweight="bold",
                color="#FFFFFF",
                bbox={"boxstyle": "round,pad=0.35", "facecolor": "#DC2626", "edgecolor": "#991B1B"},
                zorder=6,
            )

    ax1.set_title(title, fontsize=18, fontweight="bold", color="#0F172A", pad=14)
    plt.tight_layout()

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp_chart = out.with_suffix(".tmp_chart.png")
    fig.savefig(tmp_chart, dpi=100, facecolor="#F8FAFC")
    plt.close(fig)

    card = Image.new("RGBA", (CENTER_STAGE_W, CENTER_STAGE_H), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(card)
    cdraw.rounded_rectangle([8, 8, CENTER_STAGE_W - 8, CENTER_STAGE_H - 8], radius=24, fill=(248, 250, 252, 255), outline=(148, 163, 184, 255), width=4)
    with Image.open(tmp_chart) as ch_img:
        ch_rgba = ch_img.convert("RGBA").resize((CENTER_STAGE_W - 44, CENTER_STAGE_H - 44), Image.Resampling.LANCZOS)
        card.alpha_composite(ch_rgba, dest=(22, 22))
    tmp_chart.unlink(missing_ok=True)
    card.save(out, "PNG")
    return out


def render_framed_photo_card(
    out_path: Union[str, Path],
    photo_path: Union[str, Path],
    caption: str = "",
    source_credit: str = "",
) -> Path:
    """Render a 1320x700 center-stage framed photo card with optional title and source credit."""
    card = Image.new("RGBA", (CENTER_STAGE_W, CENTER_STAGE_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle([8, 8, CENTER_STAGE_W - 8, CENTER_STAGE_H - 8], radius=24, fill=(248, 250, 252, 248), outline=(71, 85, 105, 255), width=4)

    top_pad = 86 if caption else 24
    if caption:
        c_font = _fit_font(draw, caption, _load_broll_font(38, bold=True), max_width=CENTER_STAGE_W - 80, base_size=38, min_size=24)
        draw.text((CENTER_STAGE_W // 2, 48), caption, font=c_font, fill=(15, 23, 42, 255), anchor="mm")

    src_p = Path(photo_path)
    if src_p.exists():
        with Image.open(src_p) as pim:
            pw, ph = pim.size
            avail_w, avail_h = CENTER_STAGE_W - 64, CENTER_STAGE_H - top_pad - 32
            scale = min(avail_w / float(max(1, pw)), avail_h / float(max(1, ph)))
            nw, nh = max(1, int(round(pw * scale))), max(1, int(round(ph * scale)))
            resized = pim.convert("RGBA").resize((nw, nh), Image.Resampling.LANCZOS)
            px = (CENTER_STAGE_W - nw) // 2
            py = top_pad + (avail_h - nh) // 2
            card.alpha_composite(resized, dest=(px, py))

    if source_credit:
        s_font = _load_broll_font(22, bold=True)
        sw = int(draw.textlength(source_credit, font=s_font)) + 28
        draw.rounded_rectangle([28, CENTER_STAGE_H - 58, 28 + sw, CENTER_STAGE_H - 22], radius=10, fill=(15, 23, 42, 210))
        draw.text((28 + sw / 2, CENTER_STAGE_H - 40), source_credit, font=s_font, fill=(248, 250, 252, 255), anchor="mm")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    card.save(out, "PNG")
    return out


def render_document_callout_card(
    out_path: Union[str, Path],
    title: str,
    quote_lines: Sequence[str],
    highlight_text: str,
    source_label: str = "",
    badge_text: str = "調査資料",
) -> Path:
    """Render a 1320x700 primary-source document excerpt card with a bold red callout box."""
    card = Image.new("RGBA", (CENTER_STAGE_W, CENTER_STAGE_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(
        [8, 8, CENTER_STAGE_W - 8, CENTER_STAGE_H - 8],
        radius=24,
        fill=(248, 250, 252, 252),
        outline=(71, 85, 105, 255),
        width=4,
    )

    if badge_text:
        b_font = _load_broll_font(26, bold=True)
        bw = int(draw.textlength(badge_text, font=b_font)) + 40
        draw.rounded_rectangle([40, 32, 40 + bw, 84], radius=12, fill=(220, 38, 38, 255))
        draw.text((40 + bw / 2, 58), badge_text, font=b_font, fill=(255, 255, 255, 255), anchor="mm")

    t_font = _fit_font(draw, title, _load_broll_font(40, bold=True), max_width=CENTER_STAGE_W - 120, base_size=40, min_size=26)
    draw.text((CENTER_STAGE_W // 2, 128), title, font=t_font, fill=(15, 23, 42, 255), anchor="mm")

    q_font = _load_broll_font(30, bold=False)
    y_cur = 186
    for raw_ln in quote_lines[:4]:
        for wrapped_ln in textwrap.wrap(raw_ln.strip(), width=36)[:2]:
            draw.text((68, y_cur), wrapped_ln, font=q_font, fill=(51, 65, 85, 255), anchor="lm")
            y_cur += 44

    box_top = max(y_cur + 14, 390)
    box_bot = min(CENTER_STAGE_H - 84, box_top + 160)
    draw.rounded_rectangle(
        [52, box_top, CENTER_STAGE_W - 52, box_bot],
        radius=18,
        fill=(254, 226, 226, 255),
        outline=(220, 38, 38, 255),
        width=6,
    )
    hl_font = _fit_font(draw, highlight_text, _load_broll_font(44, bold=True), max_width=CENTER_STAGE_W - 150, base_size=44, min_size=26)
    draw.text((CENTER_STAGE_W // 2, (box_top + box_bot) // 2), highlight_text, font=hl_font, fill=(153, 27, 27, 255), anchor="mm")

    if source_label:
        s_font = _load_broll_font(22, bold=True)
        draw.text((CENTER_STAGE_W - 48, CENTER_STAGE_H - 40), f"出典：{source_label}", font=s_font, fill=(100, 116, 139, 255), anchor="rm")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    card.save(out, "PNG")
    return out
