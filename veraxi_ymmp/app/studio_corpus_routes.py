"""Tier 3 Studio routes for Rival Radar (outlier corpus + adaptive patterns)
and live packaging pair editing.

Connects `app/outlier_corpus.py` and `graphics/packaging_patterns.py` to the
Studio desktop API without bloating `api_server.py`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from veraxi_ymmp.app.outlier_corpus import (
    API_KEY_ENV,
    CorpusError,
    YouTubeDataClient,
    build_corpus,
    collect_channel,
    download_thumbnails,
    write_corpus,
)
from veraxi_ymmp.core.logging import logger
from veraxi_ymmp.core.utils import get_workspace_root, sanitize_filename
from veraxi_ymmp.graphics.packaging import update_packaging_pair
from veraxi_ymmp.graphics.packaging_patterns import (
    apply_feedback_to_patterns,
    extract_patterns_from_corpus,
    load_patterns,
    save_patterns,
)


def _corpus_dir() -> Path:
    return get_workspace_root() / "artifacts" / "corpus"


def _load_saved_channels(cdir: Path) -> List[str]:
    cfg = cdir / "channels.json"
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("channels"), list):
                return [str(c).strip() for c in data["channels"] if str(c).strip()]
            if isinstance(data, list):
                return [str(c).strip() for c in data if str(c).strip()]
        except Exception:
            pass
    return []


def _save_channels(cdir: Path, channels: List[str]) -> None:
    cdir.mkdir(parents=True, exist_ok=True)
    clean = []
    for ch in channels:
        s = str(ch).strip()
        if s and s not in clean:
            clean.append(s)
    (cdir / "channels.json").write_text(
        json.dumps({"channels": clean}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def handle_get_corpus() -> Tuple[int, Dict[str, Any]]:
    """Return current outlier corpus, extracted patterns, and benchmark channels."""
    cdir = _corpus_dir()
    corpus_file = cdir / "corpus.json"
    corpus: Optional[Dict[str, Any]] = None
    if corpus_file.is_file():
        try:
            corpus = json.loads(corpus_file.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            logger.warning("Failed to read corpus.json: %s", exc)

    patterns = load_patterns(cdir / "patterns.json")
    channels = _load_saved_channels(cdir)
    has_api_key = bool(os.getenv(API_KEY_ENV, "").strip())
    return 200, {
        "success": True,
        "corpus": corpus,
        "patterns": patterns,
        "channels": channels,
        "has_api_key": has_api_key,
    }


def handle_scan_corpus(body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """Fetch outlier videos from YouTube Data API v3 and update patterns.json."""
    cdir = _corpus_dir()
    raw_channels = body.get("channels")
    if isinstance(raw_channels, list):
        channels = [str(c).strip() for c in raw_channels if str(c).strip()]
        _save_channels(cdir, channels)
    elif isinstance(raw_channels, str):
        channels = [c.strip() for c in raw_channels.split(",") if c.strip()]
        _save_channels(cdir, channels)
    else:
        channels = _load_saved_channels(cdir)

    if not channels:
        return 400, {"error": "ベンチマーク対象チャンネル(@handle または UC...)を1つ以上入力してください。"}

    api_key = os.getenv(API_KEY_ENV, "").strip()
    if not api_key:
        return 400, {
            "error": (
                f"{API_KEY_ENV} が設定されていません。Google Cloud Console で "
                f"YouTube Data API v3 キーを取得し、環境変数 {API_KEY_ENV} に設定してください。"
            )
        }

    min_ratio = float(body.get("min_ratio") or 3.0)
    per_channel = int(body.get("per_channel") or 40)

    try:
        client = YouTubeDataClient(api_key)
        collected = [collect_channel(client, ref, per_channel) for ref in channels]
        corpus = build_corpus(collected, min_ratio=min_ratio)
        download_thumbnails(corpus, cdir)
        write_corpus(corpus, cdir)

        patterns_path = cdir / "patterns.json"
        existing = load_patterns(patterns_path) if patterns_path.is_file() else None
        patterns = extract_patterns_from_corpus(corpus, existing=existing)
        save_patterns(patterns, patterns_path)
        return 200, {
            "success": True,
            "corpus": corpus,
            "patterns": patterns,
            "channels": channels,
        }
    except CorpusError as exc:
        return 400, {"error": str(exc)}
    except Exception as exc:
        logger.error("Corpus scan failed: %s", exc, exc_info=True)
        return 500, {"error": str(exc)}


def handle_record_pattern_feedback(body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """Record Test & Compare or Analytics win/loss feedback into patterns.json."""
    axis = str(body.get("axis") or "").strip()
    if not axis:
        return 400, {"error": "axis is required"}
    layout = str(body.get("layout") or "").strip() or None
    won = bool(body.get("won", True))
    ctr_raw = body.get("ctr")
    ctr = float(ctr_raw) if ctr_raw is not None else None
    patterns = apply_feedback_to_patterns(
        _corpus_dir() / "patterns.json",
        axis=axis,
        layout=layout,
        won=won,
        ctr=ctr,
    )
    return 200, {"success": True, "patterns": patterns}


def handle_update_packaging_pair(
    project_name: str,
    axis: str,
    body: Dict[str, Any],
) -> Tuple[int, Dict[str, Any]]:
    """Live-edit a packaging candidate's title or thumbnail slots and re-render."""
    safe_name = sanitize_filename(project_name)
    proj_path = get_workspace_root() / "projects" / safe_name
    if not proj_path.is_dir():
        return 404, {"error": f"Project '{project_name}' not found"}

    title = body.get("title")
    config_patch = body.get("config")
    try:
        updated = update_packaging_pair(
            proj_path,
            axis=axis,
            title=str(title) if title is not None else None,
            config_patch=config_patch if isinstance(config_patch, dict) else None,
        )
        return 200, {"success": True, "packaging": updated}
    except (ValueError, FileNotFoundError) as exc:
        return 400, {"error": str(exc)}
    except Exception as exc:
        logger.error("Packaging pair update failed: %s", exc, exc_info=True)
        return 500, {"error": str(exc)}


