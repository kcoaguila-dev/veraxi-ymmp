"""
HTML/CSS + Playwright YouTube Thumbnail Renderer.

Modeled directly after top-performing Japanese Zundamon finance outliers:
- Bright, high-contrast scene or glowing market ticker background
- Expressive mascot positioned cleanly above the lower headline band
- Full-width bottom Fukuro-moji (袋文字) in pure #FFFFFF + #FFD400 yellow
  with thick black inner stroke and crisp white outer rim
"""

from __future__ import annotations

import base64
import html
import logging
import math
import mimetypes
from pathlib import Path
from typing import Any, Dict, Optional, Union

from PIL import Image

logger = logging.getLogger(__name__)

_HTML_THEMES: Dict[str, Dict[str, str]] = {
    "red": {"yellow": "#FFD400", "glow": "rgba(239, 68, 68, 0.28)"},
    "gold": {"yellow": "#FFD400", "glow": "rgba(245, 158, 11, 0.25)"},
    "amber": {"yellow": "#FFD400", "glow": "rgba(245, 158, 11, 0.25)"},
    "blue": {"yellow": "#FFD400", "glow": "rgba(56, 189, 248, 0.25)"},
    "cyan": {"yellow": "#FFD400", "glow": "rgba(34, 211, 238, 0.25)"},
}


def _file_to_data_uri(path: Optional[Union[str, Path]]) -> str:
    """Read a local image file and return an embedded data URI, or empty string."""
    if not path:
        return ""
    p = Path(path)
    if not p.is_file():
        return ""
    mime, _ = mimetypes.guess_type(str(p))
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime or 'image/png'};base64,{b64}"


def _build_stroke_shadow(radius: int, color: str, steps: int = 24) -> str:
    """Generate a crisp multi-directional CSS text-shadow ring."""
    parts = []
    for i in range(steps):
        ang = (2.0 * math.pi * i) / steps
        dx = round(math.cos(ang) * radius, 1)
        dy = round(math.sin(ang) * radius, 1)
        parts.append(f"{dx}px {dy}px 0 {color}")
    return ", ".join(parts)


def _build_thumbnail_css(
    w: int,
    h: int,
    bg_uri: str,
    palette: Dict[str, str],
) -> str:
    """Build CSS matching the clean 3.8x/2.6x rival Fukuro-moji composition."""
    scale = w / 1920.0
    l1_size = int(146 * scale)
    l2_size = int(245 * scale)
    pad_x = int(56 * scale)
    max_text_w = int(w - pad_x * 2)

    dark_stroke_1 = _build_stroke_shadow(max(10, int(18 * scale)), "#05070B", steps=24)
    white_rim_1 = _build_stroke_shadow(max(14, int(25 * scale)), "#FFFFFF", steps=24)
    dark_stroke_2 = _build_stroke_shadow(max(13, int(24 * scale)), "#05070B", steps=28)
    white_rim_2 = _build_stroke_shadow(max(18, int(33 * scale)), "#FFFFFF", steps=28)

    bg_css = (
        f"background-image: url('{bg_uri}'); background-size: cover; background-position: center 35%;"
        if bg_uri
        else "background: radial-gradient(circle at 50% 35%, #1E293B 0%, #0B1120 80%);"
    )

    return f"""
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden;
    font-family: "Noto Sans JP", "Meiryo", "Yu Gothic", sans-serif;
    background: #07090F;
  }}
  .canvas {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; }}
  .bg-layer {{
    position: absolute; inset: -10px; {bg_css}
    filter: contrast(1.18) saturate(1.22) brightness(0.98);
  }}
  .scrim {{
    position: absolute; inset: 0;
    background:
      radial-gradient(circle at 55% 32%, {palette["glow"]} 0%, transparent 55%),
      linear-gradient(180deg, rgba(6, 9, 18, 0.08) 0%, rgba(6, 9, 18, 0.22) 55%, rgba(6, 9, 18, 0.68) 100%);
  }}
  .mascot-wrap {{
    position: absolute; right: {int(60 * scale)}px; bottom: {int(-140 * scale)}px;
    height: 112%; z-index: 4; display: flex; align-items: flex-end; pointer-events: none;
  }}
  .mascot-wrap img {{
    height: 100%; width: auto; object-fit: contain;
    filter: drop-shadow(0 {int(12 * scale)}px {int(24 * scale)}px rgba(0,0,0,0.65));
  }}
  .headline-block {{
    position: absolute; left: {pad_x}px; bottom: {int(38 * scale)}px; width: {max_text_w}px;
    display: flex; flex-direction: column; gap: {int(6 * scale)}px;
    z-index: 6;
  }}
  .line-wrap {{ position: relative; display: inline-block; white-space: nowrap; line-height: 1.04; }}
  .fukuro-base {{ display: inline-block; font-weight: 900; letter-spacing: -0.02em; }}
  .line1-rim {{
    font-size: {l1_size}px; color: #FFFFFF;
    text-shadow: {white_rim_1}, 0 {int(10 * scale)}px {int(20 * scale)}px rgba(0,0,0,0.85);
  }}
  .line1-stroke {{
    position: absolute; left: 0; top: 0; font-size: {l1_size}px;
    color: #05070B; text-shadow: {dark_stroke_1};
  }}
  .line1-fill {{
    position: absolute; left: 0; top: 0; font-size: {l1_size}px; color: #FFFFFF;
  }}
  .line2-rim {{
    font-size: {l2_size}px; color: #FFFFFF;
    text-shadow: {white_rim_2}, 0 {int(14 * scale)}px {int(26 * scale)}px rgba(0,0,0,0.90);
  }}
  .line2-stroke {{
    position: absolute; left: 0; top: 0; font-size: {l2_size}px;
    color: #05070B; text-shadow: {dark_stroke_2};
  }}
  .line2-fill {{
    position: absolute; left: 0; top: 0; font-size: {l2_size}px; color: {palette["yellow"]};
  }}
"""


