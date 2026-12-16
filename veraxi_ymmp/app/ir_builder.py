"""
IR Builder for Veraxi YMMP.

Constructs TimelineIR intermediate representation from script entries, handling:
- Audio synthesis and caching (via VOICEVOX or TTS backend)
- Japanese typography normalization and phonetic pronunciation (Hatsuon) conversion
- BGM and SFX clip parsing and timing
- Dynamic fallback character template cloning
- Consecutive B-roll image clip coalescing
- Assembly of VoiceClip, CharacterClip, GlobalClip, and DynamicImage/AudioClip objects
"""

from __future__ import annotations

import copy
import json
import wave
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple, Union, cast

from veraxi_ymmp.app.cache import TTSCache
from veraxi_ymmp.core.config import CompilerConfig
from veraxi_ymmp.core.constants import (
    DEFAULT_BGM_DUCKING_VOLUME,
    DEFAULT_PUNCHLINE_PAUSE_SEC,
    DEFAULT_SPEAKER_SPEED_MAP,
    DEFAULT_SPEECH_PADDING_SEC,
    KNOWN_CHARACTERS,
)
from veraxi_ymmp.audio.hatsuon import Hatsuon, HatsuonError
from veraxi_ymmp.core.ir import (
    CameraShotIR,
    CharacterClip,
    DynamicAudioClip,
    DynamicImageClip,
    DynamicVideoClip,
    GlobalClip,
    TimelineIR,
    VoiceClip,
)
from veraxi_ymmp.core.logging import logger
from veraxi_ymmp.audio.phonetics import normalize_tts_text, strip_phonetic_ruby
from veraxi_ymmp.core.script import DirectorScriptEntry, WriterScriptEntry
from veraxi_ymmp.audio.sfx import ensure_tactile_sfx_suite
from veraxi_ymmp.core.staging import (
    calculate_cut_padding,
    detect_sfx_for_cut,
    detect_slide_sfx,
    resolve_camera_shot,
    resolve_scene_background,
)
from veraxi_ymmp.core.template import get_timeline
from veraxi_ymmp.core.utils import normalize_japanese_typography
from veraxi_ymmp.core.utils import sanitize_filename

# Backwards compatibility aliases
_calculate_cut_padding = calculate_cut_padding
_resolve_camera_shot = resolve_camera_shot

try:
    from veraxi_ymmp.core.ports import TTSBackend
except ImportError:
    from veraxi_ymmp.audio.voicevox import TTSBackend

if TYPE_CHECKING:
    pass

ScriptEntry = Union[WriterScriptEntry, DirectorScriptEntry, Dict[str, Any]]


def _create_dynamic_image_clip(
    image_path: Path,
    start_frame: int,
    length: int,
    is_background: bool = False,
) -> DynamicImageClip:
    """Create a DynamicImageClip with backward-compatible support for is_background."""
    try:
        return DynamicImageClip(
            image_path=image_path,
            start_frame=start_frame,
            length=length,
            is_background=is_background,
        )
    except TypeError:
        clip = DynamicImageClip(
            image_path=image_path,
            start_frame=start_frame,
            length=length,
        )
        setattr(clip, "is_background", is_background)
        return clip


