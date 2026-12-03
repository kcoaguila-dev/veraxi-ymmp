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


def test_load_rival_outlier_reads_ratio_vs_mean(tmp_path: Path) -> None:
    corpus = tmp_path / "corpus.json"
    corpus.write_text(
        json.dumps(
            {
                "outliers": [
                    {
                        "video_id": "vid456",
                        "title": "Why Boeing 737 MAX Production Stalled",
                        "channel_title": "Aviation Deep Dive",
                        "ratio_vs_mean": 7.2,
                        "views": 950000,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    items = load_rival_outlier_topics(corpus, query="boeing")
    assert len(items) == 1
    assert items[0].signal_score == 720.0
    assert "7.2x" in items[0].signal_label


def test_discover_topics_normalizes_and_boosts_convergence() -> None:
    from veraxi_ymmp.editorial.topic_discovery import TopicCandidate

    reddit_hit = TopicCandidate(
        title="Intel Foundry Losses Exposed in New Filing",
        source="reddit",
        signal_score=500.0,
    )
    reddit_other = TopicCandidate(
        title="Random Keyboard Review Thread",
        source="reddit",
        signal_score=500.0,
    )
    hn_hit = TopicCandidate(
        title="Intel Foundry Losses and Wafer Yield Bottlenecks",
        source="hackernews",
        signal_score=200.0,
    )

    with (
        patch("veraxi_ymmp.editorial.topic_discovery.fetch_reddit_topics", return_value=[reddit_other, reddit_hit]),
        patch("veraxi_ymmp.editorial.topic_discovery.fetch_hackernews_topics", return_value=[hn_hit]),
    ):
        ranked = discover_topics(query="", sources=("reddit", "hackernews"))

    assert len(ranked) == 3
    # Converging Intel Foundry topics should outrank the single-source keyboard topic
    assert ranked[0].title != "Random Keyboard Review Thread"
    assert ranked[0].normalized_score > 100.0
    assert sorted(ranked[0].convergence_sources) == ["hackernews", "reddit"]


def test_bilingual_en_ja_convergence_and_outlier_pattern_transfer(tmp_path: Path) -> None:
    from veraxi_ymmp.editorial.topic_discovery import TopicCandidate

    corpus = tmp_path / "corpus.json"
    corpus.write_text(
        json.dumps(
            {
                "outliers": [
                    {
                        "video_id": "win1",
                        "title": "Why TSMC Left Intel Behind",
                        "channel_title": "Chip Insider",
                        "ratio_vs_mean": 6.5,
                        "views": 420000,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    yt_ja = TopicCandidate(
        title="インテル ファウンドリ 赤字の真実",
        source="youtube_suggest",
        signal_score=8.0,
        suggested_archetype="post_mortem",
    )
    hn_en = TopicCandidate(
        title="Intel Foundry Losses Widen in 2026",
        source="hackernews",
        signal_score=300.0,
        suggested_archetype="post_mortem",
    )

    with (
        patch("veraxi_ymmp.editorial.topic_discovery.fetch_youtube_suggest", return_value=[yt_ja]),
        patch("veraxi_ymmp.editorial.topic_discovery.fetch_hackernews_topics", return_value=[hn_en]),
    ):
        ranked = discover_topics(
            query="intel",
            sources=("youtube_suggest", "hackernews"),
            corpus_path=corpus,
        )

    assert len(ranked) == 2
    assert sorted(ranked[0].convergence_sources) == ["hackernews", "youtube_suggest"]
    assert "参考Winner (6.5x)" in ranked[0].angle_pitch


def test_packaging_gates_and_channel_retrospective(tmp_path: Path) -> None:
    from veraxi_ymmp.editorial.topic_discovery import (
        evaluate_packaging_gates,
        record_channel_outcome,
    )

    retro_path = tmp_path / "retrospective.json"
    summary = record_channel_outcome(
        retro_path,
        topic="Why Boeing Quality Collapsed",
        archetype="post_mortem",
        views=150000,
        ctr=0.082,
        avd_ratio=0.58,
    )
    assert summary["archetype_stats"]["post_mortem"]["avg_ctr"] == 0.082

    good = evaluate_packaging_gates(
        "なぜインテルのファウンドリ事業は赤字なのか",
        "post_mortem",
        thumbnail_hook="1兆円の赤字",
        retrospective_path=retro_path,
    )
    assert good["passed_minimum"] is True
    assert len(good["packaging_variants"]) == 3
    assert good["channel_archetype_baseline"]["avg_ctr"] == 0.082

    stale = evaluate_packaging_gates(
        "2023年の半導体市場",
        "invalid_arch",
        thumbnail_hook="これは6単語以上ある長すぎるサムネテキストです",
    )
    assert stale["gates"]["temporal_and_source_anchor"] is False
    assert stale["gates"]["conflict_archetype_lock"] is False
    assert stale["passed_minimum"] is False


def test_unseen_katakana_en_phonetic_convergence() -> None:
    from veraxi_ymmp.editorial.topic_discovery import TopicCandidate

    # Neither "Palworld" nor "Blackwell" is in _EN_JA_ALIASES; phonetic skeleton bridges them.
    yt_ja = TopicCandidate(
        title="パルワールド 特許 訴訟の行方",
        source="youtube_suggest",
        signal_score=9.0,
    )
    rd_en = TopicCandidate(
        title="Palworld Patent Lawsuit Update 2026",
        source="reddit",
        signal_score=400.0,
    )
    with (
        patch("veraxi_ymmp.editorial.topic_discovery.fetch_youtube_suggest", return_value=[yt_ja]),
        patch("veraxi_ymmp.editorial.topic_discovery.fetch_reddit_topics", return_value=[rd_en]),
    ):
        ranked = discover_topics(query="palworld", sources=("youtube_suggest", "reddit"))

    assert len(ranked) == 2
    assert sorted(ranked[0].convergence_sources) == ["reddit", "youtube_suggest"]


def test_studio_packaging_and_retrospective_handlers(tmp_path: Path) -> None:
    from veraxi_ymmp.app.studio_corpus_routes import (
        handle_packaging_check,
        handle_record_retrospective,
    )

    with patch("veraxi_ymmp.app.studio_corpus_routes._corpus_dir", return_value=tmp_path):
        code, rec = handle_record_retrospective(
            {"topic": "DeepSeek R2", "archetype": "gold_rush", "views": 80000, "ctr": 0.075, "avd_ratio": 0.55}
        )
        assert code == 200
        assert rec["total_videos"] == 1

        code2, pkg = handle_packaging_check(
            {"topic": "なぜDeepSeekはNVIDIAを揺るがしたのか", "archetype": "gold_rush", "thumbnail_hook": "AI覇権交代"}
        )
        assert code2 == 200
        assert pkg["passed_minimum"] is True
        assert pkg["channel_archetype_baseline"]["avg_ctr"] == 0.075