def _build_comic_split_css(w: int, h: int, bg_uri: str) -> str:
    """CSS for the 1.37M-view 2-panel Before/After comic split layout."""
    scale = w / 1920.0
    top_size = int(152 * scale)
    bub_size = int(52 * scale)
    white_stroke = _build_stroke_shadow(max(10, int(18 * scale)), "#FFFFFF", steps=24)
    bg_css = (
        f"background-image: url('{bg_uri}'); background-size: cover; background-position: center;"
        if bg_uri
        else "background: #1E293B;"
    )
    return f"""
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {w}px; height: {h}px; overflow: hidden;
    font-family: "Noto Sans JP", "Meiryo", "Yu Gothic", sans-serif; background: #000;
  }}
  .canvas {{ position: relative; width: {w}px; height: {h}px; overflow: hidden; }}
  .top-band {{
    position: absolute; top: 0; left: 0; right: 0; height: 21%;
    background: #05070B; z-index: 8; display: flex; align-items: center; justify-content: center;
    border-bottom: {max(4, int(6 * scale))}px solid #000;
  }}
  .top-wrap {{ position: relative; display: inline-block; white-space: nowrap; }}
  .top-stroke {{
    font-size: {top_size}px; font-weight: 900; color: #FFFFFF;
    text-shadow: {white_stroke}, 0 {int(10 * scale)}px {int(20 * scale)}px rgba(0,0,0,0.9);
  }}
  .top-fill {{
    position: absolute; left: 0; top: 0; font-size: {top_size}px; font-weight: 900;
    background: linear-gradient(180deg, #FF3B3B 0%, #B91C1C 70%, #7F1D1D 100%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
  }}
  .panels {{
    position: absolute; top: 21%; left: 0; right: 0; bottom: 0; display: flex;
  }}
  .panel {{ position: relative; width: 50%; height: 100%; overflow: hidden; }}
  .panel-left {{ border-right: {max(5, int(8 * scale))}px solid #05070B; }}
  .panel-bg {{ position: absolute; inset: 0; {bg_css} }}
  .panel-left .panel-bg {{ filter: brightness(1.12) saturate(1.25); }}
  .panel-right .panel-bg {{ filter: contrast(1.25) saturate(1.3) brightness(0.68); }}
  .panel-left .panel-tint {{
    position: absolute; inset: 0;
    background: radial-gradient(circle at 35% 35%, rgba(56, 189, 248, 0.25) 0%, rgba(14, 116, 144, 0.35) 100%);
  }}
  .panel-right .panel-tint {{
    position: absolute; inset: 0;
    background: radial-gradient(circle at 60% 40%, rgba(220, 38, 38, 0.48) 0%, rgba(69, 10, 10, 0.72) 100%);
  }}
  .panel-char {{
    position: absolute; left: 50%; bottom: {int(-80 * scale)}px; transform: translateX(-45%);
    height: 98%; z-index: 4; pointer-events: none;
  }}
  .panel-char img {{
    height: 100%; width: auto; object-fit: contain;
    filter: drop-shadow(0 {int(10 * scale)}px {int(20 * scale)}px rgba(0,0,0,0.65));
  }}
  .bubble {{
    position: absolute; left: {int(32 * scale)}px; right: {int(32 * scale)}px; bottom: {int(34 * scale)}px;
    background: #FFFFFF; border: {max(5, int(8 * scale))}px solid #22C55E;
    border-radius: {int(28 * scale)}px; padding: {int(18 * scale)}px {int(24 * scale)}px;
    text-align: center; font-size: {bub_size}px; font-weight: 900; color: #111827;
    box-shadow: 0 {int(10 * scale)}px {int(22 * scale)}px rgba(0,0,0,0.55); z-index: 6;
    white-space: nowrap;
  }}
  .panel-right .bubble {{ border-color: #EF4444; }}
  .center-arrow {{
    position: absolute; left: 50%; top: 56%; transform: translate(-50%, -50%);
    z-index: 9; filter: drop-shadow(0 {int(8 * scale)}px {int(14 * scale)}px rgba(0,0,0,0.8));
  }}
"""


