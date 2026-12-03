import json
from pathlib import Path
from veraxi_ymmp.app.cli_ideate import cmd_ideate, ARCHETYPES


def test_cli_ideate_creates_expected_artifacts(tmp_path: Path) -> None:
    target_dir = tmp_path / "test_topic"
    argv = [
        "CrowdStrike Kernel Sensor Outage",
        "--archetype", "post_mortem",
        "--output", str(target_dir)
    ]

    cmd_ideate(argv)

    assert target_dir.exists()
    dossier_file = target_dir / "notebooklm_dossier.md"
    manifest_file = target_dir / "sources" / "manifest.json"
    seed_file = target_dir / "script_seed.json"

    assert dossier_file.exists()
    assert manifest_file.exists()
    assert seed_file.exists()

    dossier_text = dossier_file.read_text(encoding="utf-8")
    assert "CrowdStrike Kernel Sensor Outage" in dossier_text
    assert "Evidence Extraction Matrix" in dossier_text
    assert "Strict constraints" in dossier_text
    assert "No filler words" in dossier_text

    manifest_json = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest_json["topic"] == "CrowdStrike Kernel Sensor Outage"
    assert manifest_json["archetype"] == "post_mortem"

    seed_json = json.loads(seed_file.read_text(encoding="utf-8"))
    assert "ずんだもん" in seed_json["characters"]
    assert "四国めたん" in seed_json["characters"]
    assert "春日部つむぎ" in seed_json["characters"]


def test_cli_ideate_all_archetypes(tmp_path: Path) -> None:
    for arch_key in ARCHETYPES.keys():
        target_dir = tmp_path / f"test_{arch_key}"
        argv = [f"Topic {arch_key}", "--archetype", arch_key, "--output", str(target_dir)]
        cmd_ideate(argv)
        assert (target_dir / "notebooklm_dossier.md").exists()


def test_cli_ideate_resolves_topic_aligned_sources(tmp_path: Path) -> None:
    target_dir = tmp_path / "boj_yen"
    cmd_ideate([
        "日銀1.5%利上げでも円安161円が止まらない理由",
        "--archetype", "myth_vs_reality",
        "--output", str(target_dir),
    ])
    manifest_json = json.loads((target_dir / "sources" / "manifest.json").read_text(encoding="utf-8"))
    manifest_str = json.dumps(manifest_json, ensure_ascii=False)
    assert "0000000000/primary_anchor_doc.pdf" not in manifest_str
    assert "boj.or.jp" in manifest_str
    assert "mof.go.jp" in manifest_str
    assert "federalreserve.gov" in manifest_str
    dossier_text = (target_dir / "notebooklm_dossier.md").read_text(encoding="utf-8")
    assert "boj.or.jp" in dossier_text
    assert "Discover Sources" in dossier_text


def test_cli_ideate_agnostic_archetype_and_live_discovery(tmp_path: Path, monkeypatch) -> None:
    from types import SimpleNamespace
    import veraxi_ymmp.editorial.topic_discovery as td

    monkeypatch.setenv("VERAXI_ALLOW_LIVE_IN_TEST", "1")
    monkeypatch.setattr(
        td,
        "discover_topics",
        lambda *a, **kw: [
            SimpleNamespace(
                source="google_news",
                title="MIT / NIST Concrete Durability Study",
                source_url="https://www.nist.gov/publications/roman-concrete",
            ),
            SimpleNamespace(
                source="reddit",
                title="r/AskHistorians thread on Roman Concrete",
                source_url="https://www.reddit.com/r/AskHistorians/comments/example",
            ),
        ],
    )

    target_dir = tmp_path / "roman_concrete"
    cmd_ideate([
        "Why Roman Concrete Lasts 2000 Years",
        "--archetype", "myth_vs_reality",
        "--output", str(target_dir),
    ])
    manifest = json.loads((target_dir / "sources" / "manifest.json").read_text(encoding="utf-8"))
    assert "google_scholar" in manifest
    assert "arxiv_search" in manifest
    assert manifest["live_google_news_0"]["primary"] is True
    assert manifest["live_reddit_1"]["primary"] is False


def test_filter_reachable_sources_strips_404(monkeypatch) -> None:
    from veraxi_ymmp.app.cli_ideate import _filter_reachable_sources
    import veraxi_ymmp.app.cli_ideate as ci

    monkeypatch.setenv("VERAXI_VERIFY_URLS_IN_TEST", "1")
    monkeypatch.setattr(ci, "_is_url_reachable", lambda url, timeout=5.0: "broken-404" not in url)

    filtered = _filter_reachable_sources({
        "good": {"url": "https://www.boj.or.jp/about/press/koen_2026/ko261130a.htm", "title": "Good"},
        "bad": {"url": "https://www.boj.or.jp/broken-404", "title": "Bad"},
    })
    assert "good" in filtered
    assert "bad" not in filtered
