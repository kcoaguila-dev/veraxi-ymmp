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
from typing import Any, Dict, List, Optional, Sequence, Tuple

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
    normalized_score: float = 0.0
    convergence_sources: List[str] = dataclasses.field(default_factory=list)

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


def _build_angle_pitch(
    title: str,
    archetype: str,
    source: str,
    outlier_hint: Optional[Tuple[str, float]] = None,
) -> str:
    """Create a concise, topic-agnostic conflict framing hint with optional outlier pattern."""
    prompts = {
        "post_mortem": "構造的欠陥・意思決定ミス・見落とされたリスクを一次情報で解剖する切り口",
        "david_vs_goliath": "勝者と敗者を分けた決定的な構造差・一点突破の対決軸を掘る切り口",
        "myth_vs_reality": "世間の通説や宣伝文句と、一次文書・実測データのギャップを暴く切り口",
        "gold_rush": "熱狂の裏にあるボトルネックと新ルールへの転換点を検証する切り口",
    }
    base = prompts.get(archetype, prompts["post_mortem"])
    hint = f" | 参考Winner ({outlier_hint[1]:.1f}x): 「{outlier_hint[0][:40]}」" if outlier_hint else ""
    return f"[{source}] {base}: {title[:60]}{hint}"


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
        ratio = float(
            item.get("ratio_vs_mean")
            or item.get("ratio_vs_median")
            or item.get("outlier_ratio")
            or 0.0
        )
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


_STOP_TOKENS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "about",
    "why", "how", "what", "when", "who", "are", "was", "were", "have", "has",
    "not", "but", "all", "new", "more", "than", "your", "you", "our", "out",
    "2025", "2026", "2027",
})


_EN_JA_ALIASES: Dict[str, str] = {
    "インテル": "intel", "エヌビディア": "nvidia", "アップル": "apple",
    "マイクロソフト": "microsoft", "グーグル": "google", "アマゾン": "amazon",
    "メタ": "meta", "テスラ": "tesla", "ボーイング": "boeing",
    "ソニー": "sony", "任天堂": "nintendo", "トヨタ": "toyota",
    "ソフトバンク": "softbank", "オープンai": "openai", "クラウドストライク": "crowdstrike",
    "半導体": "semiconductor", "チップ": "chip", "ファウンドリ": "foundry",
    "人工知能": "ai", "データセンター": "datacenter", "量子": "quantum",
    "バッテリー": "battery", "電池": "battery", "原発": "nuclear",
    "赤字": "loss", "損失": "loss", "losses": "loss",
    "リストラ": "layoff", "人員削減": "layoff", "layoffs": "layoff",
    "倒産": "bankrupt", "破綻": "bankrupt", "bankruptcy": "bankrupt",
    "障害": "outage", "崩壊": "collapse", "失敗": "failure", "failed": "failure",
    "関税": "tariff", "tariffs": "tariff", "訴訟": "lawsuit", "特許": "patent",
    "株価": "stock", "決算": "earnings", "規制": "regulation",
}


_KATA_DIGRAPHS: Dict[str, str] = {
    "キャ": "kya", "キュ": "kyu", "キョ": "kyo", "シャ": "sa", "シュ": "su", "ショ": "so",
    "チャ": "cha", "チュ": "chu", "チョ": "cho", "ニャ": "nya", "ニュ": "nyu", "ニョ": "nyo",
    "ヒャ": "hya", "ヒュ": "hyu", "ヒョ": "hyo", "ミャ": "mya", "ミュ": "myu", "ミョ": "myo",
    "リャ": "rya", "リュ": "ryu", "リョ": "ryo", "ギャ": "gya", "ギュ": "gyu", "ギョ": "gyo",
    "ジャ": "za", "ジュ": "zu", "ジョ": "zo", "ビャ": "bya", "ビュ": "byu", "ビョ": "byo",
    "ピャ": "pya", "ピュ": "pyu", "ピョ": "pyo", "ティ": "ti", "ディ": "di", "デュ": "du",
    "ファ": "ha", "フィ": "hi", "フェ": "he", "フォ": "ho", "ウィ": "wi", "ウェ": "we",
    "ウォ": "wo", "ヴァ": "ba", "ヴィ": "bi", "ヴ": "bu", "ヴェ": "be", "ヴォ": "bo",
    "シェ": "se", "ジェ": "ze", "チェ": "che", "ツァ": "tsa", "ツィ": "tsi", "ツェ": "tse", "ツォ": "tso",
}

