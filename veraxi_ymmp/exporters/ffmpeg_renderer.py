import json
import logging
import os
import re
import subprocess
import tempfile
import time as _time
import wave
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from veraxi_ymmp.audio.phonetics import extract_phonetic_blocks
from veraxi_ymmp.core.constants import DEFAULT_BGM_DUCKING_VOLUME
from veraxi_ymmp.core.ir import CameraShotIR, TimelineIR
from veraxi_ymmp.core.ports import ExportResult
from veraxi_ymmp.core.staging import should_trigger_speed_lines
from veraxi_ymmp.exporters.moviepy_renderer import _is_background_clip
from veraxi_ymmp.graphics.manga_fx import (
    build_pop_in_frames, dim_character_sprite, render_npc_prop_card, render_speed_lines_overlay,
)
from veraxi_ymmp.graphics.typography import (
    calculate_speech_plate_geometry, draw_rounded_speech_bubble, get_char_color, wrap_japanese,
)

logger = logging.getLogger(__name__)


def _get_ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg
        return str(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        return "ffmpeg"


@lru_cache(maxsize=1)
def _detect_h264_encoder(ffmpeg_exe: str) -> Tuple[str, List[str]]:
    """Probe hardware H.264 encoders in priority order, falling back to libx264."""
    if os.environ.get("VERAXI_FORCE_LIBX264") == "1":
        return "libx264", ["-preset", "veryfast", "-tune", "zerolatency", "-crf", "19"]
    candidates: List[Tuple[str, List[str]]] = [
        ("h264_nvenc", ["-preset", "p4", "-cq", "20", "-b:v", "0"]), ("h264_qsv", ["-preset", "faster", "-global_quality", "20"]),
        ("h264_amf", ["-quality", "balanced", "-rc", "cqp", "-qp_i", "20", "-qp_p", "20"]), ("libx264", ["-preset", "veryfast", "-tune", "zerolatency", "-crf", "19"]),
    ]
    for codec, args in candidates:
        try:
            res = subprocess.run(
                [ffmpeg_exe, "-y", "-f", "lavfi", "-i", "color=c=black:s=320x240:d=0.2", "-c:v", codec, "-f", "null", "NUL"],
                capture_output=True,
                timeout=10,
            )
            if res.returncode == 0:
                logger.info(f"FFmpegRenderer selected H.264 encoder: {codec}")
                return codec, args
        except Exception:
            continue
    return "libx264", ["-preset", "veryfast", "-crf", "18"]

def _probe_wav_duration(path: Path) -> float:
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                fr, nf = w.getframerate(), w.getnframes()
                if fr > 0:
                    return nf / float(fr)
        except Exception:
            pass
    try:
        out = subprocess.run(
            [_get_ffmpeg_exe(), "-i", str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        ).stderr
        for line in out.splitlines():
            if "Duration:" in line:
                h, m, s = line.split("Duration:", 1)[1].split(",", 1)[0].strip().split(":")
                return int(h) * 3600 + int(m) * 60 + float(s)
    except Exception:
        pass
    return 0.0


def _ff_escape_concat(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace("'", "'\\''")


def _safe_alpha_composite(canvas: Image.Image, overlay: Image.Image, dest_x: int, dest_y: int) -> None:
    cw, ch = canvas.size
    ow, oh = overlay.size
    src_x, src_y = max(0, -dest_x), max(0, -dest_y)
    dst_x, dst_y = max(0, dest_x), max(0, dest_y)
    copy_w, copy_h = min(ow - src_x, cw - dst_x), min(oh - src_y, ch - dst_y)
    if copy_w <= 0 or copy_h <= 0:
        return
    if src_x == 0 and src_y == 0 and copy_w == ow and copy_h == oh:
        canvas.alpha_composite(overlay, dest=(dst_x, dst_y))
    else:
        canvas.alpha_composite(overlay.crop((src_x, src_y, src_x + copy_w, src_y + copy_h)), dest=(dst_x, dst_y))


def _merge_timestamps(pts: set[float]) -> List[float]:
    s_sorted = sorted(pts)
    merged = [s_sorted[0]]
    for p in s_sorted[1:]:
        if p - merged[-1] >= 0.005:
            merged.append(p)
    return merged


def _apply_camera_crop(img: Image.Image, zoom: float, pan_x: float, pan_y: float) -> Image.Image:
    if zoom <= 1.005:
        return img
    w, h = img.size
    cw, ch = max(1, int(round(w / zoom))), max(1, int(round(h / zoom)))
    cx = max(0, min(w - cw, int(round((w - cw) * 0.5 + pan_x))))
    cy = max(0, min(h - ch, int(round((h - ch) * 0.5 + pan_y))))
    return img.crop((cx, cy, cx + cw, cy + ch)).resize((w, h), Image.Resampling.LANCZOS)


@dataclass
class _FFState:
    ir: TimelineIR
    tmp_dir: Path
    fps: int
    out_fps: int
    is_vertical: bool
    target_w: int
    target_h: int
    total_duration: float = 0.0
    frame_to_time: Dict[int, float] = field(default_factory=dict)
    talk_times: List[Tuple[float, float, str, str, str]] = field(default_factory=list)
    char_open_intervals: Dict[str, List[Tuple[float, float]]] = field(default_factory=dict)
    unique_chars: List[str] = field(default_factory=list)
    audio_events: List[Tuple[Path, float, float, float, bool]] = field(default_factory=list)
    bubble_events: List[Tuple[Image.Image, int, int, float, float]] = field(default_factory=list)
    broll_events: List[Tuple[Image.Image, int, int, float, float, bool]] = field(default_factory=list)
    broll_ranges: List[Tuple[float, float]] = field(default_factory=list)
    hook_hide_ranges: List[Tuple[float, float]] = field(default_factory=list)
    camera_events: List[Tuple[float, float, float, float, float]] = field(default_factory=list)
    scene_concat: Optional[Path] = None
    char_concat_streams: List[Tuple[Path, int, int]] = field(default_factory=list)


class FFmpegRenderer:
    """High-speed native FFmpeg filter_complex renderer for TimelineIR."""

    def __init__(self, ir: TimelineIR, fast_qa_duration: Optional[float] = None) -> None:
        self.ir = ir
        self.fast_qa_duration = fast_qa_duration

    @staticmethod
    def _is_vertical_ir(ir: TimelineIR) -> bool:
        t_data = getattr(ir, "template_data", {})
        tl = t_data.get("Timelines", [{}])[0] if t_data.get("Timelines") else t_data.get("Timeline", {})
        v_info = tl.get("VideoInfo", {}) if isinstance(tl, dict) else {}
        return bool(v_info.get("Height", 1080) > v_info.get("Width", 1920))

    def _can_render_natively(self) -> bool:
        return not bool(getattr(self.ir, "dynamic_video_clips", None))

    def _build_base_canvas_img(self, is_vertical: bool, target_w: int, target_h: int) -> Image.Image:
        if is_vertical:
            from veraxi_ymmp.graphics.broll_shorts import _load_broll_font

            bg = Image.new("RGBA", (1080, 1920), (253, 246, 236, 255))
            hook_title = ""
            try:
                if self.ir.dynamic_image_clips:
                    m_path = Path(str(self.ir.dynamic_image_clips[0].image_path)).parent.parent / "broll_manifest.json"
                    if m_path.exists():
                        m_data = json.loads(m_path.read_text(encoding="utf-8"))
                        if isinstance(m_data, list) and m_data:
                            hook_title = str(m_data[0].get("hook_text", "")).strip()
            except Exception:
                pass
            if hook_title:
                bdraw = ImageDraw.Draw(bg)
                raw = [ln.strip() for ln in hook_title.splitlines() if ln.strip()]
                top_lines = [raw[0] + raw[1], "".join(raw[2:])] if len(raw) >= 4 else ([raw[0], "".join(raw[1:])] if len(raw) >= 2 else [hook_title])
                fsize = 64
                hfont = _load_broll_font(fsize, bold=True)
                while fsize > 38 and any(bdraw.textlength(ln, font=hfont) > 1000 for ln in top_lines):
                    fsize -= 4
                    hfont = _load_broll_font(fsize, bold=True)
                line_h = int(fsize * 1.24)
                start_y = max(36, 170 - (line_h * len(top_lines)) // 2)
                for idx, ln in enumerate(top_lines):
                    bdraw.text((540, start_y + idx * line_h + line_h // 2), ln, font=hfont, fill=(20, 20, 24, 255), anchor="mm")
                bdraw.rectangle([70, 306, 1010, 314], fill=(210, 35, 35, 255))
            return bg

        for cand in (
            Path("assets/bg/default_dark.png"),
            Path("assets/bg/classroom.jpg"),
            Path("assets/classroom.jpg"),
            Path("assets/default_dark.png"),
        ):
            if cand.exists():
                with Image.open(cand) as im:
                    return im.convert("RGBA").resize((target_w, target_h), Image.Resampling.LANCZOS)
        return Image.new("RGBA", (target_w, target_h), (15, 23, 42, 255))

    def _render_bubble_img(
        self,
        text: str,
        border_color: Tuple[int, int, int, int],
        is_vertical: bool,
        subtitle_style: str = "outlined",
        tail_direction: Optional[str] = None,
    ) -> Tuple[Image.Image, int, int, int]:
        if is_vertical:
            from veraxi_ymmp.graphics.broll_shorts import _load_broll_font

            canvas_w, canvas_h, fsize = 980, 340, 62
            font = _load_broll_font(fsize, bold=True)
            wrapped = wrap_japanese(text.strip(), width=13).splitlines() or [text.strip()]
            while len(wrapped) > 4 and fsize > 44:
                fsize -= 4
                font = _load_broll_font(fsize, bold=True)
                wrapped = wrap_japanese(text.strip(), width=15).splitlines() or [text.strip()]

            img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            line_h = int(fsize * 1.32)
            start_y = max(12, (canvas_h - line_h * len(wrapped)) // 2)
            hl_re = re.compile(r"([0-9０-９]+[%％万億兆円か月割倍]*|過去最高[益]?|大減益|減益|大赤字|激減|最高益|赤字)")

            for li, line in enumerate(wrapped):
                cy = start_y + li * line_h + line_h // 2
                cur_x = (canvas_w - draw.textlength(line, font=font)) / 2.0
                for part in hl_re.split(line):
                    if not part:
                        continue
                    fill_col = (255, 215, 0, 255) if hl_re.fullmatch(part) else (255, 255, 255, 255)
                    draw.text((cur_x + 3, cy + 5), part, font=font, fill=(0, 0, 0, 140), anchor="lm", stroke_width=10, stroke_fill=(0, 0, 0, 140))
                    draw.text((cur_x, cy), part, font=font, fill=fill_col, anchor="lm", stroke_width=10, stroke_fill=(18, 18, 22, 255))
                    cur_x += draw.textlength(part, font=font)
            return img, canvas_w, canvas_h, 975

        if subtitle_style == "outlined":
            from veraxi_ymmp.graphics.broll_shorts import _load_broll_font

            canvas_w, canvas_h, fsize = 960, 180, 42
            font = _load_broll_font(fsize, bold=True)
            wrapped = wrap_japanese(text.strip(), width=20).splitlines()
            while len(wrapped) > 2 and fsize > 30:
                fsize -= 4
                font = _load_broll_font(fsize, bold=True)
                wrapped = wrap_japanese(text.strip(), width=23).splitlines()
            img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            line_h = int(fsize * 1.32)
            total_h = line_h * len(wrapped)
            start_y = max(8, (canvas_h - total_h) // 2)
            stroke_col = (border_color[0], border_color[1], border_color[2], 255)
            for li, line in enumerate(wrapped):
                cy = start_y + li * line_h + line_h // 2
                draw.text((canvas_w // 2 + 2, cy + 4), line, font=font, fill=(0, 0, 0, 170), anchor="mm", stroke_width=8, stroke_fill=(0, 0, 0, 170))
                draw.text((canvas_w // 2, cy), line, font=font, fill=(255, 255, 255, 255), anchor="mm", stroke_width=7, stroke_fill=stroke_col)
            return img, canvas_w, canvas_h, 885

        geom = calculate_speech_plate_geometry(
            text=text, font_size=38, canvas_w=760, canvas_h=220, wrap_width=15, spacing=10, auto_scale_down=True, pad_x=56, max_box_w=680
        )
        eff_w = max(720, int(geom.box_w) + 96)
        eff_h = max(220, int(geom.box_h) + 72)
        if eff_w != 760 or eff_h != 220:
            geom = calculate_speech_plate_geometry(
                text=text, font_size=38, canvas_w=eff_w, canvas_h=eff_h, wrap_width=15, spacing=10, auto_scale_down=True, pad_x=56, max_box_w=680
            )
        img = draw_rounded_speech_bubble(
            canvas_size=(eff_w, eff_h),
            geometry=geom,
            border_color=border_color,
            fill_color=(255, 255, 255, 248),
            border_width=4,
            corner_radius=24,
            shadow_offset=(2, 3),
            shadow_color=(0, 0, 0, 75),
            shadow_blur=7,
            draw_text=True,
            text_color=(24, 24, 27, 255),
            text_spacing=10,
            tail_direction=tail_direction,
        )
        return img, eff_w, eff_h, int(round(780.0 - geom.box_y - geom.box_h))

    def _collect_voice_stage(self, st: _FFState) -> None:
        current_time = 0.0
        prev_skit: Optional[Tuple[Image.Image, int, float]] = None
        for vc in st.ir.voice_clips:
            if not vc.audio_path:
                continue
            audio_path = Path(vc.audio_path)
            if not audio_path.exists():
                continue
            dur = _probe_wav_duration(audio_path) or max(0.1, vc.length / float(st.fps))
            start_t = current_time
            st.frame_to_time[vc.start_frame] = start_t
            end_t = start_t + dur

            st.audio_events.append((audio_path, start_t, dur, 1.0, False))
            st.talk_times.append((start_t, end_t, vc.emotion, vc.motion, vc.character))
            if vc.character not in st.unique_chars:
                st.unique_chars.append(vc.character)
            st.char_open_intervals.setdefault(vc.character, [])

            for b_s, b_e, is_open in extract_phonetic_blocks(vc.audio_query, dur, fps=st.fps):
                if is_open:
                    st.char_open_intervals[vc.character].append((start_t + b_s, start_t + b_e))

            s_style = getattr(vc, "subtitle_style", "outlined")
            char_pos = getattr(vc, "character_position", "center")
            tail_dir = char_pos if (s_style in ("bubble", "default") and char_pos in ("left", "right")) else None
            b_img, bw, _, layout_y = self._render_bubble_img(
                vc.text, get_char_color(vc.character), is_vertical=st.is_vertical,
                subtitle_style=s_style, tail_direction=tail_dir,
            )
            if st.is_vertical:
                if start_t >= 0.05:
                    bx = (st.target_w - bw) // 2
                    st.bubble_events.append((b_img, bx, 1110, start_t, end_t))
            elif s_style == "outlined":
                bx = (st.target_w - bw) // 2
                st.bubble_events.append((b_img, bx, layout_y, start_t, end_t))
                prev_skit = None
            elif s_style == "bubble":
                bx = max(320, (st.target_w - bw) // 2 + (-100 if char_pos == "left" else (100 if char_pos == "right" else 0)))
                st.bubble_events.append((b_img, bx, max(560, layout_y + 150), start_t, end_t))
                prev_skit = None
            else:
                char_idx = st.unique_chars.index(vc.character)
                bx = 240 if char_idx == 0 else (1040 if char_idx == 1 else 640)
                if prev_skit is not None and (start_t - prev_skit[2]) < 0.6:
                    st.bubble_events.append((prev_skit[0], prev_skit[1], max(120, layout_y - 190), start_t, end_t))
                st.bubble_events.append((b_img, bx, layout_y, start_t, end_t))
                prev_skit = (b_img, bx, end_t)

            if not st.is_vertical and bool(getattr(st.ir, "enable_manga_fx", True)):
                sfx_val = getattr(vc, "sfx", None)
                cam_match = next(
                    (cs for cs in getattr(st.ir, "camera_shots", []) if cs.start_frame == vc.start_frame),
                    CameraShotIR(start_frame=vc.start_frame, length=vc.length),
                )
                if should_trigger_speed_lines({"text": vc.text, "emotion": vc.emotion, "sfx": sfx_val}, cam_match):
                    cx_sp = 1480.0 if char_pos == "right" else (440.0 if char_pos == "left" else 960.0)
                    sl_img = render_speed_lines_overlay(canvas_size=(st.target_w, st.target_h), center=(cx_sp, 520.0))
                    st.broll_events.append((sl_img, 0, 0, start_t, end_t, True))
                    if float(cam_match.zoom) <= 1.005 and (end_t - start_t) >= 0.3:
                        px_auto = 0.22 if char_pos == "right" else (-0.22 if char_pos == "left" else 0.0)
                        st.camera_events.append((start_t, end_t, 1.06, px_auto, 0.05))
            if not st.is_vertical:
                self._collect_voice_overlays(st, vc, char_pos, start_t, end_t)
            current_time = end_t
            st.frame_to_time[vc.start_frame + vc.length] = current_time

        st.total_duration = current_time if st.is_vertical else (current_time + 2.0)
        if self.fast_qa_duration is not None:
            st.total_duration = min(st.total_duration, float(self.fast_qa_duration))

        for cs in getattr(st.ir, "camera_shots", []):
            cs_s = st.frame_to_time.get(cs.start_frame, cs.start_frame / float(st.fps))
            cs_end_fr = cs.start_frame + cs.length
            cs_e = st.frame_to_time.get(cs_end_fr, cs_end_fr / float(st.fps))
            if cs_e > cs_s and float(cs.zoom) > 1.005:
                st.camera_events.append((cs_s, cs_e, float(cs.zoom), float(cs.pan_x), float(cs.pan_y)))

    def _collect_voice_overlays(self, st: _FFState, vc: Any, char_pos: str, start_t: float, end_t: float) -> None:
        npc_val = getattr(vc, "npc_image", None)
        if npc_val:
            vc_end_f = vc.start_frame + vc.length
            overlapping_broll = [
                dc for dc in st.ir.dynamic_image_clips
                if not _is_background_clip(dc)
                and min(vc_end_f, dc.start_frame + (dc.length if dc.length > 0 else 10**9)) > max(vc.start_frame, dc.start_frame)
            ]
            has_slide_or_kw = any(any(k in dc.image_path.name.lower() for k in ("slide_", "kw_")) for dc in overlapping_broll)
            if not overlapping_broll:
                npc_card = render_npc_prop_card(Path(npc_val), max_size=(760, 560))
                if npc_card is not None:
                    st.bubble_events.extend(build_pop_in_frames(npc_card, (st.target_w - npc_card.width) // 2, 72, start_t, end_t))
            elif not has_slide_or_kw:
                npc_card = render_npc_prop_card(Path(npc_val), max_size=(340, 320))
                if npc_card is not None:
                    nx = 70 if char_pos == "right" else (st.target_w - npc_card.width - 70)
                    st.bubble_events.extend(build_pop_in_frames(npc_card, nx, 120, start_t, end_t))
        if getattr(vc, "chapter", None):
            from veraxi_ymmp.graphics.broll_shorts import _load_broll_font
            ch_txt = str(vc.chapter)
            cfont = _load_broll_font(26, bold=True)
            cw = int(ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(ch_txt, font=cfont)) + 40
            pill = Image.new("RGBA", (cw, 52), (0, 0, 0, 0))
            pdraw = ImageDraw.Draw(pill)
            pdraw.rounded_rectangle([0, 0, cw - 1, 51], radius=14, fill=(15, 23, 42, 220), outline=(251, 191, 36, 230), width=2)
            pdraw.text((cw // 2, 26), ch_txt, font=cfont, fill=(251, 191, 36, 255), anchor="mm")
            st.bubble_events.append((pill, 40, 28, start_t, end_t))

    def _collect_broll_stage(self, st: _FFState) -> None:
        for d_clip in st.ir.dynamic_image_clips:
            src_img = Path(d_clip.image_path)
            if not src_img.exists():
                continue
            is_bg = _is_background_clip(d_clip)
            s_t = st.frame_to_time.get(d_clip.start_frame, d_clip.start_frame / float(st.fps))
            end_fr = d_clip.start_frame + d_clip.length
            dur = (st.total_duration - s_t) if (d_clip.length == -1 or end_fr not in st.frame_to_time) else (st.frame_to_time[end_fr] - s_t)
            e_t = s_t + max(0.0, dur)
            if not is_bg:
                st.broll_ranges.append((s_t, e_t))

            with Image.open(src_img) as im:
                iw, ih = im.size
                rgba = im.convert("RGBA")
                if st.is_vertical:
                    if is_bg:
                        new_w = max(1, int(round(iw * (1920.0 / float(ih)))))
                        rgba = rgba.resize((new_w, 1920), Image.Resampling.LANCZOS)
                        bx, by = (st.target_w - new_w) // 2, 0
                    elif ih >= 1900:
                        bx, by = (st.target_w - iw) // 2, (st.target_h - ih) // 2
                        if s_t < 0.05:
                            st.hook_hide_ranges.append((s_t, e_t))
                    else:
                        if iw != 1080:
                            rgba = rgba.resize((1080, max(1, int(round(ih * (1080.0 / float(iw)))))), Image.Resampling.LANCZOS)
                        bx, by = 0, 340
                else:
                    lname = src_img.name.lower()
                    is_fullbleed = is_bg or any(k in lname for k in ("disclaimer", "fullbleed", "_card"))
                    if is_fullbleed:
                        if (iw, ih) != (1920, 1080):
                            rgba = rgba.resize((1920, 1080), Image.Resampling.LANCZOS)
                        if is_bg and lname != "default_dark.png":
                            scrim = Image.new("RGBA", (1920, 1080), (15, 23, 42, 110))
                            rgba.alpha_composite(scrim)
                        bx, by = 0, 0
                        if not is_bg:
                            st.hook_hide_ranges.append((s_t, e_t))
                    else:
                        from veraxi_ymmp.graphics.broll_framing import frame_photo_card, is_opaque_photo
                        scale = min(1420.0 / float(max(1, iw)), 590.0 / float(max(1, ih)))
                        nw, nh = max(1, int(round(iw * scale))), max(1, int(round(ih * scale)))
                        rgba = rgba.resize((nw, nh), Image.Resampling.LANCZOS) if (nw, nh) != (iw, ih) else rgba
                        rgba = frame_photo_card(rgba) if is_opaque_photo(src_img) else rgba
                        bx, by = (st.target_w - rgba.size[0]) // 2, 54
                st.broll_events.append((rgba, bx, by, s_t, e_t, is_bg))
        last_bg_idx = max((i for i, ev in enumerate(st.broll_events) if ev[5]), default=None)
        if last_bg_idx is not None:
            rgba, bx, by, s_t, e_t, is_bg = st.broll_events[last_bg_idx]
            if e_t < st.total_duration:
                st.broll_events[last_bg_idx] = (rgba, bx, by, s_t, st.total_duration, is_bg)

    def _build_scene_concat(self, st: _FFState) -> None:
        base_canvas = self._build_base_canvas_img(st.is_vertical, st.target_w, st.target_h)
        pts = {0.0, st.total_duration}
        for _, _, _, s_t, e_t, _ in st.broll_events:
            pts.update((max(0.0, min(st.total_duration, s_t)), max(0.0, min(st.total_duration, e_t))))
        for _, _, _, s_t, e_t in st.bubble_events:
            pts.update((max(0.0, min(st.total_duration, s_t)), max(0.0, min(st.total_duration, e_t))))
        for s_t, e_t, _, _, _ in st.camera_events:
            pts.update((max(0.0, min(st.total_duration, s_t)), max(0.0, min(st.total_duration, e_t))))
        merged = _merge_timestamps(pts)
        if merged[-1] < st.total_duration:
            merged[-1] = st.total_duration

        cache: Dict[Tuple[Tuple[int, ...], Tuple[int, ...], Tuple[float, float, float]], Path] = {}
        concat_p = st.tmp_dir / "scene_concat.txt"
        lines = ["ffconcat version 1.0"]
        last_p: Optional[Path] = None

        for idx in range(len(merged) - 1):
            t_s, t_e = merged[idx], merged[idx + 1]
            dur = t_e - t_s
            if dur <= 0.001:
                continue
            t_mid = (t_s + t_e) * 0.5
            act_b = tuple(i for i, (_, _, _, bs, be, _) in enumerate(st.broll_events) if bs <= t_mid < be)
            act_u = tuple(i for i, (_, _, _, bs, be) in enumerate(st.bubble_events) if bs <= t_mid < be)
            cam_key = next(((zm, px, py) for cs_s, cs_e, zm, px, py in st.camera_events if cs_s <= t_mid < cs_e), (1.0, 0.0, 0.0))
            key = (act_b, act_u, cam_key)
            if key not in cache:
                comp = base_canvas.copy()
                for bi in act_b:
                    if st.broll_events[bi][5]:
                        _safe_alpha_composite(comp, st.broll_events[bi][0], st.broll_events[bi][1], st.broll_events[bi][2])
                for bi in act_b:
                    if not st.broll_events[bi][5]:
                        _safe_alpha_composite(comp, st.broll_events[bi][0], st.broll_events[bi][1], st.broll_events[bi][2])
                if cam_key[0] > 1.005:
                    comp = _apply_camera_crop(comp, cam_key[0], cam_key[1], cam_key[2])
                for bui in act_u:
                    _safe_alpha_composite(comp, st.bubble_events[bui][0], st.bubble_events[bui][1], st.bubble_events[bui][2])
                sp_path = st.tmp_dir / f"scene_{len(cache):03d}.jpg"
                comp.convert("RGB").save(sp_path, "JPEG", quality=93)
                cache[key] = sp_path
            last_p = cache[key]
            lines.extend((f"file '{_ff_escape_concat(last_p)}'", f"duration {dur:.4f}"))

        if last_p is None:
            last_p = st.tmp_dir / "scene_000.png"
            base_canvas.convert("RGB").save(last_p, "PNG", compress_level=1)
            lines.extend((f"file '{_ff_escape_concat(last_p)}'", f"duration {st.total_duration:.4f}"))
        lines.extend((f"file '{_ff_escape_concat(last_p)}'", "duration 3.0000", f"file '{_ff_escape_concat(last_p)}'"))
        concat_p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        st.scene_concat = concat_p

    def _build_char_concats(self, st: _FFState) -> None:
        is_deep_analysis = not st.is_vertical and any(
            getattr(vc, "subtitle_style", "outlined") == "outlined" for vc in st.ir.voice_clips
        )
        char_h = 500 if st.is_vertical else (760 if is_deep_analysis else 1250)
        y_pos = 1420 if st.is_vertical else (700 if is_deep_analysis else (1080 - char_h + 250))
        char_side: Dict[str, str] = {}
        for vc in st.ir.voice_clips:
            pos = getattr(vc, "character_position", "center")
            if pos in ("left", "right") and vc.character not in char_side:
                char_side[vc.character] = pos
        left_chars = [c for c in st.unique_chars if char_side.get(c) == "left"]
        right_chars = [c for c in st.unique_chars if char_side.get(c) == "right"]
        other_chars = [c for c in st.unique_chars if c not in left_chars and c not in right_chars]
        for oc in other_chars:
            if len(left_chars) <= len(right_chars):
                left_chars.append(oc)
            else:
                right_chars.append(oc)

        x_offsets: Dict[str, int] = {}
        if st.is_vertical:
            x_offsets = {c: 24 for c in st.unique_chars}
        elif is_deep_analysis:
            for ch_l in left_chars:
                x_offsets[ch_l] = 40
            for ch_r in right_chars:
                x_offsets[ch_r] = 1520
        else:
            for ch_l in left_chars:
                x_offsets[ch_l] = 80
            for ch_r in right_chars:
                x_offsets[ch_r] = 1180

        for c_idx, char in enumerate(st.unique_chars):
            faces_dir = Path("assets/faces") / char
            if not faces_dir.exists():
                faces_dir = Path("assets/faces")
            sprite_map: Dict[Tuple[str, bool], Path] = {}
            char_w: Optional[int] = None
            for emo in ("neutral", "happy", "angry", "sad", "surprised"):
                po, pc = faces_dir / f"{emo}_open.png", faces_dir / f"{emo}_closed.png"
                if not po.exists():
                    po, pc = faces_dir / "neutral_open.png", faces_dir / "neutral_closed.png"
                if not po.exists():
                    po, pc = Path("assets/faces/neutral_open.png"), Path("assets/faces/neutral_closed.png")
                if po.exists() and pc.exists():
                    for is_op, src_p in ((True, po), (False, pc)):
                        out_sp = st.tmp_dir / f"char_{c_idx}_{emo}_{'open' if is_op else 'closed'}.png"
                        out_nod = st.tmp_dir / f"char_{c_idx}_{emo}_{'open' if is_op else 'closed'}_nod.png"
                        out_pop = st.tmp_dir / f"char_{c_idx}_{emo}_{'open' if is_op else 'closed'}_pop.png"
                        out_dim = st.tmp_dir / f"char_{c_idx}_{emo}_{'open' if is_op else 'closed'}_dim.png"
                        with Image.open(src_p) as sim:
                            nw = char_w if char_w is not None else max(1, int(round(sim.size[0] * (char_h / float(sim.size[1])))))
                            char_w = nw
                            resized_sp = sim.convert("RGBA").resize((nw, char_h), Image.Resampling.LANCZOS)
                            pad_base = Image.new("RGBA", (nw, char_h + 16), (0, 0, 0, 0))
                            pad_base.alpha_composite(resized_sp, dest=(0, 16))
                            pad_base.save(out_sp, "PNG")
                            pad_nod = Image.new("RGBA", (nw, char_h + 16), (0, 0, 0, 0))
                            pad_nod.alpha_composite(resized_sp, dest=(0, 2))
                            pad_nod.save(out_nod, "PNG")
                            pw, ph = max(1, int(round(nw * 1.07))), max(1, int(round(char_h * 1.07)))
                            popped_sp = resized_sp.resize((pw, ph), Image.Resampling.LANCZOS)
                            pad_pop = Image.new("RGBA", (nw, char_h + 16), (0, 0, 0, 0))
                            _safe_alpha_composite(pad_pop, popped_sp, (nw - pw) // 2, 4)
                            pad_pop.save(out_pop, "PNG")
                            dim_character_sprite(pad_base, 0.72).save(out_dim, "PNG")
                        sprite_map[(emo, is_op)] = out_sp
                        sprite_map[(f"{emo}_nod", is_op)] = out_nod
                        sprite_map[(f"{emo}_pop", is_op)] = out_pop
                        sprite_map[(f"{emo}_dim", is_op)] = out_dim
            if not sprite_map or char_w is None:
                continue

            blank_p = st.tmp_dir / f"char_{c_idx}_blank.png"
            Image.new("RGBA", (char_w, char_h + 16), (0, 0, 0, 0)).save(blank_p, "PNG")

            pts = {0.0, st.total_duration}
            for s, e, em, mo, spk in st.talk_times:
                pts.update((max(0.0, min(st.total_duration, s)), max(0.0, min(st.total_duration, e))))
                if len(st.unique_chars) > 2 and c_idx >= 2 and spk in st.unique_chars[2:]:
                    pts.update((max(0.0, min(st.total_duration, s - 2.0)), max(0.0, min(st.total_duration, e + 8.0))))
                if not st.is_vertical and e - s > 0.20:
                    hop_dt = 0.26 if (mo == "jump" or em in ("surprised", "angry", "scared", "crying", "excited")) else 0.16
                    pts.add(max(0.0, min(st.total_duration, s + hop_dt)))
            blink_t = 2.4 + c_idx * 0.7
            while blink_t + 0.13 < st.total_duration:
                pts.update((blink_t, blink_t + 0.13))
                blink_t += 3.6
            for s, e in st.char_open_intervals.get(char, []):
                pts.update((max(0.0, min(st.total_duration, s)), max(0.0, min(st.total_duration, e))))
            for s, e in st.hook_hide_ranges + st.broll_ranges:
                pts.update((max(0.0, min(st.total_duration, s)), max(0.0, min(st.total_duration, e))))
            if len(st.unique_chars) > 2:
                for gs, ge, _, _, gspk in st.talk_times:
                    if gspk in st.unique_chars[2:]:
                        pts.update((max(0.0, min(st.total_duration, gs - 1.5)), max(0.0, min(st.total_duration, ge + 2.5))))
            merged = _merge_timestamps(pts)
            if merged[-1] < st.total_duration:
                merged[-1] = st.total_duration

            c_txt = st.tmp_dir / f"char_{c_idx}.txt"
            lines = ["ffconcat version 1.0"]
            last_f = blank_p
            for i in range(len(merged) - 1):
                dur = merged[i + 1] - merged[i]
                if dur <= 0.001:
                    continue
                t_mid = (merged[i] + merged[i + 1]) * 0.5
                sp_f = self._pick_char_sprite(st, char, c_idx, t_mid, sprite_map, blank_p, char_side)
                lines.extend((f"file '{_ff_escape_concat(sp_f)}'", f"duration {dur:.4f}"))
                last_f = sp_f
            lines.append(f"file '{_ff_escape_concat(last_f)}'")
            c_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
            x_off = max(0, (1080 - char_w) // 2) if st.is_vertical else x_offsets.get(char, 24)
            st.char_concat_streams.append((c_txt, x_off, y_pos))

    def _pick_char_sprite(
        self,
        st: _FFState,
        char: str,
        c_idx: int,
        t_mid: float,
        sprite_map: Dict[Tuple[str, bool], Path],
        blank_p: Path,
        char_side: Optional[Dict[str, str]] = None,
    ) -> Path:
        if st.is_vertical:
            active = st.unique_chars[0] if st.unique_chars else ""
            for s, e, _, _, spk in st.talk_times:
                if s <= t_mid:
                    active = spk
                if s <= t_mid <= e:
                    active = spk
                    break
            if any(hs <= t_mid < he for hs, he in st.hook_hide_ranges) or active != char:
                return blank_p
        elif any(hs <= t_mid < he for hs, he in st.hook_hide_ranges):
            return blank_p
        elif len(st.unique_chars) > 2:
            # Max 2 characters on screen: guest swaps cleanly on turn boundaries (never mid-cut via timers)
            cur_spk = next((spk for s, e, _, _, spk in st.talk_times if s <= t_mid <= e), None)
            last_left = st.unique_chars[0]
            for s, e, _, _, spk in st.talk_times:
                if s <= t_mid and (char_side or {}).get(spk, "left") == "left":
                    last_left = spk
            if cur_spk in st.unique_chars[2:]:
                active_guest = cur_spk
            elif (char_side or {}).get(last_left, "left") == "left" and last_left in st.unique_chars[2:]:
                active_guest = last_left
            else:
                active_guest = None
            if c_idx >= 2:
                if active_guest != char:
                    return blank_p
            elif active_guest is not None and (char_side or {}).get(char, "left") == (char_side or {}).get(active_guest, "left"):
                if cur_spk != char:
                    return blank_p

        emo = "neutral"
        is_nod = False
        is_pop = False
        active_spk: Optional[str] = None
        for s, e, em, mo, spk in st.talk_times:
            if s <= t_mid <= e:
                active_spk = spk
                if spk == char:
                    emo = str(em)
                    if not st.is_vertical:
                        is_high_emo = mo == "jump" or emo in ("surprised", "angry", "scared", "crying", "excited")
                        hop_dt = 0.26 if is_high_emo else 0.16
                        if (t_mid - s) < hop_dt:
                            if is_high_emo:
                                is_pop = True
                            else:
                                is_nod = True
                break
        if (emo, False) not in sprite_map:
            emo = "neutral"
        blink_phase = (t_mid - (2.4 + c_idx * 0.7)) % 3.6
        is_blinking = t_mid >= (2.4 + c_idx * 0.7) and blink_phase < 0.13
        is_op = False if is_blinking else any(os_t <= t_mid < oe_t for os_t, oe_t in st.char_open_intervals.get(char, []))
        if is_pop and (f"{emo}_pop", is_op) in sprite_map:
            return sprite_map[(f"{emo}_pop", is_op)]
        if is_nod and (f"{emo}_nod", is_op) in sprite_map:
            return sprite_map[(f"{emo}_nod", is_op)]
        if not st.is_vertical and active_spk is not None and active_spk != char and (f"{emo}_dim", is_op) in sprite_map:
            return sprite_map[(f"{emo}_dim", is_op)]
        return sprite_map.get((emo, is_op), blank_p)

    def _collect_audio_stage(self, st: _FFState) -> None:
        for gc in st.ir.global_clips:
            t_item = gc.template_item or {}
            fp = gc.file_path or t_item.get("FilePath")
            if fp and Path(fp).exists() and (gc.item_type == "AudioItem" or "Volume" in t_item):
                st.audio_events.append((Path(fp), 0.0, st.total_duration, DEFAULT_BGM_DUCKING_VOLUME / 100.0, True))
        for ac in st.ir.dynamic_audio_clips:
            if not ac.audio_path or not Path(ac.audio_path).exists():
                continue
            aud_p = Path(ac.audio_path)
            s_t = st.frame_to_time.get(ac.start_frame, ac.start_frame / float(st.fps))
            e_t = st.frame_to_time.get(ac.start_frame + ac.length, (ac.start_frame + ac.length) / float(st.fps)) if ac.length > 0 else st.total_duration
            is_bgm = (
                ac.length == -1
                or aud_p.parent.name.lower() == "bgm"
                or aud_p.suffix.lower() in (".mp3", ".m4a", ".ogg")
            )
            if is_bgm:
                dur = max(0.0, st.total_duration - s_t) if ac.length == -1 else max(0.1, e_t - s_t)
                duck = (DEFAULT_BGM_DUCKING_VOLUME / 100.0) if st.talk_times else 1.0
                vol = ac.volume * duck if ac.volume > 0.5 else ac.volume
                st.audio_events.append((aud_p, s_t, dur, vol, True))
            else:
                dur = min(ac.length / float(st.fps), max(0.1, _probe_wav_duration(aud_p) or (ac.length / float(st.fps))))
                if dur > 0:
                    st.audio_events.append((aud_p, s_t, dur, ac.volume, False))
        last_bgm_i = max((i for i, ev in enumerate(st.audio_events) if ev[4]), default=None)
        if last_bgm_i is not None:
            ap, s_t, dur, vol, is_bgm = st.audio_events[last_bgm_i]
            if s_t + dur < st.total_duration:
                st.audio_events[last_bgm_i] = (ap, s_t, max(0.1, st.total_duration - s_t), vol, is_bgm)

    def _premix_audio_chunks(
        self, st: _FFState, ffmpeg_exe: str, chunk_size: int = 75
    ) -> List[Tuple[Path, float, float, float, bool]]:
        """Pre-mix large audio event lists into WAV chunks to avoid Windows CreateProcess WinError 206."""
        if len(st.audio_events) <= chunk_size:
            return st.audio_events

        chunk_events: List[Tuple[Path, float, float, float, bool]] = []
        for c_idx in range(0, len(st.audio_events), chunk_size):
            batch = st.audio_events[c_idx : c_idx + chunk_size]
            c_cmd: List[str] = [ffmpeg_exe, "-y"]
            fc_lines: List[str] = []
            a_labels: List[str] = []
            for i, (ap, s_t, dur, vol, is_bgm) in enumerate(batch):
                if is_bgm:
                    c_cmd.extend(["-stream_loop", "-1", "-i", str(ap)])
                else:
                    c_cmd.extend(["-i", str(ap)])
                parts = [f"atrim=0:{dur:.3f}", "asetpts=PTS-STARTPTS", f"volume={vol:.4f}"]
                if is_bgm and not st.is_vertical and dur > 3.5:
                    parts.extend(["afade=t=in:st=0:d=1.5", f"afade=t=out:st={dur - 1.5:.3f}:d=1.5"])
                elif is_bgm and not st.is_vertical and dur > 2.2:
                    parts.append(f"afade=t=out:st={dur - 1.5:.3f}:d=1.5")
                if s_t > 0.001:
                    ms = int(round(s_t * 1000.0))
                    parts.append(f"adelay={ms}|{ms}")
                parts.append("aformat=sample_rates=48000:channel_layouts=stereo")
                fc_lines.append(f"[{i}:a]" + ",".join(parts) + f"[a{i}]")
                a_labels.append(f"[a{i}]")
            fc_lines.append("".join(a_labels) + f"amix=inputs={len(a_labels)}:duration=longest:normalize=0[aout]")
            fc_p = st.tmp_dir / f"audio_chunk_{c_idx}.txt"
            fc_p.write_text(";\n".join(fc_lines), encoding="utf-8")
            chunk_wav = st.tmp_dir / f"audio_chunk_{c_idx}.flac"
            c_cmd.extend(["-filter_complex_script", str(fc_p), "-map", "[aout]", "-c:a", "flac", "-ar", "48000", "-ac", "2", str(chunk_wav)])
            proc = subprocess.run(c_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            if proc.returncode != 0:
                raise RuntimeError(f"FFmpeg audio premix chunk {c_idx} failed ({proc.returncode}): {proc.stderr[-500:]}")
            chunk_events.append((chunk_wav, 0.0, st.total_duration, 1.0, False))
        if len(chunk_events) > 1:
            master_wav = st.tmp_dir / "audio_master.flac"
            m_cmd = [ffmpeg_exe, "-y", *[x for cw, *_ in chunk_events for x in ("-i", str(cw))]]
            m_lbl = "".join(f"[{i}:a]" for i in range(len(chunk_events)))
            m_p = st.tmp_dir / "audio_master.txt"
            m_p.write_text(f"{m_lbl}amix=inputs={len(chunk_events)}:duration=longest:normalize=0[aout]", encoding="utf-8")
            m_cmd.extend(["-filter_complex_script", str(m_p), "-map", "[aout]", "-c:a", "flac", "-ar", "48000", "-ac", "2", str(master_wav)])
            proc = subprocess.run(m_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            if proc.returncode != 0:
                raise RuntimeError(f"FFmpeg audio master mix failed ({proc.returncode}): {proc.stderr[-500:]}")
            for cw, *_ in chunk_events:
                cw.unlink(missing_ok=True)
            return [(master_wav, 0.0, st.total_duration, 1.0, False)]
        return chunk_events

    def _run_ffmpeg(self, st: _FFState, out_p: Path, ffmpeg_exe: str, codec: str, codec_args: List[str]) -> None:
        assert st.scene_concat is not None
        effective_audio = self._premix_audio_chunks(st, ffmpeg_exe)
        if st.total_duration > 300.0 and len(effective_audio) == 1:
            from veraxi_ymmp.exporters.ffmpeg_chunked import render_chunked_video
            render_chunked_video(st, out_p, ffmpeg_exe, codec, codec_args, effective_audio[0][0])
            return
        cmd: List[str] = [ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", str(st.scene_concat)]
        next_idx = 1
        char_inputs: List[Tuple[int, int, int]] = []
        for c_txt, cx, cy in st.char_concat_streams:
            cmd.extend(["-f", "concat", "-safe", "0", "-i", str(c_txt)])
            char_inputs.append((next_idx, cx, cy))
            next_idx += 1
        audio_inputs: List[Tuple[int, float, float, float, bool]] = []
        for ap, s_t, dur, vol, is_bgm in effective_audio:
            cmd.extend(["-stream_loop", "-1", "-i", str(ap)] if is_bgm else ["-i", str(ap)])
            audio_inputs.append((next_idx, s_t, dur, vol, is_bgm))
            next_idx += 1
        fc_lines: List[str] = [f"[0:v]fps={st.out_fps},format=rgba[v0]"]
        cur_v = "v0"
        for step, (idx, cx, cy) in enumerate(char_inputs, start=1):
            nxt = f"v{step}"
            fc_lines.extend([f"[{idx}:v]fps={st.out_fps},format=rgba[ch{step}]", f"[{cur_v}][ch{step}]overlay={cx}:{cy}:eof_action=pass:shortest=0[{nxt}]"])
            cur_v = nxt
        if st.is_vertical:
            fc_lines.append(f"[{cur_v}]format=yuv420p[vout]")
        else:
            fc_lines.append(f"[{cur_v}]fade=t=out:st={max(0.0, st.total_duration - 0.6):.3f}:d=0.6,format=yuv420p[vout]")

        a_labels: List[str] = []
        for i, (idx, s_t, dur, vol, is_bgm) in enumerate(audio_inputs):
            parts = [f"atrim=0:{dur:.3f}", "asetpts=PTS-STARTPTS", f"volume={vol:.4f}"]
            if is_bgm and not st.is_vertical and dur > 3.5:
                parts.extend(["afade=t=in:st=0:d=1.5", f"afade=t=out:st={dur - 1.5:.3f}:d=1.5"])
            elif is_bgm and not st.is_vertical and dur > 2.2:
                parts.append(f"afade=t=out:st={dur - 1.5:.3f}:d=1.5")
            if s_t > 0.001:
                ms = int(round(s_t * 1000.0))
                parts.append(f"adelay={ms}|{ms}")
            fc_lines.append(f"[{idx}:a]" + ",".join(parts) + f"[a{i}]")
            a_labels.append(f"[a{i}]")
        if a_labels:
            fc_lines.append("".join(a_labels) + f"amix=inputs={len(a_labels)}:duration=longest:normalize=0[aout]")
        fc_script = st.tmp_dir / "filter_complex.txt"
        fc_script.write_text(";\n".join(fc_lines), encoding="utf-8")
        cmd.extend(["-filter_complex_threads", "1", "-filter_complex_script", str(fc_script), "-map", "[vout]"])
        if a_labels:
            cmd.extend(["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"])
        cmd.extend(["-threads", "1", "-c:v", codec, *codec_args, "-r", str(st.out_fps), "-t", f"{st.total_duration:.3f}", str(out_p)])

        t0 = _time.time()
        render_timeout = max(180, int(st.total_duration * 2.0))
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=render_timeout)
        logger.info(f"FFmpegRenderer finished in {_time.time() - t0:.2f}s (rc={proc.returncode})")
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpegRenderer exited with {proc.returncode}: {proc.stderr[-600:]}")

    def export(self, ir: TimelineIR, output_path: Path, options: Optional[Dict[str, Any]] = None) -> ExportResult:
        self.ir = ir
        opts = options or {}
        if "fast_qa_duration" in opts:
            self.fast_qa_duration = opts["fast_qa_duration"]
        normalize_loudness = bool(opts.get("normalize_loudness", False))

        if not self._can_render_natively():
            from veraxi_ymmp.exporters.moviepy_renderer import MoviePyRenderer

            return MoviePyRenderer(ir, fast_qa_duration=self.fast_qa_duration).export(ir, output_path, options=opts)

        fps = int(ir.fps or 30)
        is_vertical = self._is_vertical_ir(ir)
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_exe = _get_ffmpeg_exe()
        codec, codec_args = _detect_h264_encoder(ffmpeg_exe)

        with tempfile.TemporaryDirectory(prefix="veraxi_ffmpeg_") as tmp_str:
            st = _FFState(
                ir=ir,
                tmp_dir=Path(tmp_str),
                fps=fps,
                out_fps=int(opts.get("out_fps") or min(30, fps)),
                is_vertical=is_vertical,
                target_w=1080 if is_vertical else 1920,
                target_h=1920 if is_vertical else 1080,
            )
            self._collect_voice_stage(st)
            self._collect_broll_stage(st)
            self._build_scene_concat(st)
            self._build_char_concats(st)
            self._collect_audio_stage(st)
            self._run_ffmpeg(st, out_p, ffmpeg_exe, codec, codec_args)

        if normalize_loudness:
            try:
                from veraxi_ymmp.audio.audio_normalizer import normalize_video_audio

                norm_out = out_p.parent / f"{out_p.stem}_normalized{out_p.suffix}"
                normalize_video_audio(out_p, norm_out, target_i=-14.0)
                if norm_out.exists():
                    norm_out.replace(out_p)
            except Exception as e:
                logger.warning(f"Audio loudness normalization failed for {out_p}: {e}")

        return ExportResult(
            target_format="mp4",
            output_path=out_p,
            artifacts=[out_p],
            metadata={"fps": st.out_fps, "duration": st.total_duration, "renderer": "ffmpeg", "codec": codec, "normalize_loudness": normalize_loudness},
        )
