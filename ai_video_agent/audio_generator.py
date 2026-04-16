# ai_video_agent/audio_generator.py
"""
Audio generator — ElevenLabs voice + sound effects per scene + hook whoosh.
Piper TTS fallback. Per-scene sync with silence padding.
"""

import io
import os
import re
import subprocess
import tempfile
import logging
from pathlib import Path
from typing import Dict, List, Optional
import requests


# ── Sound effect catalogue ─────────────────────────────────────────────
# Maps emotion/theme keywords → local SFX filenames in assets/sfx/
# Users drop royalty-free SFX files there; we pick the best match.
SFX_MAP = {
    "motivation":   "whoosh_impact.wav",
    "success":      "success_chime.wav",
    "dramatic":     "deep_boom.wav",
    "transition":   "whoosh_soft.wav",
    "revelation":   "ding_bright.wav",
    "nature":       "birds_ambient.wav",
    "urban":        "city_ambient.wav",
    "hook":         "hook_whoosh.wav",    # always plays on scene 1
    "default":      "whoosh_soft.wav",
}

# ElevenLabs voice options (voice_id: description)
VOICES = {
    "josh":    "TxGEqnHWrfWFTfGW9XjX",   # deep, clear, natural — good for motivation
    "rachel":  "21m00Tcm4TlvDq8ikWAM",   # warm female voice
    "adam":    "pNInz6obpgDQGcFmaJgB",   # authoritative male
    "bella":   "EXAVITQu4vr4xnSDxMaL",   # soft female
    "antoni":  "ErXwobaYiN019PkySvjV",   # well-rounded male
}