_KATA_CHARS: Dict[str, str] = {
    "ア": "a", "イ": "i", "ウ": "u", "エ": "e", "オ": "o",
    "カ": "ka", "キ": "ki", "ク": "ku", "ケ": "ke", "コ": "ko",
    "サ": "sa", "シ": "si", "ス": "su", "セ": "se", "ソ": "so",
    "タ": "ta", "チ": "chi", "ツ": "tsu", "テ": "te", "ト": "to",
    "ナ": "na", "ニ": "ni", "ヌ": "nu", "ネ": "ne", "ノ": "no",
    "ハ": "ha", "ヒ": "hi", "フ": "hu", "ヘ": "he", "ホ": "ho",
    "マ": "ma", "ミ": "mi", "ム": "mu", "メ": "me", "モ": "mo",
    "ヤ": "ya", "ユ": "yu", "ヨ": "yo",
    "ラ": "ra", "リ": "ri", "ル": "ru", "レ": "re", "ロ": "ro",
    "ワ": "wa", "ヲ": "o", "ン": "n",
    "ガ": "ga", "ギ": "gi", "グ": "gu", "ゲ": "ge", "ゴ": "go",
    "ザ": "za", "ジ": "zi", "ズ": "zu", "ゼ": "ze", "ゾ": "zo",
    "ダ": "da", "ヂ": "zi", "ヅ": "zu", "デ": "de", "ド": "do",
    "バ": "ba", "ビ": "bi", "ブ": "bu", "ベ": "be", "ボ": "bo",
    "パ": "pa", "ピ": "pi", "プ": "pu", "ペ": "pe", "ポ": "po",
    "ァ": "a", "ィ": "i", "ゥ": "u", "ェ": "e", "ォ": "o", "ー": "",
}


def _katakana_to_romaji(text: str) -> str:
    """Transliterate a Katakana token into approximate Romaji."""
    out: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "ッ":
            i += 1
            continue
        if i + 1 < n and text[i:i + 2] in _KATA_DIGRAPHS:
            out.append(_KATA_DIGRAPHS[text[i:i + 2]])
            i += 2
            continue
        out.append(_KATA_CHARS.get(text[i], ""))
        i += 1
    return "".join(out)


def _phonetic_skeleton(romaji_or_en: str) -> str:
    """Fold EN/Romaji into a consonant skeleton for zero-API-key EN<->Katakana matching."""
    s = romaji_or_en.lower()
    s = s.replace("ph", "h").replace("sh", "s").replace("ch", "c").replace("th", "t")
    s = s.replace("ck", "k").replace("qu", "k").replace("ow", "o").replace("aw", "o")
    s = s.replace("l", "r").replace("v", "b").replace("f", "h").replace("q", "k")
    s = s.replace("c", "k").replace("j", "z")
    s = re.sub(r"[aeiouyw]", "", s)
    s = re.sub(r"(.)\1+", r"\1", s)
    return s


def _significant_tokens(title: str) -> set[str]:
    """Extract canonicalized EN/JA + Katakana phonetic tokens for cross-source convergence."""
    lowered = title.lower()
    out: set[str] = set()
    for ja_or_en, canonical in _EN_JA_ALIASES.items():
        if ja_or_en in lowered:
            out.add(canonical)
    tokens = re.findall(r"[a-z0-9]{2,}|[ァ-ヶー]{3,}|[\u3040-\u309f\u4e00-\u9fff]{2,}", lowered)
    for tok in tokens:
        if tok in _STOP_TOKENS:
            continue
        mapped = _EN_JA_ALIASES.get(tok, tok)
        out.add(mapped)
        if re.fullmatch(r"[ァ-ヶー]{3,}", tok):
            skel = _phonetic_skeleton(_katakana_to_romaji(tok))
            if len(skel) >= 4:
                out.add(f"ph:{skel}")
        elif re.fullmatch(r"[a-z]{4,}", tok):
            skel = _phonetic_skeleton(tok)
            if len(skel) >= 4:
                out.add(f"ph:{skel}")
    return out


