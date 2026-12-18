"""Unit tests for per-character Japanese gobi drift linter."""
from __future__ import annotations

from veraxi_ymmp.editorial.pacing import PacingRuleViolation
from veraxi_ymmp.editorial.voice_lint import (
    check_gobi_drift_warning,
    find_gobi_drift_cuts,
)


def test_metan_flags_flat_narration_and_allows_ojousama() -> None:
    entries = [
        {"character": "四国めたん", "text": "スシローの親会社株まで急落したと報じられた。"},
        {"character": "四国めたん", "text": "純利益はほぼ半分になりましたの。"},
        {"character": "四国めたん", "text": "売上は過去最高ですわ。"},
        {"character": "四国めたん", "text": "まさに『逆転劇』ですわね。"},
    ]
    drifted = find_gobi_drift_cuts(entries)
    assert [(i, c) for i, c, _ in drifted] == [(0, "四国めたん")]


def test_zundamon_flags_adult_formal_endings() -> None:
    entries = [
        {"character": "ずんだもん", "text": "それは大変な問題です。"},
        {"character": "ずんだもん", "text": "利益が消し飛んだのだ！"},
        {"character": "ずんだもん", "text": "コラボ頼みの罠なのだ？"},
    ]
    drifted = find_gobi_drift_cuts(entries)
    assert [(i, c) for i, c, _ in drifted] == [(0, "ずんだもん")]


def test_tsumugi_flags_wrong_character_gobi() -> None:
    entries = [
        {"character": "春日部つむぎ", "text": "これは結構やばいっすね！"},
        {"character": "春日部つむぎ", "text": "利益が減ったのだ！"},
    ]
    drifted = find_gobi_drift_cuts(entries)
    assert [(i, c) for i, c, _ in drifted] == [(1, "春日部つむぎ")]


def test_quoted_lines_are_ignored() -> None:
    entries = [
        {"character": "四国めたん", "text": "社長はこう言った。「まだ戦える」"},
        {"character": "四国めたん", "text": "答えは一つ…"},
    ]
    assert find_gobi_drift_cuts(entries) == []


def test_check_gobi_drift_warning_emits_pacing_violation() -> None:
    entries = [
        {"character": "四国めたん", "text": "経常損失に転落した。"},
    ]
    res = check_gobi_drift_warning(entries, PacingRuleViolation)
    assert len(res) == 1
    assert res[0].rule_name == "CHARACTER_GOBI_DRIFT"
    assert res[0].severity == "WARNING"