class TimelineIRBuilder:
    """
    Builder responsible for translating raw script entries into a structured TimelineIR.
    """

    def __init__(
        self,
        template_data: Dict[str, Any],
        character_templates: Dict[str, Any],
        face_templates: Optional[Dict[str, Any]] = None,
        config: Optional[CompilerConfig] = None,
        tts_backend: Optional[TTSBackend] = None,
        cache: Optional[TTSCache] = None,
        hatsuon_converter: Optional[Hatsuon] = None,
        warnings: Optional[List[str]] = None,
        errors: Optional[List[str]] = None,
    ) -> None:
        self.template_data = template_data
        self.character_templates = dict(character_templates)
        self.face_templates = face_templates or {}
        self.config = config or CompilerConfig()
        self.tts_backend = tts_backend
        self.cache = cache or TTSCache(
            enabled=self.config.use_cache, cache_dir=self.config.cache_dir
        )
        self.hatsuon = hatsuon_converter or Hatsuon()
        self.warnings = warnings if warnings is not None else []
        self.errors = errors if errors is not None else []

    def get_fps(self) -> int:
        """Returns the frame rate from the template or configuration."""
        return cast(
            int, get_timeline(self.template_data).get("VideoInfo", {}).get("FPS", self.config.fps)
        )

    def convert_hatsuon(self, text: str) -> str:
        """Converts Japanese text into phonetic pronunciation string."""
        try:
            return self.hatsuon.convert(text)
        except HatsuonError as e:
            msg = f"Hatsuon conversion failed: {e}. Using original text."
            logger.warning(msg)
            self.warnings.append(msg)
            return text

    def calculate_placeholder_length(self, text: str) -> int:
        """Calculates placeholder duration in frames based on text length."""
        return max(self.config.min_length_frames, len(text) * self.config.frames_per_char)

    def synthesize_audio(
        self,
        idx: int,
        char_name: str,
        text: str,
        audio_dir: Path,
    ) -> Tuple[int, Optional[Path], Optional[Dict[str, Any]]]:
        """Synthesizes or retrieves cached audio for a script entry."""
        speaker_id = self.config.speaker_map.get(char_name, self.config.default_speaker_id)
        safe_char_name = sanitize_filename(char_name)
        out_path = audio_dir / f"{idx:03d}_{safe_char_name}.wav"
        query_path = audio_dir / f"{idx:03d}_{safe_char_name}.query.json"

        audio_query = None
        if query_path.exists():
            try:
                with open(query_path, "r", encoding="utf-8") as qf:
                    audio_query = json.load(qf)
            except Exception as exc:
                logger.debug(f"Failed to read cached audio query from {query_path}: {exc}")

        tts_text = normalize_tts_text(text, project_dir=audio_dir.parent)
        meta_path = audio_dir / f"{idx:03d}_{safe_char_name}.meta.json"
        is_cache_valid = False
        should_gain_stage = getattr(self.config, "gain_stage_speech", True)
        target_lufs = getattr(self.config, "target_speech_lufs", -16.0)
        target_tp = getattr(self.config, "target_speech_tp", -1.5)
        sample_rate = getattr(self.config, "audio_sample_rate", 48000)

        if out_path.exists() and meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as mf:
                    meta = json.load(mf)
                if meta.get("tts_text") == tts_text and meta.get("speaker_id") == speaker_id:
                    if not should_gain_stage or meta.get("gain_staged"):
                        is_cache_valid = True
            except Exception as exc:
                logger.debug(f"Failed to read audio meta from {meta_path}: {exc}")
                is_cache_valid = False

        if is_cache_valid:
            if (
                audio_query is None
                and self.tts_backend is not None
                and hasattr(self.tts_backend, "get_audio_query")
            ):
                try:
                    audio_query = self.tts_backend.get_audio_query(tts_text, speaker_id)
                    with open(query_path, "w", encoding="utf-8") as qf:
                        json.dump(audio_query, qf, ensure_ascii=False, indent=2)
                except Exception as exc:
                    logger.debug(f"Failed to fetch or write audio query for {out_path}: {exc}")
            try:
                with wave.open(str(out_path), "rb") as wav:
                    actual_duration = wav.getnframes() / float(wav.getframerate())
                    return int(actual_duration * self.get_fps()), out_path, audio_query
            except Exception as exc:
                logger.debug(f"Failed to read WAV duration from {out_path}: {exc}")
                return int(3.0 * self.get_fps()), out_path, audio_query

        cached = self.cache.get(tts_text, speaker_id)
        if cached:
            wav_bytes, duration = cached
            if (
                audio_query is None
                and self.tts_backend is not None
                and hasattr(self.tts_backend, "get_audio_query")
            ):
                try:
                    audio_query = self.tts_backend.get_audio_query(tts_text, speaker_id)
                except Exception as exc:
                    logger.debug(f"Failed to fetch audio query for cached entry {idx}: {exc}")
        else:
            if self.tts_backend is None:
                raise RuntimeError("TTS Backend not initialized")
            speed_scale = getattr(self.config, "speaker_speed_map", {}).get(
                char_name, DEFAULT_SPEAKER_SPEED_MAP.get(char_name, 1.0)
            )
            try:
                wav_bytes, duration, audio_query = self.tts_backend.synthesize(
                    tts_text, speaker_id, speed_scale=speed_scale
                )
            except TypeError:
                wav_bytes, duration, audio_query = self.tts_backend.synthesize(
                    tts_text, speaker_id
                )
            except Exception as e:
                raise RuntimeError(f"Synthesis failed for '{char_name}' on line '{text}': {e}")

        audio_dir.mkdir(parents=True, exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(wav_bytes)

        gain_staged = False
        if should_gain_stage:
            try:
                from veraxi_ymmp.audio.audio_normalizer import gain_stage_audio_file
                gain_stage_audio_file(
                    out_path,
                    target_i=target_lufs,
                    target_tp=target_tp,
                    sample_rate=sample_rate,
                )
                gain_staged = True
            except Exception as exc:
                logger.debug(f"Upstream gain staging skipped for {out_path}: {exc}")

        try:
            with wave.open(str(out_path), "rb") as wav:
                duration = wav.getnframes() / float(wav.getframerate())
        except Exception as exc:
            logger.debug(f"Failed to read WAV duration from {out_path}: {exc}")

        try:
            with open(meta_path, "w", encoding="utf-8") as mf:
                json.dump(
                    {
                        "text": text,
                        "tts_text": tts_text,
                        "speaker_id": speaker_id,
                        "gain_staged": gain_staged,
                        "target_lufs": target_lufs,
                    },
                    mf,
                    ensure_ascii=False,
                    indent=2,
                )
        except Exception as exc:
            logger.debug(f"Failed to write audio meta to {meta_path}: {exc}")

        if audio_query:
            try:
                with open(query_path, "w", encoding="utf-8") as qf:
                    json.dump(audio_query, qf, ensure_ascii=False, indent=2)
            except Exception as exc:
                logger.debug(f"Failed to save audio query to {query_path}: {exc}")

        length = int(duration * self.get_fps())
        return length, out_path, audio_query

    def build_ir(
        self,
        script: List[ScriptEntry],
        audio_dir: Path,
    ) -> Tuple[TimelineIR, List[Path]]:
        """
        Builds the complete TimelineIR and returns the IR along with generated audio files.
        """
        fps = self.get_fps()
        current_frame = 0
        audio_files: List[Path] = []
        voice_clips: List[VoiceClip] = []
        camera_shots: List[CameraShotIR] = []
        character_positions: Dict[str, str] = {}
        dynamic_image_clips: List[DynamicImageClip] = []
        dynamic_video_clips: List[DynamicVideoClip] = []
        dynamic_audio_clips: List[DynamicAudioClip] = []
        clips_index: Optional[Dict[str, Dict[str, Any]]] = None
        active_bg: Optional[DynamicImageClip] = None
        active_bg_resolved: Optional[Path] = None
        explicit_bg_set: bool = False
        active_bgm: Optional[DynamicAudioClip] = None
        current_bgm_name: Optional[str] = None
        prev_entry: Optional[Dict[str, Any]] = None

        sfx_suite: Dict[str, Path] = {}
        try:
            sfx_suite = ensure_tactile_sfx_suite()
        except Exception as exc:
            logger.debug(f"Failed to load tactile SFX suite: {exc}")

        for idx, line in enumerate(script):
            entry_dict: Dict[str, Any] = cast(Dict[str, Any], line)
            if entry_dict.get("type") == "bgm":
                raw_p = Path(str(entry_dict.get("path") or entry_dict.get("bgm", "")))
                if raw_p.exists():
                    path = raw_p.resolve()
                elif (Path.cwd() / raw_p).exists():
                    path = (Path.cwd() / raw_p).resolve()
                elif (audio_dir.parent / raw_p).exists():
                    path = (audio_dir.parent / raw_p).resolve()
                elif (audio_dir.parent.parent.parent / raw_p).exists():
                    path = (audio_dir.parent.parent.parent / raw_p).resolve()
                else:
                    path = raw_p.resolve()
                default_bgm_vol = getattr(self.config, "bgm_volume", DEFAULT_BGM_DUCKING_VOLUME)
                vol = float(entry_dict.get("volume", default_bgm_vol)) / 100.0
                dynamic_audio_clips.append(
                    DynamicAudioClip(audio_path=path, start_frame=0, length=-1, volume=vol)
                )
                continue

            char_name = str(entry_dict.get("character", ""))

            emo = entry_dict.get("emotion")
            if emo and emo != "neutral":
                char_faces = self.face_templates.get(char_name, {})
                if emo not in char_faces:
                    msg = (
                        f"Emotion '{emo}' for character '{char_name}' "
                        f"on entry {idx} is preserved but unsupported in generated YMMP."
                    )
                    self.warnings.append(msg)

            motion = entry_dict.get("motion")
            if motion and motion != "none":
                msg = f"Motion '{motion}' on entry {idx} is preserved but unsupported in generated YMMP."
                self.warnings.append(msg)

            text = str(entry_dict.get("text", ""))
            length = self.calculate_placeholder_length(text)

            bgm_name = entry_dict.get("bgm")
            if bgm_name in ("none", "stop") and active_bgm is not None:
                active_bgm.length = max(1, current_frame - active_bgm.start_frame)
                active_bgm = None
                current_bgm_name = None
            elif bgm_name and bgm_name not in ("none", "stop", ""):
                bgm_str = str(bgm_name)
                if bgm_str == current_bgm_name and active_bgm is not None:
                    pass
                else:
                    current_bgm_name = bgm_str
                    bgm_path = Path(bgm_str)
                    if not bgm_path.exists():
                        for cand_dir in (Path("assets/bgm"), audio_dir.parent, Path.cwd() / "assets/bgm"):
                            if (cand_dir / bgm_str).exists():
                                bgm_path = cand_dir / bgm_str
                                break
                    if bgm_path.exists():
                        if active_bgm is not None:
                            active_bgm.length = max(1, current_frame - active_bgm.start_frame)
                        bgm_vol = entry_dict.get("bgm_volume")
                        vol = (
                            float(bgm_vol) / 100.0
                            if bgm_vol is not None
                            else getattr(self.config, "bgm_volume", DEFAULT_BGM_DUCKING_VOLUME) / 100.0
                        )
                        active_bgm = DynamicAudioClip(
                            audio_path=bgm_path,
                            start_frame=current_frame,
                            length=-1,  # Closed when next bgm cue or end-of-video is reached
                            volume=vol,
                        )
                        dynamic_audio_clips.append(active_bgm)
                    else:
                        msg = f"BGM not found: {bgm_name}"
                        logger.warning(msg)
                        self.warnings.append(msg)

            sfx_val = entry_dict.get("sfx")
            if sfx_val is not None and sfx_val != "none" and sfx_val != "":
                sfx_path = Path(str(sfx_val))
                if not sfx_path.exists() and (audio_dir.parent / sfx_path).exists():
                    sfx_path = audio_dir.parent / sfx_path
                if sfx_path.exists():
                    sfx_frames = 30
                    try:
                        with wave.open(str(sfx_path), "rb") as wav:
                            fr = wav.getframerate()
                            if fr > 0:
                                sfx_frames = max(1, int(round((wav.getnframes() / float(fr)) * fps)))
                    except Exception as exc:
                        logger.debug(f"Could not read SFX WAV duration from {sfx_path}: {exc}")
                    dynamic_audio_clips.append(
                        DynamicAudioClip(
                            audio_path=sfx_path,
                            start_frame=current_frame,
                            length=sfx_frames,
                        )
                    )
                else:
                    msg = f"SFX not found: {sfx_val}"
                    logger.warning(msg)
                    self.warnings.append(msg)

            raw_text = str(entry_dict.get("text", ""))
            text = normalize_japanese_typography(strip_phonetic_ruby(raw_text))
            explicit_tts = (
                entry_dict.get("tts_text")
                or entry_dict.get("pronunciation")
                or entry_dict.get("reading")
            )
            tts_source = (
                normalize_japanese_typography(str(explicit_tts))
                if explicit_tts
                else normalize_japanese_typography(raw_text)
            )
            if not char_name:
                continue

            character_positions.setdefault(
                char_name, str(entry_dict.get("character_position", "center"))
            )

            if char_name not in self.character_templates:
                # Dynamic fallback: clone the first available character template for known characters
                if char_name in self.config.speaker_map or char_name in KNOWN_CHARACTERS:
                    if not self.character_templates:
                        raise ValueError(
                            f"No character templates available to clone for: {char_name}"
                        )
                    base_char = list(self.character_templates.keys())[0]
                    self.character_templates[char_name] = copy.deepcopy(
                        self.character_templates[base_char]
                    )
                    for k, v in self.character_templates[char_name].items():
                        if v and isinstance(v, dict) and "CharacterName" in v:
                            v["CharacterName"] = char_name
                    logger.info(f"Dynamically cloned template for {char_name} from {base_char}")
                else:
                    raise ValueError(f"No character template found for character: {char_name}")

            if self.character_templates[char_name]["voice"] is None:
                raise ValueError(f"No voice template found for character: {char_name}")

            audio_path = None
            audio_query = None
            actual_duration = 0.0

            if self.config.use_tts and self.tts_backend:
                if not self.tts_backend.is_available():
                    raise RuntimeError("TTS Backend not reachable")
                raw_len, audio_path, audio_query = self.synthesize_audio(
                    idx, char_name, tts_source, audio_dir
                )
                actual_duration = raw_len / float(fps)
            else:
                # Check for existing audio file in audio_dir to get accurate length and query
                audio_filename = f"{idx:03d}_{sanitize_filename(char_name)}.wav"
                query_filename = f"{idx:03d}_{sanitize_filename(char_name)}.query.json"
                candidate_audio = audio_dir / audio_filename
                candidate_query = audio_dir / query_filename

                if candidate_query.exists():
                    try:
                        with open(candidate_query, "r", encoding="utf-8") as qf:
                            audio_query = json.load(qf)
                    except Exception as e:
                        logger.warning(f"Failed to read query json for {audio_filename}: {e}")

                if candidate_audio.exists():
                    audio_path = candidate_audio
                    try:
                        with wave.open(str(audio_path), "rb") as wav:
                            frames = wav.getnframes()
                            rate = wav.getframerate()
                            actual_duration = frames / float(rate)
                    except Exception as e:
                        logger.warning(f"Could not read wav length for {audio_filename}: {e}")

            next_entry: Optional[Dict[str, Any]] = (
                cast(Dict[str, Any], script[idx + 1]) if idx + 1 < len(script) else None
            )
            padding_sec = _calculate_cut_padding(
                entry_dict,
                prev_entry,
                getattr(self.config, "inter_cut_padding_sec", DEFAULT_SPEECH_PADDING_SEC),
                getattr(self.config, "punchline_pause_sec", DEFAULT_PUNCHLINE_PAUSE_SEC),
                next_entry=next_entry,
            )

            if audio_path and audio_path.exists():
                if audio_path not in audio_files:
                    audio_files.append(audio_path)
                raw_frames = int((actual_duration + padding_sec) * fps)
                if padding_sec <= 0.0:
                    length = max(1, raw_frames)
                else:
                    length = max(self.config.min_length_frames, raw_frames)
            else:
                length = self.calculate_placeholder_length(text)

            hatsuon = self.convert_hatsuon(
                normalize_tts_text(tts_source, project_dir=audio_dir.parent)
            )

            npc_raw = entry_dict.get("npc_image")
            resolved_npc: Optional[str] = None
            if npc_raw:
                npc_str = str(npc_raw)
                for cand in (
                    Path(npc_str),
                    audio_dir.parent / npc_str,
                    Path("assets") / npc_str,
                    Path("assets/irasutoya") / npc_str,
                    Path("assets/props") / npc_str,
                ):
                    if cand.exists():
                        resolved_npc = str(cand.resolve())
                        break
                if resolved_npc is None:
                    resolved_npc = npc_str

            voice_clips.append(
                VoiceClip(
                    start_frame=current_frame,
                    length=length,
                    character=char_name,
                    text=text,
                    emotion=str(entry_dict.get("emotion", "neutral")),
                    motion=str(entry_dict.get("motion", "none")),
                    audio_path=audio_path,
                    hatsuon=hatsuon,
                    subtitle_position=str(entry_dict.get("subtitle_position", "bottom_center")),
                    subtitle_style=str(entry_dict.get("subtitle_style", "outlined")),
                    audio_query=audio_query,
                    chapter=(
                        str(entry_dict["chapter"]).strip()
                        if entry_dict.get("chapter")
                        else (str(entry_dict["scene_tag"]).strip() if entry_dict.get("scene_tag") else None)
                    ),
                    character_position=str(entry_dict.get("character_position", "center")),
                    sfx=str(sfx_val) if sfx_val else None,
                    npc_image=resolved_npc,
                )
            )

            has_slide = bool(
                entry_dict.get("image")
                and not any(k in str(entry_dict.get("image")).lower() for k in ("bg", "room", "classroom"))
            )
            camera_shot = _resolve_camera_shot(
                entry=entry_dict,
                cut_idx=len(voice_clips) - 1,
                start_frame=current_frame,
                length=length,
                has_slide=has_slide,
            )
            camera_shots.append(camera_shot)

            _vinfo = get_timeline(self.template_data).get("VideoInfo", {})
            _is_vertical_tl = _vinfo.get("Height", 1080) > _vinfo.get("Width", 1920)
            has_tactile_sfx = getattr(self.config, "enable_tactile_sfx", False) and not _is_vertical_tl
            if has_tactile_sfx:
                dynamic_audio_clips.extend(
                    detect_sfx_for_cut(
                        entry=entry_dict,
                        camera_shot=camera_shot,
                        sfx_suite=sfx_suite,
                        current_frame=current_frame,
                        fps=fps,
                    )
                )

            def add_image_clip(img_name: str) -> None:
                img_path = Path("artifacts/.user_uploaded") / img_name
                if not img_path.exists():
                    img_path = Path(img_name)
                if not img_path.exists():
                    img_path = Path("artifacts") / img_name
                if not img_path.exists() and (audio_dir.parent / img_name).exists():
                    img_path = audio_dir.parent / img_name
                if not img_path.exists() and (audio_dir.parent / "broll" / img_name).exists():
                    img_path = audio_dir.parent / "broll" / img_name
                if not img_path.exists():
                    try:
                        from veraxi_ymmp.graphics.official_assets import OfficialAssetRegistry
                        cand = OfficialAssetRegistry.resolve_asset(img_name, base_dir=audio_dir.parent)
                        if cand.is_file():
                            img_path = cand
                    except Exception as e:
                        logger.debug(f"OfficialAssetRegistry resolution failed for {img_name}: {e}")
                if img_path.exists():
                    resolved_img = img_path.resolve()
                    for prev_clip in reversed(dynamic_image_clips):
                        if prev_clip is active_bg or prev_clip.length == -1:
                            continue
                        if (
                            prev_clip.image_path.resolve() == resolved_img
                            and prev_clip.start_frame + prev_clip.length == current_frame
                        ):
                            prev_clip.length += length
                            return
                        if prev_clip.start_frame + prev_clip.length <= current_frame:
                            break
                    dynamic_image_clips.append(
                        _create_dynamic_image_clip(
                            image_path=img_path,
                            start_frame=current_frame,
                            length=length,
                            is_background=False,
                        )
                    )
                    if has_tactile_sfx:
                        slide_sfx = detect_slide_sfx(sfx_suite, current_frame, fps)
                        if slide_sfx:
                            dynamic_audio_clips.append(slide_sfx)
                else:
                    msg = f"Image not found: {img_name}"
                    logger.warning(msg)
                    self.warnings.append(msg)

            def add_video_clip(clip_id: str) -> None:
                nonlocal clips_index
                if clips_index is None:
                    clips_index = {}
                    from veraxi_ymmp.app.clip_ingest import (
                        find_clips_manifest,
                        load_clips_index,
                    )
                    manifest_path = find_clips_manifest([audio_dir, Path.cwd()])
                    if manifest_path is not None:
                        clips_index = load_clips_index(manifest_path)
                entry = clips_index.get(clip_id)
                if entry is None:
                    msg = f"Video clip not found in clips manifest: {clip_id}"
                    logger.warning(msg)
                    self.warnings.append(msg)
                    return
                from veraxi_ymmp.app.clip_ingest import place_video_clip
                dynamic_video_clips.append(
                    place_video_clip(entry, current_frame, length, fps)
                )

            image_name = entry_dict.get("image")
            if image_name:
                add_image_clip(str(image_name))

            clip_ref = entry_dict.get("clip_id")
            if clip_ref:
                add_video_clip(str(clip_ref))

            bg_name = entry_dict.get("bg")
            if bg_name:
                explicit_bg_set = True
                bg_name_str = str(bg_name)
                if active_bg:
                    active_bg.length = current_frame - active_bg.start_frame

                img_path = Path("artifacts/.user_uploaded") / bg_name_str
                if not img_path.exists():
                    img_path = Path(bg_name_str)
                if not img_path.exists():
                    img_path = Path("artifacts") / bg_name_str
                if not img_path.exists() and (audio_dir.parent / bg_name_str).exists():
                    img_path = audio_dir.parent / bg_name_str
                if not img_path.exists() and (audio_dir.parent / "broll" / bg_name_str).exists():
                    img_path = audio_dir.parent / "broll" / bg_name_str

                if img_path.exists():
                    active_bg_resolved = img_path.resolve()
                    active_bg = _create_dynamic_image_clip(
                        image_path=img_path,
                        start_frame=current_frame,
                        length=-1,
                        is_background=True,
                    )
                    dynamic_image_clips.append(active_bg)
                else:
                    active_bg = None
                    active_bg_resolved = None
                    msg = f"BG Image not found: {bg_name_str}"
                    logger.warning(msg)
                    self.warnings.append(msg)
            elif not explicit_bg_set and not (
                get_timeline(self.template_data).get("VideoInfo", {}).get("Height", 1080)
                > get_timeline(self.template_data).get("VideoInfo", {}).get("Width", 1920)
            ):
                auto_bg_str = resolve_scene_background(entry_dict, idx, current_bgm_name)
                auto_bg_path = Path(auto_bg_str)
                if auto_bg_path.exists():
                    resolved_auto = auto_bg_path.resolve()
                    if active_bg_resolved != resolved_auto:
                        if active_bg:
                            active_bg.length = current_frame - active_bg.start_frame
                        active_bg = _create_dynamic_image_clip(
                            image_path=auto_bg_path,
                            start_frame=current_frame,
                            length=-1,
                            is_background=True,
                        )
                        active_bg_resolved = resolved_auto
                        dynamic_image_clips.append(active_bg)

            prev_entry = entry_dict
            current_frame += length

        total_frames = current_frame
        if active_bg and active_bg.length <= 0:
            active_bg.length = total_frames - active_bg.start_frame
        if active_bgm and active_bgm.length <= 0:
            active_bgm.length = max(1, total_frames - active_bgm.start_frame)

        # First-appearance order (deterministic across runs — a set would
        # make character_clips, and therefore the IR dump, nondeterministic).
        used_characters = list(dict.fromkeys(c.character for c in voice_clips))
        character_clips = []
        for char_name in used_characters:
            character_clips.append(
                CharacterClip(
                    start_frame=0,
                    length=total_frames,
                    character=char_name,
                    position=character_positions.get(char_name, "center"),
                )
            )

        global_clips = []
        for template_item in get_timeline(self.template_data).get("Items", []):
            type_str = template_item.get("$type", "")
            if (
                "VoiceItem" not in type_str
                and "Tachie" not in type_str
                and "TextItem" not in type_str
                and "ImageItem" not in type_str
                and "AudioItem" not in type_str
            ):
                global_clips.append(
                    GlobalClip(
                        start_frame=0,
                        length=total_frames,
                        template_item=template_item,
                    )
                )

        return (
            TimelineIR(
                fps=fps,
                total_frames=total_frames,
                voice_clips=voice_clips,
                character_clips=character_clips,
                global_clips=global_clips,
                dynamic_image_clips=dynamic_image_clips,
                dynamic_video_clips=dynamic_video_clips,
                dynamic_audio_clips=dynamic_audio_clips,
                camera_shots=camera_shots,
                template_data=self.template_data,
            ),
            audio_files,
        )
