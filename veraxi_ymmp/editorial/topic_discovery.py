"""Topic-agnostic demand & trend discovery across open-source/public feeds.

Provides zero-API-key topic ideation for any niche (tech, history, gaming,
science, finance, culture, etc.) using:
1. YouTube Autocomplete / Suggest (real viewer search demand, ja/en).
2. Reddit Public JSON (subreddit top posts or global search).
3. Google News RSS (recent news/controversy signals for any query).
4. Hacker News Algolia API (technical & industry discussion signals).
5. Local Rival Radar outlier corpus (3x-10x channel median winners, if present).

Each signal is normalized into a `TopicCandidate` with a suggested conflict
archetype (`post_mortem`, `underdog`, `rivalry`, `paradigm_shift`).
"""

from __future__ import annotations

import dataclasses
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import requests

DEFAULT_TIMEOUT_SEC = 8.0
_USER_AGENT = "veraxi-ymmp/0.2.11 (topic-discovery; +https://github.com/kcoaguila-dev/veraxi-ymmp)"

# Topic-agnostic conflict cues -> 4 universal editorial archetypes (matching cli_ideate.py)
_ARCHETYPE_CUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "post_mortem",
        (
            "fail", "failed", "failure", "crash", "collapse", "shutdown", "dead",
            "bankrupt", "outage", "mistake", "disaster", "scandal", "bug", "flaw",
            "why ", "失敗", "崩壊", "炎上", "障害", "赤字", "終了", "サ終", "闇", "罠", "なぜ",
        ),
    ),
    (
        "david_vs_goliath",
        (
            " vs ", "versus", "battle", "war", "rival", "compare", "comparison",
            "indie", "solo", "small", "tiny", "underdog", "beat giant",
            "対決", "比較", "vs", "戦争", "個人", "無名", "逆転", "下剋上", "違い",
        ),
    ),
    (
        "myth_vs_reality",
        (
            "myth", "truth", "secret", "hidden", "actually", "lie", "real ",
            "misconception", "exposed", "通説", "真実", "実態", "嘘", "誤解", "検証",
        ),
    ),
    (
        "gold_rush",
        (
            "future", "new ", "change", "replace", "revolution", "shift", "boom",
            "2026", "2027", "breakthrough", "bottleneck", "革命", "激変", "熱狂", "次世代", "新時代",
        ),
    ),
)


@dataclasses.dataclass
class TopicCandidate:
    """Normalized, topic-agnostic video topic candidate."""

    title: str
    source: str
    source_url: Optional[str] = None
    signal_score: float = 0.0
    signal_label: str = ""
    suggested_archetype: str = "post_mortem"
    angle_pitch: str = ""
    tags: List[str] = dataclasses.field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


def infer_archetype(text: str) -> str:
    """Infer the best-fit universal conflict archetype from a title or query."""
    lower = f" {text.lower()} "
    best_arch = "post_mortem"
    best_hits = 0
    for arch, cues in _ARCHETYPE_CUES:
        hits = sum(1 for cue in cues if cue in lower)
        if hits > best_hits:
            best_hits = hits
            best_arch = arch
    return best_arch


def _build_angle_pitch(title: str, archetype: str, source: str) -> str:
    """Create a concise, topic-agnostic conflict framing hint."""
    prompts = {
        "post_mortem": "構造的欠陥・意思決定ミス・見落とされたリスクを一次情報で解剖する切り口",
        "david_vs_goliath": "勝者と敗者を分けた決定的な構造差・一点突破の対決軸を掘る切り口",
        "myth_vs_reality": "世間の通説や宣伝文句と、一次文書・実測データのギャップを暴く切り口",
        "gold_rush": "熱狂の裏にあるボトルネックと新ルールへの転換点を検証する切り口",
    }
    base = prompts.get(archetype, prompts["post_mortem"])
    return f"[{source}] {base}: {title[:60]}"