def _build_comic_split_html(config: Any) -> str:
    """Build HTML for the 2-panel Before/After comic split thumbnail."""
    from veraxi_ymmp.graphics.thumbnail import resolve_character_face

    w = int(getattr(config, "width", 1920) or 1920)
    h = int(getattr(config, "height", 1080) or 1080)
    bg_uri = _file_to_data_uri(getattr(config, "bg_path", None))
    char_name = getattr(config, "character", "ずんだもん") or "ずんだもん"
    left_uri = _file_to_data_uri(resolve_character_face(char_name, "excited", True))
    right_uri = _file_to_data_uri(resolve_character_face(char_name, "sad", True) or resolve_character_face(char_name, "surprised", True))

    top_text = html.escape((getattr(config, "title_line1", "") or "日銀利上げを信じた結果…").strip())
    left_bub = html.escape((getattr(config, "eyebrow_text", "") or "利上げで円高なのだ♪").strip())
    right_bub = html.escape((getattr(config, "stat_callout", "") or "物価高が止まらないのだ…").strip())

    css = _build_comic_split_css(w, h, bg_uri)
    s = w / 1920.0
    aw, ah = int(200 * s), int(150 * s)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head><meta charset="utf-8" /><style>{css}</style></head>
<body>
  <div class="canvas">
    <div class="top-band">
      <div class="top-wrap">
        <span class="top-stroke">{top_text}</span>
        <span class="top-fill">{top_text}</span>
      </div>
    </div>
    <div class="panels">
      <div class="panel panel-left">
        <div class="panel-bg"></div><div class="panel-tint"></div>
        <div class="panel-char"><img src="{left_uri}" alt="left" /></div>
        <div class="bubble">{left_bub}</div>
      </div>
      <div class="panel panel-right">
        <div class="panel-bg"></div><div class="panel-tint"></div>
        <div class="panel-char"><img src="{right_uri}" alt="right" /></div>
        <div class="bubble">{right_bub}</div>
      </div>
    </div>
    <svg class="center-arrow" width="{aw}" height="{ah}" viewBox="0 0 200 150">
      <defs><linearGradient id="ag" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#22C55E"/><stop offset="45%" stop-color="#FACC15"/><stop offset="100%" stop-color="#EF4444"/></linearGradient></defs>
      <polygon points="10,40 105,40 105,10 190,75 105,140 105,110 10,110" fill="url(#ag)" stroke="#05070B" stroke-width="10" stroke-linejoin="round"/>
    </svg>
  </div>
  <script>
    const maxTop = {int(w * 0.92)};
    const tS = document.querySelector('.top-stroke'), tF = document.querySelector('.top-fill');
    if (tS && tF) {{
      let sz = parseFloat(getComputedStyle(tS).fontSize);
      while (tS.getBoundingClientRect().width > maxTop && sz > 52) {{ sz -= 4; tS.style.fontSize = sz + 'px'; tF.style.fontSize = sz + 'px'; }}
    }}
  </script>