def _load_outlier_patterns(corpus_path: Optional[Path]) -> Dict[str, Tuple[str, float]]:
    """Return top outlier `(title, ratio)` per archetype from Rival Radar corpus.json."""
    if corpus_path is None or not corpus_path.is_file():
        return {}
    try:
        data = json.loads(corpus_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    outliers = data.get("outliers", []) if isinstance(data, dict) else []
    best: Dict[str, Tuple[str, float]] = {}
    for item in outliers:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        ratio = float(item.get("ratio_vs_mean") or item.get("ratio_vs_median") or item.get("outlier_ratio") or 0.0)
        arch = infer_archetype(title)
        if arch not in best or ratio > best[arch][1]:
            best[arch] = (title, ratio)
    return best


def load_channel_retrospective(retro_path: Optional[Path]) -> Dict[str, Any]:
    """Load post-publish channel performance history (CTR, AVD, views by archetype)."""
    if retro_path is None or not retro_path.is_file():
        return {"videos": [], "archetype_stats": {}}
    try:
        data = json.loads(retro_path.read_text(encoding="utf-8"))
    except Exception:
        return {"videos": [], "archetype_stats": {}}
    if not isinstance(data, dict):
        return {"videos": [], "archetype_stats": {}}
    videos = data.get("videos", []) if isinstance(data.get("videos"), list) else []
    stats: Dict[str, Dict[str, float]] = {}
    for row in videos:
        if not isinstance(row, dict):
            continue
        arch = str(row.get("archetype") or "post_mortem")
        ctr = float(row.get("ctr") or 0.0)
        avd = float(row.get("avd_ratio") or 0.0)
        bucket = stats.setdefault(arch, {"count": 0.0, "ctr_sum": 0.0, "avd_sum": 0.0})
        bucket["count"] += 1.0
        bucket["ctr_sum"] += ctr
        bucket["avd_sum"] += avd
    summary = {
        arch: {
            "count": int(v["count"]),
            "avg_ctr": round(v["ctr_sum"] / v["count"], 4),
            "avg_avd_ratio": round(v["avd_sum"] / v["count"], 4),
        }
        for arch, v in stats.items()
        if v["count"] > 0
    }
    return {"videos": videos, "archetype_stats": summary}


def record_channel_outcome(
    retro_path: Path,
    *,
    topic: str,
    archetype: str,
    views: int,
    ctr: float,
    avd_ratio: float,
    title: str = "",
) -> Dict[str, Any]:
    """Append a published video's real-world performance to retrospective.json."""
    existing = load_channel_retrospective(retro_path)
    videos = list(existing["videos"])
    videos.append({
        "topic": topic.strip(),
        "title": title.strip() or topic.strip(),
        "archetype": archetype.strip(),
        "views": max(0, int(views)),
        "ctr": round(max(0.0, float(ctr)), 4),
        "avd_ratio": round(max(0.0, float(avd_ratio)), 4),
    })
    retro_path.parent.mkdir(parents=True, exist_ok=True)
    retro_path.write_text(
        json.dumps({"videos": videos}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return load_channel_retrospective(retro_path)


def evaluate_packaging_gates(
    topic: str,
    archetype: str,
    *,
    title_variants: Optional[Sequence[str]] = None,
    thumbnail_hook: str = "",
    primary_sources: Sequence[str] = (),
    corpus_path: Optional[Path] = None,
    retrospective_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Evaluate a topic against the 4 Step-0 Reach & Packaging Gates."""
    clean_topic = topic.strip()
    tokens = _significant_tokens(clean_topic)
    has_broad_stake = any(
        k in clean_topic.lower()
        for k in ("why", "how", "vs", "fail", "loss", "cost", "myth", "secret", "なぜ", "崩壊", "赤字", "真実", "闇", "罠", "比較", "vs", "失敗", "裏", "危険")
    ) or len(tokens) >= 2
    valid_archetype = archetype in {"post_mortem", "david_vs_goliath", "myth_vs_reality", "gold_rush"}
    thumb_words = [w for w in re.split(r"\s+", thumbnail_hook.strip()) if w]
    thumb_ok = (len(thumb_words) <= 5 and len(thumbnail_hook.strip()) <= 20) if thumbnail_hook.strip() else len(clean_topic) <= 38
    stale_years = [y for y in ("2021", "2022", "2023", "2024") if y in clean_topic]
    temporal_ok = not stale_years or any(k in clean_topic.lower() for k in ("history", "post-mortem", "retrospective", "歴史", "検証"))

    gates = {
        "broad_to_niche_bridge": has_broad_stake,
        "conflict_archetype_lock": valid_archetype,
        "thumbnailability": thumb_ok,
        "temporal_and_source_anchor": temporal_ok,
    }
    passed = sum(1 for ok in gates.values() if ok)
    outlier_patterns = _load_outlier_patterns(corpus_path)
    matched_outlier = outlier_patterns.get(archetype)
    retro = load_channel_retrospective(retrospective_path)
    arch_perf = retro.get("archetype_stats", {}).get(archetype)

    variants = list(title_variants) if title_variants else [
        f"なぜ「{clean_topic[:24]}」は起きたのか？一次資料で暴く構造的欠陥",
        f"【衝撃データ】{clean_topic[:24]}の裏にある本当のコスト",
        f"見落とされた罠：{clean_topic[:24]}が直面する決定的な限界",
    ]
    return {
        "topic": clean_topic,
        "archetype": archetype,
        "gates": gates,
        "gates_passed": passed,
        "gates_total": 4,
        "passed_minimum": passed >= 3,
        "stale_years_detected": stale_years,
        "primary_source_count": len(primary_sources),
        "matched_outlier": {"title": matched_outlier[0], "ratio": matched_outlier[1]} if matched_outlier else None,
        "channel_archetype_baseline": arch_perf,
        "packaging_variants": [
            {"variant": "curiosity", "title": variants[0][:38]},
            {"variant": "result", "title": variants[1][:38]},
            {"variant": "loss", "title": variants[2][:38]},
        ],
    }


def _score_and_rank_candidates(
    candidates: List[TopicCandidate],
    *,
    outlier_patterns: Optional[Dict[str, Tuple[str, float]]] = None,
    retrospective: Optional[Dict[str, Any]] = None,
) -> List[TopicCandidate]:
    """Normalize scores per source, boost cross-feed convergence, and attach outlier/retro signals."""
    if not candidates:
        return []

    max_by_source: Dict[str, float] = {}
    for cand in candidates:
        cur = max_by_source.get(cand.source, 0.0)
        if cand.signal_score > cur:
            max_by_source[cand.source] = cand.signal_score

    token_sets = [_significant_tokens(cand.title) for cand in candidates]
    arch_stats = (retrospective or {}).get("archetype_stats", {})

    for idx, cand in enumerate(candidates):
        src_max = max_by_source.get(cand.source, 0.0)
        base_norm = (cand.signal_score / src_max) * 100.0 if src_max > 0 else 0.0

        my_tokens = token_sets[idx]
        converging = {cand.source}
        if my_tokens:
            for other_idx, other in enumerate(candidates):
                if other.source == cand.source:
                    continue
                overlap = my_tokens & token_sets[other_idx]
                if len(overlap) >= 2 or (len(my_tokens) <= 2 and len(overlap) >= 1):
                    converging.add(other.source)

        bonus = min(60.0, 20.0 * (len(converging) - 1))
        perf = arch_stats.get(cand.suggested_archetype)
        if perf and perf.get("avg_ctr", 0.0) >= 0.05:
            bonus += 10.0

        if outlier_patterns and cand.suggested_archetype in outlier_patterns and "参考Winner" not in cand.angle_pitch:
            hint = outlier_patterns[cand.suggested_archetype]
            cand.angle_pitch = _build_angle_pitch(cand.title, cand.suggested_archetype, cand.source, outlier_hint=hint)

        cand.normalized_score = round(base_norm + bonus, 2)
        cand.convergence_sources = sorted(converging)

    candidates.sort(key=lambda c: (c.normalized_score, c.signal_score), reverse=True)
    return candidates


def discover_topics(
    query: str = "",
    *,
    sources: Sequence[str] = ("youtube_suggest", "reddit", "google_news", "hackernews", "rival_outlier"),
    subreddit: str = "",
    lang: str = "ja",
    limit_per_source: int = 6,
    corpus_path: Optional[Path] = None,
    retrospective_path: Optional[Path] = None,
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
    outlier_patterns = _load_outlier_patterns(corpus_path)
    retrospective = load_channel_retrospective(retrospective_path)
    return _score_and_rank_candidates(
        deduped,
        outlier_patterns=outlier_patterns,
        retrospective=retrospective,
    )
