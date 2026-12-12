"""Tests for 1M+ view rival-grade thumbnail layouts (`corporate_autopsy`, `comic_split`)."""

from __future__ import annotations

from pathlib import Path
from PIL import Image

from veraxi_ymmp.graphics.thumbnail import (
    ThumbnailConfig,
    auto_extract_variant_configs,
    generate_thumbnail,
    validate_thumbnail_visual_qa,
)


def test_corporate_autopsy_layout_passes_visual_qa(tmp_path: Path) -> None:
    out_img = tmp_path / "autopsy_thumb.png"
    cfg = ThumbnailConfig(
        title_line1="日本長期信用銀行",
        title_line2="なぜ破綻したのか？",
        highlight_word="破綻",
        badge="【しくじり企業】",
        character="ずんだもん",
        emotion="surprised",
        theme="red",
        layout="corporate_autopsy",
    )
    res = generate_thumbnail(cfg, out_img)
    assert res.exists()
    with Image.open(res) as im:
        assert im.size == (1920, 1080)
    qa = validate_thumbnail_visual_qa(res)
    assert qa["passed"] is True, f"Visual QA failed: {qa}"
    assert qa["checks"]["timestamp_deadzone_safe"] is True
    assert qa["checks"]["mobile_contrast_high"] is True


def test_comic_split_native_layout_passes_visual_qa(tmp_path: Path) -> None:
    out_img = tmp_path / "comic_split_thumb.png"
    cfg = ThumbnailConfig(
        title_line1="ワークマン 崩壊",
        title_line2="戦略ミスった…",
        eyebrow_text="作業服シェアNo1",
        stat_callout="株価61%大暴落",
        sub_hook="職人さんの味方♪",
        character="ずんだもん",
        theme="red",
        layout="comic_split",
    )
    res = generate_thumbnail(cfg, out_img)
    assert res.exists()
    with Image.open(res) as im:
        assert im.size == (1920, 1080)
    qa = validate_thumbnail_visual_qa(res)
    assert qa["passed"] is True, f"Visual QA failed: {qa}"
    assert qa["checks"]["timestamp_deadzone_safe"] is True
    assert qa["checks"]["mobile_contrast_high"] is True


def test_variant_b_uses_corporate_autopsy_when_base_is_classic_split() -> None:
    base = ThumbnailConfig(
        title_line1="テスト企業",
        title_line2="大赤字の理由",
        highlight_word="大赤字",
        layout="classic_split",
    )
    variants = auto_extract_variant_configs(base)
    assert variants["A"].layout == "classic_split"
    assert variants["B"].layout == "corporate_autopsy"
    assert variants["B"].theme == "red"