def fetch_youtube_suggest(
    query: str,
    *,
    lang: str = "ja",
    limit: int = 8,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> List[TopicCandidate]:
    """Fetch real viewer search suggestions from YouTube Autocomplete (no API key)."""
    q = query.strip()
    if not q:
        return []
    url = "https://suggestqueries.google.com/complete/search"
    params = {
        "client": "youtube",
        "ds": "yt",
        "hl": lang,
        "q": q,
    }
    try:
        resp = requests.get(
            url,
            params=params,
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        text = resp.text
        # Response is JSONP: window.google.ac.h([...])
        match = re.search(r"\((\[.*\])\)\s*$", text, re.DOTALL)
        payload = json.loads(match.group(1)) if match else json.loads(text)
        raw_items = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
    except Exception:
        return []

    results: List[TopicCandidate] = []
    for idx, item in enumerate(raw_items):
        suggestion = item[0] if isinstance(item, list) and item else str(item)
        suggestion = suggestion.strip()
        if not suggestion:
            continue
        arch = infer_archetype(suggestion)
        search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(suggestion)}"
        score = max(1.0, float(limit - idx))
        results.append(
            TopicCandidate(
                title=suggestion,
                source="youtube_suggest",
                source_url=search_url,
                signal_score=score,
                signal_label=f"YT検索候補 #{idx + 1}",
                suggested_archetype=arch,
                angle_pitch=_build_angle_pitch(suggestion, arch, "YouTube Suggest"),
                tags=["search-demand", lang],
            )
        )
        if len(results) >= limit:
            break
    return results


def fetch_reddit_topics(
    query: str = "",
    *,
    subreddit: str = "",
    timeframe: str = "week",
    limit: int = 8,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> List[TopicCandidate]:
    """Fetch top discussions from Reddit public JSON (no OAuth required)."""
    sub = subreddit.strip().lstrip("r/").strip()
    q = query.strip()
    if sub and not q:
        url = f"https://www.reddit.com/r/{urllib.parse.quote(sub)}/top.json"
        params: Dict[str, Any] = {"t": timeframe, "limit": min(max(limit, 1), 25)}
    elif sub and q:
        url = f"https://www.reddit.com/r/{urllib.parse.quote(sub)}/search.json"
        params = {"q": q, "restrict_sr": "on", "sort": "top", "t": timeframe, "limit": min(max(limit, 1), 25)}
    elif q:
        url = "https://www.reddit.com/search.json"
        params = {"q": q, "sort": "top", "t": timeframe, "limit": min(max(limit, 1), 25)}
    else:
        url = "https://www.reddit.com/r/popular/top.json"
        params = {"t": timeframe, "limit": min(max(limit, 1), 25)}

    try:
        resp = requests.get(
            url,
            params=params,
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        children = resp.json().get("data", {}).get("children", [])
    except Exception:
        return []

    results: List[TopicCandidate] = []
    for child in children:
        data = child.get("data", {})
        if data.get("over_18") or data.get("stickied"):
            continue
        title = str(data.get("title") or "").strip()
        if not title:
            continue
        ups = int(data.get("ups") or 0)
        comments = int(data.get("num_comments") or 0)
        sub_name = str(data.get("subreddit") or sub or "reddit")
        permalink = str(data.get("permalink") or "")
        post_url = f"https://www.reddit.com{permalink}" if permalink else str(data.get("url") or "")
        arch = infer_archetype(title)
        results.append(
            TopicCandidate(
                title=title,
                source="reddit",
                source_url=post_url or None,
                signal_score=float(ups + comments * 2),
                signal_label=f"r/{sub_name} · ▲{ups:,} · 💬{comments:,}",
                suggested_archetype=arch,
                angle_pitch=_build_angle_pitch(title, arch, f"r/{sub_name}"),
                tags=["reddit", sub_name],
            )
        )
        if len(results) >= limit:
            break
    return results


def fetch_google_news_rss(
    query: str,
    *,
    lang: str = "ja",
    limit: int = 8,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> List[TopicCandidate]:
    """Fetch recent news headlines via Google News RSS (no API key)."""
    q = query.strip()
    if not q:
        return []
    hl, gl, ceid = ("ja", "JP", "JP:ja") if lang.startswith("ja") else ("en-US", "US", "US:en")
    url = "https://news.google.com/rss/search"
    params = {"q": q, "hl": hl, "gl": gl, "ceid": ceid}
    try:
        resp = requests.get(
            url,
            params=params,
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
    except Exception:
        return []

    results: List[TopicCandidate] = []
    for idx, item in enumerate(root.findall(".//item")):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        if not title:
            continue
        arch = infer_archetype(title)
        results.append(
            TopicCandidate(
                title=title,
                source="google_news",
                source_url=link or None,
                signal_score=max(1.0, float(limit - idx)),
                signal_label=pub_date[:16] if pub_date else "News",
                suggested_archetype=arch,
                angle_pitch=_build_angle_pitch(title, arch, "Google News"),
                tags=["news", lang],
            )
        )
        if len(results) >= limit:
            break
    return results


def fetch_hackernews_topics(
    query: str = "",
    *,
    limit: int = 8,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> List[TopicCandidate]:
    """Fetch high-engagement Hacker News stories via Algolia API (no API key)."""
    q = query.strip()
    url = "https://hn.algolia.com/api/v1/search"
    params: Dict[str, Any] = {
        "tags": "story",
        "hitsPerPage": min(max(limit, 1), 20),
    }
    if q:
        params["query"] = q
    else:
        url = "https://hn.algolia.com/api/v1/search_by_date"
        params["numericFilters"] = "points>50"

    try:
        resp = requests.get(
            url,
            params=params,
            headers={"User-Agent": _USER_AGENT},
            timeout=timeout,
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
    except Exception:
        return []

    results: List[TopicCandidate] = []
    for hit in hits:
        title = str(hit.get("title") or "").strip()
        if not title:
            continue
        points = int(hit.get("points") or 0)
        comments = int(hit.get("num_comments") or 0)
        story_url = str(hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}")
        arch = infer_archetype(title)
        results.append(
            TopicCandidate(
                title=title,
                source="hackernews",
                source_url=story_url,
                signal_score=float(points + comments * 2),
                signal_label=f"HN · ▲{points:,} · 💬{comments:,}",
                suggested_archetype=arch,
                angle_pitch=_build_angle_pitch(title, arch, "Hacker News"),
                tags=["hackernews"],
            )
        )
        if len(results) >= limit:
            break
    return results


def load_rival_outlier_topics(
    corpus_path: Path,
    *,
    query: str = "",
    limit: int = 10,
) -> List[TopicCandidate]:
    """Load already-mined 3x-10x outlier videos from local Rival Radar corpus.json."""
    if not corpus_path.is_file():
        return []
    try:
        data = json.loads(corpus_path.read_text(encoding="utf-8"))
    except Exception:
        return []

    outliers = data.get("outliers", []) if isinstance(data, dict) else []
    q_lower = query.strip().lower()
    results: List[TopicCandidate] = []
    for item in outliers:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        if q_lower and q_lower not in title.lower() and q_lower not in str(item.get("channel_title") or "").lower():
            continue
        ratio = float(item.get("outlier_ratio") or 0.0)
        views = int(item.get("views") or 0)
        channel = str(item.get("channel_title") or "")
        vid = str(item.get("video_id") or "")
        arch = infer_archetype(title)
        results.append(
            TopicCandidate(
                title=title,
                source="rival_outlier",
                source_url=f"https://www.youtube.com/watch?v={vid}" if vid else None,
                signal_score=ratio * 100.0,
                signal_label=f"{channel} · {ratio:.1f}x ({views:,} views)",
                suggested_archetype=arch,
                angle_pitch=_build_angle_pitch(title, arch, f"Outlier {ratio:.1f}x"),
                tags=["outlier", channel] if channel else ["outlier"],
            )
        )
        if len(results) >= limit:
            break
    return results


def discover_topics(
    query: str = "",
    *,
    sources: Sequence[str] = ("youtube_suggest", "reddit", "google_news", "hackernews", "rival_outlier"),
    subreddit: str = "",
    lang: str = "ja",
    limit_per_source: int = 6,
    corpus_path: Optional[Path] = None,
) -> List[TopicCandidate]:
    """Aggregate topic-agnostic candidates across enabled public & local sources."""
    enabled = {s.strip().lower() for s in sources if s.strip()}
    candidates: List[TopicCandidate] = []

    if "rival_outlier" in enabled and corpus_path is not None:
        candidates.extend(load_rival_outlier_topics(corpus_path, query=query, limit=limit_per_source))
    if "youtube_suggest" in enabled and query.strip():
        candidates.extend(fetch_youtube_suggest(query, lang=lang, limit=limit_per_source))
    if "reddit" in enabled:
        candidates.extend(fetch_reddit_topics(query, subreddit=subreddit, limit=limit_per_source))
    if "google_news" in enabled and query.strip():
        candidates.extend(fetch_google_news_rss(query, lang=lang, limit=limit_per_source))
    if "hackernews" in enabled:
        candidates.extend(fetch_hackernews_topics(query, limit=limit_per_source))

    # Deduplicate by normalized title while preserving order
    seen: set[str] = set()
    deduped: List[TopicCandidate] = []
    for cand in candidates:
        key = re.sub(r"\s+", " ", cand.title.lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(cand)
    return deduped
