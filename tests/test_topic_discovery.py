"""Unit tests for topic-agnostic demand & trend discovery."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from veraxi_ymmp.editorial.topic_discovery import (
    discover_topics,
    fetch_google_news_rss,
    fetch_hackernews_topics,
    fetch_reddit_topics,
    fetch_youtube_suggest,
    infer_archetype,
    load_rival_outlier_topics,
)


def test_infer_archetype_topic_agnostic() -> None:
    assert infer_archetype("Why Concord Failed Spectacularly") == "post_mortem"
    assert infer_archetype("Rust vs Go in 2026: Real Benchmarks") == "david_vs_goliath"
    assert infer_archetype("The Hidden Truth Behind This Myth") == "myth_vs_reality"
    assert infer_archetype("新時代の量子コンピュータ革命") == "gold_rush"


def test_fetch_youtube_suggest_parses_jsonp() -> None:
    mock_resp = MagicMock()
    mock_resp.text = 'window.google.ac.h(["rust",[ ["rust vs c++",0],["rust game dev",0] ]])'
    mock_resp.raise_for_status.return_value = None

    with patch("veraxi_ymmp.editorial.topic_discovery.requests.get", return_value=mock_resp):
        items = fetch_youtube_suggest("rust", lang="en", limit=5)

    assert len(items) == 2
    assert items[0].title == "rust vs c++"
    assert items[0].suggested_archetype == "david_vs_goliath"
    assert items[0].source == "youtube_suggest"


def test_fetch_reddit_topics_filters_nsfw_and_stickied() -> None:
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "data": {
            "children": [
                {"data": {"title": "Pinned rules", "stickied": True, "ups": 999}},
                {"data": {"title": "NSFW post", "over_18": True, "ups": 500}},
                {
                    "data": {
                        "title": "Why Cities Skylines 2 launch failed",
                        "subreddit": "gaming",
                        "ups": 4200,
                        "num_comments": 310,
                        "permalink": "/r/gaming/comments/abc/test/",
                    }
                },
            ]
        }
    }

    with patch("veraxi_ymmp.editorial.topic_discovery.requests.get", return_value=mock_resp):
        items = fetch_reddit_topics(subreddit="gaming", limit=5)

    assert len(items) == 1
    assert items[0].title == "Why Cities Skylines 2 launch failed"
    assert items[0].suggested_archetype == "post_mortem"
    assert "r/gaming" in items[0].signal_label


def test_fetch_google_news_rss_parses_xml() -> None:
    xml_body = """<?xml version="1.0" encoding="UTF-8"?>
    <rss><channel>
      <item>
        <title>Indie studio beats AAA giant in Steam charts</title>
        <link>https://example.com/news/1</link>
        <pubDate>Thu, 03 Dec 2026 10:00:00 GMT</pubDate>
      </item>
    </channel></rss>"""
    mock_resp = MagicMock()
    mock_resp.text = xml_body
    mock_resp.raise_for_status.return_value = None

    with patch("veraxi_ymmp.editorial.topic_discovery.requests.get", return_value=mock_resp):
        items = fetch_google_news_rss("indie game", lang="en", limit=5)

    assert len(items) == 1
    assert items[0].source == "google_news"
    assert items[0].suggested_archetype == "david_vs_goliath"


def test_fetch_hackernews_topics_parses_hits() -> None:
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "hits": [
            {
                "objectID": "12345",
                "title": "SQLite vs Postgres for single-node apps",
                "points": 320,
                "num_comments": 140,
                "url": "https://example.com/sqlite",
            }
        ]
    }

    with patch("veraxi_ymmp.editorial.topic_discovery.requests.get", return_value=mock_resp):
        items = fetch_hackernews_topics("sqlite", limit=5)

    assert len(items) == 1
    assert items[0].suggested_archetype == "david_vs_goliath"
    assert items[0].signal_score == 600.0


def test_load_rival_outlier_topics_and_dedup(tmp_path: Path) -> None:
    corpus = tmp_path / "corpus.json"
    corpus.write_text(
        json.dumps(
            {
                "outliers": [
                    {
                        "video_id": "vid123",
                        "title": "Why Blender Replaced Maya",
                        "channel_title": "3D Breakdown",
                        "outlier_ratio": 5.4,
                        "views": 180000,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    items = load_rival_outlier_topics(corpus, query="blender")
    assert len(items) == 1
    assert items[0].source == "rival_outlier"
    assert "5.4x" in items[0].signal_label

    deduped = discover_topics(
        query="blender",
        sources=("rival_outlier",),
        corpus_path=corpus,
    )
    assert len(deduped) == 1
