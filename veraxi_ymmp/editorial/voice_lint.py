"""Per-character Japanese sentence-ending (語尾 / gobi) drift linter.

Prevents VOICEVOX scripts from slipping into flat, generic Wikipedia-style
narration mid-video (the #1 giveaway of AI-generated explainer scripts).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence, Tuple

_METAN_FLAT_ENDING_RE = re.compile(
    r"(?:だった|した|ている|された|なった|いった|あった|言った|出した|作った|"
    r"伸びた|減った|増えた|落ちた|終わった|始めた|決めた|報じられた|陥った|"
    r"迫っている|直面している|見ている|持っている|なっている|いた|きた|出た|"
    r"できた|売れた|止めた|見せた|示した|残った|続いた|変わった|高まった|"
    r"広がった|下がった|上がった|失った|勝った|負けた|超えた|割った|込んだ|"
    r"です|ます|でした|ました)[。．]$"
)

_ZUNDAMON_ADULT_ENDING_RE = re.compile(
    r"(?:です|ます|でした|ました|だった|である)[。．]$"
)

_TSUMUGI_STIFF_ENDING_RE = re.compile(
    r"(?:である|(?:な)?のだ|ですわ|ですの|ますわ|ましたの|でしたわ)[。．！!？?]*$"
)

# Valid trailing endings that explicitly exempt a line from drift checks.
_METAN_OK_RE = re.compile(
    r"(?:ですわ|ですの|ますわ|ましたの|でしたわ|でしたの|ましたわ|"
    r"ますわよ|ですのよ|ですわね|ですのね|ますわね|ますのね|かしら|わね|のよ|よね|もの|だわ)[。．！!？?]*$"
)


def _strip_quoted_tail(text: str) -> str:
    """Ignore lines that end with a direct quotation (e.g., 『...』 or 「...」)."""
    return text.strip()


def find_gobi_drift_cuts(
    dialogue_entries: Sequence[Dict[str, Any]],
) -> List[Tuple[int, str, str]]:
    """Return ``(cut_index, character, text)`` for lines with drifted gobi."""
    drifted: List[Tuple[int, str, str]] = []
    for idx, entry in enumerate(dialogue_entries):
        character = str(entry.get("character", "")).strip()
        text = _strip_quoted_tail(str(entry.get("text", "")))
        if not text or text.endswith(("」", "』", "…")):
            continue

        if character == "四国めたん":
            if _METAN_OK_RE.search(text):
                continue
            if _METAN_FLAT_ENDING_RE.search(text):
                drifted.append((idx, character, text))
        elif character == "ずんだもん":
            if _ZUNDAMON_ADULT_ENDING_RE.search(text):
                drifted.append((idx, character, text))
        elif character == "春日部つむぎ":
            if _TSUMUGI_STIFF_ENDING_RE.search(text):
                drifted.append((idx, character, text))
    return drifted


def check_gobi_drift_warning(
    dialogue_entries: Sequence[Dict[str, Any]],
    violation_cls: Any,
) -> List[Any]:
    """Build a ``WARNING``-level pacing violation if any gobi drift is found."""
    drifted = find_gobi_drift_cuts(dialogue_entries)
    if not drifted:
        return []
    sample = ", ".join(f"#{i} ({c})" for i, c, _ in drifted[:5])
    return [
        violation_cls(
            rule_name="CHARACTER_GOBI_DRIFT",
            severity="WARNING",
            character=None,
            message=(
                f"Detected character gobi (語尾) drift at {len(drifted)} cut(s): "
                f"{sample}"
            ),
            remedy=(
                "Keep each speaker's ending register locked: 四国めたん "
                "(〜ですわ/〜ですの/〜ましたわ), ずんだもん (〜なのだ/〜のだ), "
                "春日部つむぎ (〜っす/casual)."
            ),
        )
    ]