class AudioGenerator:

    EL_API_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    EL_MODEL   = "eleven_turbo_v2"

    def __init__(self, config: Dict):
        self.config       = config
        self.logger       = logging.getLogger(__name__)
        self.output_dir   = Path(config.get('output_dir', 'outputs/audio'))
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.sfx_dir      = Path(config.get('sfx_dir', 'assets/sfx'))
        self.el_key       = config.get('elevenlabs_api_key', '').strip()
        self.el_voice_id  = VOICES.get(
            config.get('voice_name', 'josh'),
            config.get('elevenlabs_voice_id', VOICES['josh'])
        )
        self.piper_path   = Path(config.get('piper_path',   'C:/piper/piper.exe'))
        self.model_path   = Path(config.get('model_path',   'C:/piper/models/en_US-bryce-medium.onnx'))
        self.ffmpeg_path  = Path(config.get('ffmpeg_path',  'C:/ffmpeg-8.0.1-full_build/bin/ffmpeg.exe'))
        self.ffprobe_path = Path(config.get('ffprobe_path', 'C:/ffmpeg-8.0.1-full_build/bin/ffprobe.exe'))

        self.sfx_volume   = float(config.get('sfx_volume',   0.35))
        self.use_el       = bool(self.el_key)

        if self.use_el:
            self.logger.info(f"Audio: ElevenLabs ({config.get('voice_name','josh')})")
        elif self.piper_path.exists():
            self.logger.info("Audio: Piper TTS (offline)")
        else:
            self.logger.warning("No audio backend found — add ElevenLabs key or install Piper")

    # ------------------------------------------------------------------ #
    # Public                                                               #
    # ------------------------------------------------------------------ #

    def generate_from_story(self, story_json: Dict, run_id: str) -> str:
        """
        Per-scene: generate voice → add SFX overlay → fit to duration.
        Then concatenate all scenes into one final WAV.
        """
        scene_wavs: List[str] = []
        scenes = story_json["scenes"]

        for i, scene in enumerate(scenes):
            is_hook = (i == 0)
            wav = self._scene_audio(
                text=scene["narration_text"],
                scene_id=scene["scene_id"],
                target_sec=float(scene["duration"]),
                run_id=run_id,
                emotion=story_json.get("target_emotion", ""),
                is_hook=is_hook,
            )
            scene_wavs.append(wav)

        if story_json.get("cta"):
            wav = self._scene_audio(
                text=story_json["cta"],
                scene_id=0,
                target_sec=3.0,
                run_id=run_id,
                emotion="",
                is_hook=False,
            )
            scene_wavs.append(wav)

        final = self._concat(scene_wavs, run_id)
        self._remove(scene_wavs)
        return final

    # ------------------------------------------------------------------ #
    # Per-scene pipeline                                                   #
    # ------------------------------------------------------------------ #

    def _scene_audio(self, text: str, scene_id: int, target_sec: float,
                     run_id: str, emotion: str, is_hook: bool) -> str:
        # 1. Voice TTS
        voice_raw = self._tts(self._clean(text), scene_id, run_id)

        # 2. Mix SFX under voice
        sfx_mixed = self._mix_sfx(voice_raw, scene_id, run_id,
                                   emotion=emotion, is_hook=is_hook)

        # 3. Fit to target duration
        final = str(self.output_dir / f"{run_id}_s{scene_id}_final.wav")
        self._fit(sfx_mixed, final, target_sec)

        self._remove([voice_raw, sfx_mixed])
        return final

    # ── TTS ────────────────────────────────────────────────────────────

    def _tts(self, text: str, scene_id: int, run_id: str) -> str:
        out = str(self.output_dir / f"{run_id}_s{scene_id}_voice.wav")
        if self.use_el:
            try:
                return self._el_tts(text, out)
            except Exception as e:
                self.logger.warning(f"ElevenLabs failed scene {scene_id}, using Piper: {e}")
        return self._piper_tts(text, out)

    def _el_tts(self, text: str, out_path: str) -> str:
        url  = self.EL_API_URL.format(voice_id=self.el_voice_id)
        resp = requests.post(
            url,
            headers={
                "xi-api-key":   self.el_key,
                "Content-Type": "application/json",
                "Accept":       "audio/mpeg",
            },
            json={
                "text":     text,
                "model_id": self.EL_MODEL,
                "voice_settings": {
                    "stability":         0.45,
                    "similarity_boost":  0.80,
                    "style":             0.35,
                    "use_speaker_boost": True,
                },
            },
            timeout=30,
        )
        resp.raise_for_status()
        mp3 = out_path.replace('.wav', '.mp3')
        with open(mp3, 'wb') as f:
            f.write(resp.content)
        self._ffmpeg(['-i', mp3, out_path])
        self._remove([mp3])
        return out_path

    def _piper_tts(self, text: str, out_path: str) -> str:
        if not self.piper_path.exists():
            raise RuntimeError(f"Piper not found: {self.piper_path}")
        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.txt', delete=False, encoding='utf-8'
        ) as f:
            f.write(text); txt = f.name
        try:
            r = subprocess.run(
                [str(self.piper_path), '--model', str(self.model_path),
                 '--output_file', out_path, txt],
                capture_output=True, text=True, timeout=60,
            )
            if r.returncode != 0:
                raise RuntimeError(f"Piper: {r.stderr[:300]}")
            return out_path
        finally:
            self._remove([txt])

    # ── SFX mixing ─────────────────────────────────────────────────────

    def _mix_sfx(self, voice_path: str, scene_id: int, run_id: str,
                 emotion: str, is_hook: bool) -> str:
        """Mix a short sound effect at the start of the scene under the voice."""
        sfx_path = self._pick_sfx(emotion, is_hook)
        out      = str(self.output_dir / f"{run_id}_s{scene_id}_sfxmix.wav")

        if not sfx_path:
            # No SFX available — just copy voice through
            self._ffmpeg(['-i', voice_path, '-c', 'copy', out])
            return out

        # Mix: SFX plays at start (full volume briefly), then voice on top
        # SFX volume tapers after 0.5s so it doesn't clash with speech
        self._ffmpeg([
            '-i', voice_path,
            '-i', sfx_path,
            '-filter_complex',
            (
                f"[1:a]volume={self.sfx_volume},"
                f"afade=t=out:st=0.4:d=0.6[sfx];"
                f"[0:a][sfx]amix=inputs=2:duration=first:dropout_transition=0.3[aout]"
            ),
            '-map', '[aout]',
            '-c:a', 'pcm_s16le',
            out,
        ])
        return out

    def _pick_sfx(self, emotion: str, is_hook: bool) -> Optional[str]:
        """Pick the most relevant SFX file from assets/sfx/."""
        if not self.sfx_dir.exists():
            return None

        # Hook always gets the whoosh
        if is_hook:
            candidates = ["hook_whoosh.wav", "whoosh_soft.wav", "whoosh_impact.wav"]
        else:
            # Match emotion keywords to SFX
            emotion_lower = emotion.lower()
            key = "default"
            for keyword, filename in SFX_MAP.items():
                if keyword in emotion_lower:
                    key = keyword
                    break
            candidates = [SFX_MAP.get(key, "whoosh_soft.wav"), SFX_MAP["default"]]

        for fname in candidates:
            path = self.sfx_dir / fname
            if path.exists():
                return str(path)

        # Fall back to any WAV in the SFX directory
        wavs = list(self.sfx_dir.glob("*.wav"))
        return str(wavs[0]) if wavs else None

    # ------------------------------------------------------------------ #
    # Duration fitting                                                     #
    # ------------------------------------------------------------------ #

    def _fit(self, src: str, dst: str, target: float):
        actual = self._duration(src) or target
        ratio  = actual / target
        if ratio <= 1.0:
            silence = target - actual
            self._ffmpeg([
                '-i', src,
                '-f', 'lavfi', '-t', str(silence),
                '-i', 'anullsrc=r=22050:cl=mono',
                '-filter_complex', '[0:a][1:a]concat=n=2:v=0:a=1',
                dst,
            ])
        elif ratio <= 2.0:
            self._ffmpeg(['-i', src, '-filter:a', f'atempo={ratio:.4f}', dst])
        else:
            self._ffmpeg(['-i', src, '-t', str(target), dst])

    # ------------------------------------------------------------------ #
    # Concat                                                               #
    # ------------------------------------------------------------------ #

    def _concat(self, wavs: List[str], run_id: str) -> str:
        final = str(self.output_dir / f"{run_id}_final.wav")
        if len(wavs) == 1:
            self._ffmpeg(['-i', wavs[0], '-c', 'copy', final])
            return final
        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.txt', delete=False, encoding='utf-8'
        ) as f:
            for w in wavs:
                f.write(f"file '{Path(w).resolve()}'\n")
            clist = f.name
        try:
            self._ffmpeg(['-f','concat','-safe','0','-i',clist,'-c','copy', final])
        finally:
            self._remove([clist])
        return final

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _duration(self, path: str) -> Optional[float]:
        if not self.ffprobe_path.exists():
            return None
        try:
            r = subprocess.run(
                [str(self.ffprobe_path), '-v', 'error',
                 '-show_entries', 'format=duration',
                 '-of', 'default=noprint_wrappers=1:nokey=1', path],
                capture_output=True, text=True, timeout=10,
            )
            return float(r.stdout.strip())
        except Exception:
            return None

    def _ffmpeg(self, args: list):
        cmd = [str(self.ffmpeg_path), '-y'] + args
        r   = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"FFmpeg: {r.stderr[-400:]}")

    def _clean(self, text: str) -> str:
        text = text.replace('...', '.').replace('..', '.').replace('  ', ' ')
        text = re.sub(r"[^\w\s\.\,\!\?\-\']", '', text)
        if text and text[-1] not in '.!?':
            text += '.'
        return text.strip()

    def _remove(self, paths: list):
        for p in paths:
            try:
                if p and Path(p).exists():
                    os.remove(p)
            except Exception:
                pass