def resolve_corpus_thumbnail(filename: str) -> Optional[Path]:
    """Safely resolve a downloaded outlier thumbnail inside artifacts/corpus/thumbnails."""
    safe = Path(filename).name
    if not safe:
        return None
    thumb_dir = (_corpus_dir() / "thumbnails").resolve()
    candidate = (thumb_dir / safe).resolve()
    if candidate.parent != thumb_dir or not candidate.is_file():
        return None
    return candidate


def handle_discover_topics(body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """Discover topic-agnostic video candidates across public & local feeds."""
    from veraxi_ymmp.editorial.topic_discovery import discover_topics

    query = str(body.get("query") or "").strip()
    subreddit = str(body.get("subreddit") or "").strip()
    lang = str(body.get("lang") or "ja").strip()
    raw_sources = body.get("sources")
    if isinstance(raw_sources, list) and raw_sources:
        sources = [str(s).strip() for s in raw_sources if str(s).strip()]
    else:
        sources = ["youtube_suggest", "reddit", "google_news", "hackernews", "rival_outlier"]
    limit = int(body.get("limit_per_source") or 6)
    limit = max(1, min(limit, 15))

    corpus_path = _corpus_dir() / "corpus.json"
    retro_path = _corpus_dir() / "retrospective.json"
    candidates = discover_topics(
        query=query,
        sources=sources,
        subreddit=subreddit,
        lang=lang,
        limit_per_source=limit,
        corpus_path=corpus_path,
        retrospective_path=retro_path,
    )
    return 200, {
        "success": True,
        "query": query,
        "subreddit": subreddit,
        "count": len(candidates),
        "candidates": [c.to_dict() for c in candidates],
    }


def handle_packaging_check(body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """Run Step-0 4-Gate Reach & Packaging evaluation for a candidate topic."""
    from veraxi_ymmp.editorial.topic_discovery import evaluate_packaging_gates

    topic = str(body.get("topic") or "").strip()
    if not topic:
        return 400, {"error": "topic is required"}
    archetype = str(body.get("archetype") or "post_mortem").strip()
    thumbnail_hook = str(body.get("thumbnail_hook") or "").strip()
    raw_variants = body.get("title_variants")
    variants = [str(v).strip() for v in raw_variants if str(v).strip()] if isinstance(raw_variants, list) else None
    result = evaluate_packaging_gates(
        topic,
        archetype,
        title_variants=variants,
        thumbnail_hook=thumbnail_hook,
        corpus_path=_corpus_dir() / "corpus.json",
        retrospective_path=_corpus_dir() / "retrospective.json",
    )
    return 200, {"success": True, **result}


def handle_record_retrospective(body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """Record a published video's real-world CTR/AVD/views for future topic ranking."""
    from veraxi_ymmp.editorial.topic_discovery import record_channel_outcome

    topic = str(body.get("topic") or "").strip()
    if not topic:
        return 400, {"error": "topic is required"}
    archetype = str(body.get("archetype") or "post_mortem").strip()
    views = int(body.get("views") or 0)
    ctr = float(body.get("ctr") or 0.0)
    avd_ratio = float(body.get("avd_ratio") or 0.0)
    title = str(body.get("title") or "").strip()
    summary = record_channel_outcome(
        _corpus_dir() / "retrospective.json",
        topic=topic,
        archetype=archetype,
        views=views,
        ctr=ctr,
        avd_ratio=avd_ratio,
        title=title,
    )
    return 200, {"success": True, "archetype_stats": summary["archetype_stats"], "total_videos": len(summary["videos"])}
