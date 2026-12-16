"""
Rival-grade visual asset fetcher & cutaway assignment for Veraxi YMMP.

Sources:
- Irasutoya (irasutoya.com Blogger JSON feed) transparent PNG cutouts for reactions & business concepts
- Wikipedia REST API / Wikimedia Commons API for real-world corporate, founder, hardware, and facility photos
Zero generative AI images.
"""

from __future__ import annotations

import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image

_UA_BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
_UA_WIKI = "VeraxiYMMP/1.0 (https://github.com/kcoaguila-dev/veraxi-ymmp; contact@veraxi.dev)"

DEFAULT_IRASUTOYA_PACK: List[Tuple[str, str]] = [
    ("bankrupt.png", "破産"),
    ("chart_up.png", "株価 上昇"),
    ("chart_down.png", "株価 下落"),
    ("meeting_sleep.png", "会議 居眠り"),
    ("handshake.png", "握手 ビジネス"),
    ("lightbulb.png", "ひらめき 電球"),
    ("engineer_pc.png", "プログラマー"),
    ("shock_pc.png", "パソコン ショック"),
    ("angry_boss.png", "怒る 上司"),
    ("semiconductor.png", "電子回路"),
    ("ai_robot.png", "人工知能 ロボット"),
    ("smartphone_shock.png", "スマホ 驚く"),
    ("banzai.png", "万歳 ビジネス"),
    ("thinking.png", "悩む ビジネス"),
    ("factory.png", "工場 建物"),
    ("presentation.png", "プレゼンテーション"),
]


