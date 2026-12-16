"""
Tactile Sound FX (Sonic Punctuation) Generator and Registry for veraxi-ymmp.

Provides procedural, broadcast-clean tactile sound design assets (WAV 48kHz 16-bit PCM)
without relying on external sound libraries or cartoon slapstick effects:
- whoosh_subtle: Soft airy transition whoosh on slide appearances
- impact_sub_bass: 55Hz cinematic sub-bass thud on alarming metrics / market shocks
- ui_snap: Tactile 2ms click / snap on micro-reaction punch-ins
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Dict


def generate_sub_bass_impact(out_path: Path, duration: float = 0.28, freq: float = 85.0, sample_rate: int = 48000) -> Path:
    """Generate a warm, muffled low-end drum thud (no harsh pure test tone)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_samples = int(duration * sample_rate)
    frames = bytearray()

    seed = 9876543
    lp = 0.0
    for i in range(total_samples):
        t = i / sample_rate
        env = math.exp(-t * 13.0)
        # Warm pitch drop from 85Hz down to ~42Hz
        current_freq = freq * (0.5 + 0.5 * math.exp(-t * 28.0))
        body = math.sin(2.0 * math.pi * current_freq * t) + 0.22 * math.sin(4.0 * math.pi * current_freq * t) * math.exp(-t * 25.0)
        # Soft transient beater thump
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        noise = (seed / 0x3FFFFFFF) - 1.0
        lp = lp * 0.88 + noise * 0.12
        attack = lp * math.exp(-t * 70.0) * 0.35
        sample = (body * env * 0.50 + attack)
        clamped = max(-1.0, min(1.0, sample))
        frames.extend(struct.pack("<h", int(clamped * 32767.0)))

    with wave.open(str(out_path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(bytes(frames))

    return out_path


def generate_subtle_whoosh(out_path: Path, duration: float = 0.22, sample_rate: int = 48000) -> Path:
    """Generate a soft, organic air/paper whoosh using filtered pink-ish noise (zero sine sweep)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_samples = int(duration * sample_rate)
    frames = bytearray()

    seed = 1234567
    lp1 = 0.0
    lp2 = 0.0
    hp = 0.0
    prev_in = 0.0

    for i in range(total_samples):
        t = i / sample_rate
        norm_t = t / duration
        # Smooth Hann bell envelope
        env = 0.5 * (1.0 - math.cos(2.0 * math.pi * norm_t))

        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        white = (seed / 0x3FFFFFFF) - 1.0
        # Gentle high-pass to remove sub rumble, then two-stage low-pass for warm air rush
        hp = 0.94 * (hp + white - prev_in)
        prev_in = white
        alpha = 0.05 + 0.14 * math.sin(math.pi * norm_t)
        lp1 = lp1 + alpha * (hp - lp1)
        lp2 = lp2 + alpha * (lp1 - lp2)

        sample = lp2 * env * 0.55
        clamped = max(-1.0, min(1.0, sample))
        frames.extend(struct.pack("<h", int(clamped * 32767.0)))

    with wave.open(str(out_path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(bytes(frames))

    return out_path


def generate_ui_snap(out_path: Path, duration: float = 0.045, sample_rate: int = 48000) -> Path:
    """Generate a soft, warm wooden/bubble pop (no harsh 1400Hz electronic beep)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_samples = int(duration * sample_rate)
    frames = bytearray()

    for i in range(total_samples):
        t = i / sample_rate
        env = math.exp(-t * 110.0)
        # Soft downward pitch pop (420Hz -> 180Hz)
        f = 180.0 + 240.0 * math.exp(-t * 140.0)
        sample = math.sin(2.0 * math.pi * f * t) * env * 0.32
        clamped = max(-1.0, min(1.0, sample))
        frames.extend(struct.pack("<h", int(clamped * 32767.0)))

    with wave.open(str(out_path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(bytes(frames))

    return out_path


def ensure_tactile_sfx_suite(target_dir: Path | None = None) -> Dict[str, Path]:
    """
    Ensure all three tactile sound design files exist on disk, generating them if missing.

    Returns:
        Dictionary mapping SFX name to its resolved Path.
    """
    base_dir = (target_dir or (Path(__file__).resolve().parent.parent.parent / "assets" / "sfx")).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)

    whoosh_p = base_dir / "whoosh_subtle.wav"
    impact_p = base_dir / "impact_sub_bass.wav"
    snap_p = base_dir / "ui_snap.wav"

    if not whoosh_p.exists():
        generate_subtle_whoosh(whoosh_p)
    if not impact_p.exists():
        generate_sub_bass_impact(impact_p)
    if not snap_p.exists():
        generate_ui_snap(snap_p)

    return {
        "whoosh": whoosh_p,
        "impact": impact_p,
        "snap": snap_p,
    }
