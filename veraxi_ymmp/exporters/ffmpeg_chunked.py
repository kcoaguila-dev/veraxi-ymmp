"""Chunked FFmpeg video assembly to prevent -12 OOM on long timelines."""
from __future__ import annotations

import logging
import subprocess
import time as _time
from pathlib import Path
from typing import Any, List, Tuple

logger = logging.getLogger(__name__)


def _ff_escape(path: Path) -> str:
    return str(path).replace("\\", "/").replace("'", "'\\''")


def slice_ffconcat(src_path: Path, seg_start: float, seg_end: float, out_path: Path) -> None:
    """Slice an ffconcat file to [seg_start, seg_end], rebasing timestamps to 0."""
    raw_lines = [ln.strip() for ln in src_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    entries: List[Tuple[str, float]] = []
    cur_file: str | None = None
    for ln in raw_lines:
        if ln.startswith("file "):
            if cur_file is not None:
                entries.append((cur_file, 1.0))
            cur_file = ln[5:].strip()
            if len(cur_file) >= 2 and cur_file[0] == "'" and cur_file[-1] == "'":
                cur_file = cur_file[1:-1]
        elif ln.startswith("duration ") and cur_file is not None:
            entries.append((cur_file, max(0.001, float(ln.split(None, 1)[1]))))
            cur_file = None
    if cur_file is not None:
        entries.append((cur_file, max(1.0, seg_end - seg_start + 5.0)))

    out_lines = ["ffconcat version 1.0"]
    cur_t = 0.0
    last_f: str | None = None
    for f_str, dur in entries:
        e_t = cur_t + dur
        if e_t > seg_start + 1e-4 and cur_t < seg_end - 1e-4:
            ov_s = max(cur_t, seg_start)
            ov_e = min(e_t, seg_end)
            ov_d = max(0.002, ov_e - ov_s)
            out_lines.append(f"file '{f_str}'")
            out_lines.append(f"duration {ov_d:.4f}")
            last_f = f_str
        cur_t = e_t
        if cur_t >= seg_end - 1e-4:
            break

    if last_f is None and entries:
        last_f = entries[-1][0]
        out_lines.append(f"file '{last_f}'")
        out_lines.append(f"duration {max(0.1, seg_end - seg_start):.4f}")
    if last_f is not None:
        out_lines.append(f"file '{last_f}'")
    out_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def render_chunked_video(
    st: Any,
    out_p: Path,
    ffmpeg_exe: str,
    codec: str,
    codec_args: List[str],
    master_audio: Path,
    chunk_sec: float = 150.0,
) -> None:
    """Render video in chunk_sec segments and mux with master_audio."""
    t0 = _time.time()
    seg_paths: List[Path] = []
    seg_idx = 0
    cur_s = 0.0
    while cur_s < st.total_duration - 1e-3:
        seg_e = min(st.total_duration, cur_s + chunk_sec)
        seg_dur = seg_e - cur_s
        is_last = seg_e >= st.total_duration - 1e-3

        sc_p = st.tmp_dir / f"seg_{seg_idx:02d}_scene.txt"
        slice_ffconcat(st.scene_concat, cur_s, seg_e, sc_p)
        cmd: List[str] = [ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", str(sc_p)]

        fc_lines: List[str] = [f"[0:v]fps={st.out_fps},format=rgba[v0]"]
        cur_v = "v0"
        for c_i, (c_txt, cx, cy) in enumerate(st.char_concat_streams, start=1):
            c_seg = st.tmp_dir / f"seg_{seg_idx:02d}_char{c_i}.txt"
            slice_ffconcat(c_txt, cur_s, seg_e, c_seg)
            cmd.extend(["-f", "concat", "-safe", "0", "-i", str(c_seg)])
            nxt = f"v{c_i}"
            fc_lines.append(f"[{c_i}:v]fps={st.out_fps},format=rgba[ch{c_i}]")
            fc_lines.append(f"[{cur_v}][ch{c_i}]overlay={cx}:{cy}:eof_action=pass:shortest=0[{nxt}]")
            cur_v = nxt

        if is_last and not st.is_vertical:
            fc_lines.append(f"[{cur_v}]fade=t=out:st={max(0.0, seg_dur - 0.6):.3f}:d=0.6,format=yuv420p[vout]")
        else:
            fc_lines.append(f"[{cur_v}]format=yuv420p[vout]")

        fc_p = st.tmp_dir / f"seg_{seg_idx:02d}_fc.txt"
        fc_p.write_text(";\n".join(fc_lines), encoding="utf-8")
        seg_mp4 = st.tmp_dir / f"seg_{seg_idx:02d}.mp4"
        cmd.extend([
            "-filter_complex_threads", "1", "-filter_complex_script", str(fc_p),
            "-map", "[vout]", "-an", "-threads", "1",
            "-c:v", codec, *codec_args, "-r", str(st.out_fps), "-t", f"{seg_dur:.3f}", str(seg_mp4),
        ])
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg chunk {seg_idx} exited with {proc.returncode}: {proc.stderr[-500:]}")
        seg_paths.append(seg_mp4)
        cur_s = seg_e
        seg_idx += 1

    seg_concat = st.tmp_dir / "seg_concat.txt"
    seg_concat.write_text(
        "\n".join(["ffconcat version 1.0"] + [f"file '{_ff_escape(sp)}'" for sp in seg_paths]) + "\n",
        encoding="utf-8",
    )
    fade_st = max(0.0, st.total_duration - 2.6)
    mux_cmd = [
        ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", str(seg_concat),
        "-i", str(master_audio), "-c:v", "copy",
        "-af", f"afade=t=out:st={fade_st:.3f}:d=2.4:curve=qsin",
        "-c:a", "aac", "-b:a", "192k", "-t", f"{st.total_duration:.3f}", str(out_p),
    ]
    mux_proc = subprocess.run(mux_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if mux_proc.returncode != 0:
        raise RuntimeError(f"FFmpeg chunk mux exited with {mux_proc.returncode}: {mux_proc.stderr[-500:]}")
    for sp in seg_paths:
        sp.unlink(missing_ok=True)
    logger.info(f"FFmpegRenderer (chunked x{len(seg_paths)}) finished in {_time.time() - t0:.2f}s")