def _http_get(url: str, user_agent: str = _UA_BROWSER, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return bytes(resp.read())


def fetch_irasutoya_pack(
    dest_dir: Path = Path("assets/irasutoya"),
    queries: Sequence[Tuple[str, str]] = DEFAULT_IRASUTOYA_PACK,
) -> Dict[str, str]:
    """Fetch missing transparent PNG cutouts from irasutoya.com JSON feed into ``dest_dir``."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    results: Dict[str, str] = {}

    for fname, q in queries:
        out_p = dest_dir / fname
        if out_p.exists():
            results[fname] = "exists"
            continue
        try:
            feed_url = (
                "https://www.irasutoya.com/feeds/posts/default?alt=json&max-results=5&q="
                + urllib.parse.quote(q)
            )
            payload = json.loads(_http_get(feed_url).decode("utf-8", errors="replace"))
            entries = (payload.get("feed") or {}).get("entry", [])
            saved = False
            for entry in entries:
                content_html = str((entry.get("content") or {}).get("$t", ""))
                imgs = re.findall(
                    r"https://(?:blogger\.googleusercontent\.com|\d\.bp\.blogspot\.com)/[^\s\"'<>]+\.png",
                    content_html,
                )
                thumb_url = str((entry.get("media$thumbnail") or {}).get("url", ""))
                if thumb_url:
                    imgs.append(re.sub(r"/s\d+(-c)?/", "/s800/", thumb_url))
                for iu in imgs:
                    iu_hi = re.sub(r"/s\d+(-c)?/", "/s800/", iu)
                    try:
                        data = _http_get(iu_hi)
                        im = Image.open(io.BytesIO(data)).convert("RGBA")
                        if im.width >= 200 and im.height >= 200 and im.getchannel("A").getextrema()[0] == 0:
                            im.save(out_p, "PNG")
                            title = str((entry.get("title") or {}).get("$t", ""))
                            results[fname] = f"ok:{im.size[0]}x{im.size[1]}:{title}"
                            saved = True
                            break
                    except Exception:
                        continue
                if saved:
                    break
            if not saved:
                results[fname] = "miss"
            time.sleep(0.2)
        except Exception as e:
            results[fname] = f"err:{e}"

    return results


def fetch_wikimedia_photos(
    items: Sequence[Tuple[str, str]],
    dest_dir: Path,
) -> Dict[str, str]:
    """
    Fetch real-world JPEG/PNG photos via Wikipedia REST Summary API (primary)
    or Wikimedia Commons search API (fallback).
    ``items`` entries are ``(filename, wikipedia_page_title_or_search_query)``.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    results: Dict[str, str] = {}

    for fname, query in items:
        out_p = dest_dir / fname
        if out_p.exists():
            results[fname] = "exists"
            continue
        saved = False
        # 1. Wikipedia REST page summary (fast, clean, high-res lead image)
        try:
            slug = urllib.parse.quote(query.replace(" ", "_"))
            wp_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
            wp_data = json.loads(_http_get(wp_url, user_agent=_UA_WIKI).decode("utf-8", errors="replace"))
            img_url = (wp_data.get("originalimage") or {}).get("source") or (wp_data.get("thumbnail") or {}).get("source")
            if img_url and not str(img_url).lower().endswith(".svg"):
                data = _http_get(str(img_url), user_agent=_UA_WIKI)
                im = Image.open(io.BytesIO(data)).convert("RGB")
                if max(im.size) > 1600:
                    im.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                if im.width >= 480 and im.height >= 300:
                    im.save(out_p, "JPEG", quality=90)
                    results[fname] = f"ok:wiki:{im.size[0]}x{im.size[1]}"
                    saved = True
        except Exception:
            pass

        # 2. Fallback: Wikimedia Commons API
        if not saved:
            try:
                api_url = (
                    "https://commons.wikimedia.org/w/api.php?"
                    + urllib.parse.urlencode(
                        {
                            "action": "query",
                            "format": "json",
                            "generator": "search",
                            "gsrsearch": query,
                            "gsrnamespace": "6",
                            "gsrlimit": "6",
                            "prop": "imageinfo",
                            "iiprop": "url|size|mime",
                            "iiurlwidth": "1400",
                        }
                    )
                )
                payload = json.loads(_http_get(api_url, user_agent=_UA_WIKI).decode("utf-8", errors="replace"))
                pages = list((payload.get("query") or {}).get("pages", {}).values())
                for pg in pages:
                    ii = (pg.get("imageinfo") or [{}])[0]
                    mime = str(ii.get("mime", ""))
                    if mime not in ("image/jpeg", "image/png"):
                        continue
                    if int(ii.get("width", 0)) < 640 or int(ii.get("height", 0)) < 360:
                        continue
                    dl_url = ii.get("thumburl") or ii.get("url")
                    if not dl_url:
                        continue
                    data = _http_get(str(dl_url), user_agent=_UA_WIKI)
                    im = Image.open(io.BytesIO(data)).convert("RGB")
                    if im.width >= 640 and im.height >= 360:
                        im.save(out_p, "JPEG", quality=90)
                        results[fname] = f"ok:commons:{im.size[0]}x{im.size[1]}"
                        saved = True
                        break
            except Exception as e:
                results[fname] = f"err:{e}"

        if not saved and fname not in results:
            results[fname] = "miss"
        time.sleep(0.5)

    return results


_NPC_KEYWORD_RULES: List[Tuple[Tuple[str, ...], str]] = [
    (("倒産", "破産", "資金が尽き", "残り30日", "現金"), "bankrupt.png"),
    (("赤字", "損失", "減益", "暴落", "110億ドル", "吹き飛"), "chart_down.png"),
    (("最高", "時価総額", "急成長", "独り占め", "爆上げ", "逆転"), "chart_up.png"),
    (("大企業病", "会議", "社内政治", "停滞", "先送り"), "meeting_sleep.png"),
    (("契約", "出資", "株式", "買収", "提携", "セガ", "入交"), "handshake.png"),
    (("ひらめ", "アイデア", "エミュレータ", "発想", "CUDA", "デニーズ"), "lightbulb.png"),
    (("開発", "コード", "設計", "プログラム", "エンジニア"), "engineer_pc.png"),
    (("失敗", "ショック", "否定", "返品", "問題"), "shock_pc.png"),
    (("怒", "辞任", "解任", "責任"), "angry_boss.png"),
    (("チップ", "半導体", "GPU", "CPU", "ウェハ", "テープアウト"), "semiconductor.png"),
    (("AI", "OpenAI", "AlexNet", "ディープラーニング", "人工知能"), "ai_robot.png"),
    (("iPhone", "スマホ", "モバイル"), "smartphone_shock.png"),
    (("工場", "TSMC", "製造", "ファウンドリ"), "factory.png"),
    (("発表", "講演", "基調", "プレゼン"), "presentation.png"),
    (("万歳", "成功", "勝利", "救った"), "banzai.png"),
    (("なぜ", "どう", "二択", "迷", "疑問"), "thinking.png"),
]


def assign_rival_cutaways(
    script_path: Path,
    irasutoya_dir: Path = Path("assets/irasutoya"),
    max_photo_streak: int = 3,
) -> Dict[str, int]:
    """
    Enrich ``script.json`` in-place with context-matched Irasutoya ``npc_image``
    cutaways on reaction beats, empty-B-roll cuts, and long photo streaks.
    """
    cuts: List[Dict[str, object]] = json.loads(script_path.read_text(encoding="utf-8"))
    available_ira = {p.name: f"assets/irasutoya/{p.name}" for p in irasutoya_dir.glob("*.png")}
    if not available_ira:
        return {"updated_cuts": 0, "total_npc": 0}

    updated = 0
    streak_img: Optional[str] = None
    streak_count = 0
    last_npc: Optional[str] = None
    last_npc_idx = -10

    for idx, cut in enumerate(cuts):
        img = cut.get("image")
        img_str = str(img) if img else ""
        if img_str and img_str == streak_img:
            streak_count += 1
        else:
            streak_img = img_str
            streak_count = 1 if img_str else 0

        if cut.get("npc_image"):
            last_npc = str(cut["npc_image"])
            last_npc_idx = idx
            continue

        text = str(cut.get("text", ""))
        emo = str(cut.get("emotion", "neutral"))
        is_slide_or_kw = ("slide_" in img_str) or ("kw_" in img_str)
        needs_cutaway = (
            (not img_str)
            or (not is_slide_or_kw and streak_count >= max_photo_streak and (idx - last_npc_idx) >= 2)
            or (not is_slide_or_kw and emo in ("surprised", "angry", "sad", "crying", "happy") and (idx - last_npc_idx) >= 3)
        )
        if not needs_cutaway:
            continue

        picked: Optional[str] = None
        for keywords, fname in _NPC_KEYWORD_RULES:
            if fname in available_ira and any(k in text for k in keywords):
                cand = available_ira[fname]
                if cand != last_npc:
                    picked = cand
                    break

        if picked is None:
            if emo in ("surprised", "scared") and "smartphone_shock.png" in available_ira:
                picked = available_ira["smartphone_shock.png"]
            elif emo in ("angry",) and "angry_boss.png" in available_ira:
                picked = available_ira["angry_boss.png"]
            elif emo in ("sad", "crying") and "chart_down.png" in available_ira:
                picked = available_ira["chart_down.png"]
            elif emo in ("happy", "excited") and "banzai.png" in available_ira:
                picked = available_ira["banzai.png"]
            elif not img_str and "thinking.png" in available_ira:
                picked = available_ira["thinking.png"]

        if picked and picked != last_npc:
            cut["npc_image"] = picked
            last_npc = picked
            last_npc_idx = idx
            updated += 1

    if updated > 0:
        script_path.write_text(json.dumps(cuts, ensure_ascii=False, indent=2), encoding="utf-8")

    total_npc = sum(1 for c in cuts if c.get("npc_image"))
    return {"updated_cuts": updated, "total_npc": total_npc}