</body>
</html>"""


def build_thumbnail_html(
    config: Any,
    char_path: Optional[Path] = None,
) -> str:
    """Build self-contained HTML/CSS for a 16:9 YouTube thumbnail."""
    if str(getattr(config, "layout", "") or "").lower() == "comic_split":
        return _build_comic_split_html(config)
    w = int(getattr(config, "width", 1920) or 1920)
    h = int(getattr(config, "height", 1080) or 1080)
    theme_key = str(getattr(config, "theme", "red") or "red").lower()
    palette = _HTML_THEMES.get(theme_key, _HTML_THEMES["red"])

    bg_uri = _file_to_data_uri(getattr(config, "bg_path", None))
    char_uri = _file_to_data_uri(char_path)

    t1 = html.escape((getattr(config, "title_line1", "") or "").strip())
    t2 = html.escape((getattr(config, "title_line2", "") or "").strip())

    css = _build_thumbnail_css(w, h, bg_uri, palette)
    char_scale = float(getattr(config, "character_scale", 1.0) or 1.0)
    char_h = int(112 * min(1.15, max(0.85, char_scale)))
    char_html = f'<div class="mascot-wrap" style="height: {char_h}%;"><img src="{char_uri}" alt="mascot" /></div>' if char_uri else ""

    def _fukuro_div(cls: str, text: str) -> str:
        if not text:
            return ""
        return (
            f'<div class="line-wrap">'
            f'<span class="fukuro-base {cls}-rim">{text}</span>'
            f'<span class="fukuro-base {cls}-stroke">{text}</span>'
            f'<span class="fukuro-base {cls}-fill">{text}</span>'
            f"</div>"
        )

    max_text_w = int(w - int(56 * (w / 1920.0)) * 2)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head><meta charset="utf-8" /><style>{css}</style></head>
<body>
  <div class="canvas">
    <div class="bg-layer"></div>
    <div class="scrim"></div>
    {char_html}
    <div class="headline-block">{_fukuro_div("line1", t1)}{_fukuro_div("line2", t2)}</div>
  </div>
  <script>
    const maxW = {max_text_w};
    document.querySelectorAll('.line-wrap').forEach((wrap) => {{
      const els = wrap.querySelectorAll('.fukuro-base');
      if (!els.length) return;
      let sz = parseFloat(getComputedStyle(els[0]).fontSize);
      while (els[0].getBoundingClientRect().width > maxW && sz > 48) {{
        sz -= 4;
        els.forEach((el) => {{ el.style.fontSize = sz + 'px'; }});
      }}
    }});
  </script>
</body>
</html>"""


def _launch_playwright_browser(p: Any) -> Any:
    """Launch headless Chromium, falling back to system Chrome or Edge."""
    try:
        return p.chromium.launch(headless=True)
    except Exception:
        pass
    for channel in ("chrome", "msedge"):
        try:
            return p.chromium.launch(channel=channel, headless=True)
        except Exception:
            continue
    raise RuntimeError("No Playwright Chromium, Chrome, or Edge browser available.")


def render_html_thumbnail(
    config: Any,
    out_path: Path,
    char_path: Optional[Path] = None,
) -> Path:
    """Render a 16:9 YouTube thumbnail via HTML/CSS + Playwright and save as PNG."""
    from playwright.sync_api import sync_playwright

    w = int(getattr(config, "width", 1920) or 1920)
    h = int(getattr(config, "height", 1080) or 1080)
    markup = build_thumbnail_html(config, char_path=char_path)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = _launch_playwright_browser(p)
        try:
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            page.set_content(markup, wait_until="load")
            page.screenshot(path=str(out_path), type="png")
        finally:
            browser.close()

    with Image.open(out_path) as im:
        if im.size != (w, h):
            im.resize((w, h), Image.Resampling.LANCZOS).save(out_path)
    logger.info("HTML/Playwright thumbnail saved: %s", out_path)
    return out_path
