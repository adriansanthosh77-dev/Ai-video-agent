# ai_video_agent/video_assembler.py
"""
Video assembler — Instagram Reels grade, CPU-only.

Features:
  • Ken Burns zoom/pan per scene
  • Crossfade transitions
  • Animated word-by-word captions (ASS format — TikTok/Reels style)
  • Hook text overlay on scene 1 (big bold title card)
  • Background music mixed at low volume
  • Output: 1080x1920 @ 30fps H.264, AAC, +faststart (Instagram-ready)
"""

import json
import os
import re
import subprocess
import textwrap
import logging
from pathlib import Path
from typing import List, Dict, Optional


class VideoAssembler:

    FPS        = 30
    WIDTH      = 1080
    HEIGHT     = 1920
    FADE_DUR   = 0.35
    MUSIC_VOL  = 0.10
    VOICE_VOL  = 1.0

    # Caption style
    CAP_FONT_SIZE  = 68
    CAP_MARGIN_V   = 200    # px from bottom
    CAP_MAX_CHARS  = 32     # max chars per caption line
    CAP_WORDS_PER  = 3      # words shown at once (word-by-word style)

    # Hook overlay style
    HOOK_FONT_SIZE = 88

    def __init__(self, config: Dict):
        self.config     = config
        self.logger     = logging.getLogger(__name__)
        self.output_dir = Path(config.get('output_dir', 'outputs/videos'))
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.ffmpeg_path  = Path(config.get('ffmpeg_path',
                                  'C:/ffmpeg-8.0.1-full_build/bin/ffmpeg.exe'))
        self.ffprobe_path = Path(config.get('ffprobe_path',
                                  'C:/ffmpeg-8.0.1-full_build/bin/ffprobe.exe'))
        self.music_dir    = Path(config.get('music_dir', 'assets/music'))
        self.font_path    = self._find_font()

        self._check_ffmpeg()

    # ------------------------------------------------------------------ #
    # Public                                                               #
    # ------------------------------------------------------------------ #

    def assemble(self, image_paths: List[str], audio_path: str,
                 story_json: Dict, run_id: str) -> str:
        scenes   = story_json["scenes"]
        work_dir = self.output_dir / f"work_{run_id}"
        work_dir.mkdir(exist_ok=True)

        try:
            # 1. Ken Burns clips
            self.logger.info("Ken Burns clips…")
            kb_clips = []
            for i, (scene, img) in enumerate(zip(scenes, image_paths)):
                clip = self._ken_burns(img, scene["duration"], i, run_id, work_dir)
                kb_clips.append(clip)

            # 2. Concat with crossfades
            self.logger.info("Concatenating with crossfades…")
            raw_video = str(work_dir / f"{run_id}_raw.mp4")
            self._concat_fades(kb_clips, raw_video)

            # 3. Hook overlay on first scene
            self.logger.info("Adding hook overlay…")
            hook_text   = self._extract_hook(story_json)
            hook_video  = str(work_dir / f"{run_id}_hook.mp4")
            self._add_hook_overlay(raw_video, hook_text,
                                   scenes[0]["duration"], hook_video)

            # 4. Animated captions (ASS subtitle burn-in)
            self.logger.info("Building animated captions…")
            ass_file   = self._build_ass(scenes, run_id, work_dir)
            cap_video  = str(work_dir / f"{run_id}_cap.mp4")
            self._burn_captions(hook_video, str(ass_file), cap_video)

            # 5. Mix audio
            self.logger.info("Mixing audio…")
            final_path = str(self.output_dir / f"{run_id}_final.mp4")
            self._mix_audio(cap_video, audio_path,
                            self._pick_music(), final_path)

            self.logger.info(f"✅ Video complete: {final_path}")
            return final_path

        finally:
            self._rmdir(work_dir)

    # ------------------------------------------------------------------ #
    # Step 1 — Ken Burns                                                   #
    # ------------------------------------------------------------------ #

    _KB = [
        (1.00, 1.08,  0.00, -0.03),
        (1.08, 1.00,  0.00,  0.03),
        (1.00, 1.08, -0.03,  0.00),
        (1.00, 1.08,  0.03,  0.00),
        (1.05, 1.00, -0.02, -0.02),
        (1.00, 1.06,  0.02,  0.02),
    ]

    def _ken_burns(self, img: str, dur: float, idx: int,
                   run_id: str, work_dir: Path) -> str:
        out    = str(work_dir / f"{run_id}_kb{idx}.mp4")
        zs, ze, xd, yd = self._KB[idx % len(self._KB)]
        frames = int(dur * self.FPS)
        w, h   = self.WIDTH, self.HEIGHT

        zp = (
            f"zoompan="
            f"z='if(lte(on\\,1)\\,{zs}\\,{zs}+({ze}-{zs})*on/{frames})':"
            f"x='iw/2-(iw/zoom/2)+iw*{xd}*on/{frames}':"
            f"y='ih/2-(ih/zoom/2)+ih*{yd}*on/{frames}':"
            f"d={frames}:s={w}x{h}:fps={self.FPS}"
        )
        self._run([
            str(self.ffmpeg_path), '-y',
            '-loop', '1', '-i', img,
            '-vf', f"scale={w*2}:{h*2},setsar=1,{zp},format=yuv420p",
            '-c:v', 'libx264', '-preset', 'fast',
            '-t', str(dur), '-pix_fmt', 'yuv420p', out,
        ], f"KB scene {idx}")
        return out

    # ------------------------------------------------------------------ #
    # Step 2 — Crossfade concat                                            #
    # ------------------------------------------------------------------ #

    def _concat_fades(self, clips: List[str], output: str):
        if len(clips) == 1:
            self._run([str(self.ffmpeg_path), '-y',
                       '-i', clips[0], '-c', 'copy', output], "copy single")
            return

        inputs  = []
        for c in clips:
            inputs += ['-i', c]

        durs   = [self._duration(c) or 5.0 for c in clips]
        parts  = []
        offset = 0.0
        prev   = "[0:v]"

        for i in range(1, len(clips)):
            offset  += durs[i - 1] - self.FADE_DUR
            nxt      = f"[v{i}]" if i < len(clips) - 1 else "[vout]"
            parts.append(
                f"{prev}[{i}:v]xfade=transition=fade:"
                f"duration={self.FADE_DUR}:offset={offset:.4f}{nxt}"
            )
            prev = f"[v{i}]"

        self._run(
            [str(self.ffmpeg_path), '-y'] + inputs + [
                '-filter_complex', '; '.join(parts),
                '-map', '[vout]',
                '-c:v', 'libx264', '-preset', 'fast', '-pix_fmt', 'yuv420p',
                output,
            ], "crossfade concat"
        )

    # ------------------------------------------------------------------ #
    # Step 3 — Hook overlay                                                #
    # ------------------------------------------------------------------ #

    def _extract_hook(self, story_json: Dict) -> str:
        """Pull the hook text from the story — first scene narration, trimmed."""
        scenes = story_json.get("scenes", [])
        if not scenes:
            return story_json.get("theme", "")
        first = scenes[0].get("narration_text", "")
        # Take first sentence or first 8 words as hook text
        sentence = re.split(r'[.!?]', first)[0].strip()
        words = sentence.split()
        return ' '.join(words[:8]).upper()

    def _add_hook_overlay(self, video_in: str, hook_text: str,
                          hook_duration: float, video_out: str):
        """
        Overlay big bold hook text on the first N seconds.
        Fades in over 0.3s, holds, fades out over 0.3s.
        """
        if not hook_text:
            self._run([str(self.ffmpeg_path), '-y',
                       '-i', video_in, '-c', 'copy', video_out], "hook skip")
            return

        font_arg = f":fontfile='{self._esc(self.font_path)}'" if self.font_path else ""
        fade_in  = 0.3
        fade_out = hook_duration - 0.4
        hold_end = hook_duration - 0.3

        # Split long hook into 2 lines max
        words = hook_text.split()
        mid   = len(words) // 2
        line1 = ' '.join(words[:mid])
        line2 = ' '.join(words[mid:])
        display = f"{line1}\\n{line2}" if line2 else line1

        draw = (
            f"drawtext=text='{display}'"
            f"{font_arg}"
            f":fontsize={self.HOOK_FONT_SIZE}"
            f":fontcolor=white"
            f":borderw=4:bordercolor=black"
            f":x=(w-text_w)/2"
            f":y=h*0.38"
            f":alpha='if(lt(t,{fade_in}),t/{fade_in},"
            f"if(lt(t,{fade_out}),1,"
            f"if(lt(t,{hold_end}),(t-{fade_out})/{fade_in}*(-1)+1,0)))'"
        )

        self._run([
            str(self.ffmpeg_path), '-y',
            '-i', video_in,
            '-vf', draw,
            '-c:v', 'libx264', '-preset', 'fast', '-pix_fmt', 'yuv420p',
            video_out,
        ], "hook overlay")

    # ------------------------------------------------------------------ #
    # Step 4 — Animated ASS captions                                      #
    # ------------------------------------------------------------------ #

    def _build_ass(self, scenes: List[Dict], run_id: str,
                   work_dir: Path) -> Path:
        """
        Build an ASS subtitle file with word-by-word animated captions.
        Style: white bold text, black outline, centered bottom — TikTok/Reels look.
        """
        font_name = "Arial Bold" if self.font_path else "Arial"

        header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {self.WIDTH}
PlayResY: {self.HEIGHT}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font_name},{self.CAP_FONT_SIZE},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,4,2,2,60,60,{self.CAP_MARGIN_V},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        events = []
        t = 0.0

        for scene in scenes:
            dur    = float(scene["duration"])
            text   = scene["narration_text"]
            words  = text.split()
            n      = len(words)
            if n == 0:
                t += dur
                continue

            # Divide scene duration evenly across word groups
            groups   = [words[i:i+self.CAP_WORDS_PER]
                        for i in range(0, n, self.CAP_WORDS_PER)]
            seg_dur  = dur / len(groups)

            for gi, group in enumerate(groups):
                gs = t + gi * seg_dur
                ge = gs + seg_dur
                caption = ' '.join(group).upper()

                # Highlight effect: scale up slightly on appear
                text_effect = (
                    r"{\an2\fscx110\fscy110\t(\fscx100\fscy100)}"
                    + caption
                )
                events.append(
                    f"Dialogue: 0,{self._ts(gs)},{self._ts(ge)},"
                    f"Cap,,0,0,0,,{text_effect}"
                )
            t += dur

        ass_path = work_dir / f"{run_id}.ass"
        ass_path.write_text(header + "\n".join(events) + "\n", encoding='utf-8')
        return ass_path

    def _burn_captions(self, video_in: str, ass_path: str, video_out: str):
        ass_esc = self._esc(ass_path)
        self._run([
            str(self.ffmpeg_path), '-y',
            '-i', video_in,
            '-vf', f"ass='{ass_esc}'",
            '-c:v', 'libx264', '-preset', 'fast', '-pix_fmt', 'yuv420p',
            video_out,
        ], "caption burn")

    # ------------------------------------------------------------------ #
    # Step 5 — Audio mix                                                   #
    # ------------------------------------------------------------------ #

    def _mix_audio(self, video_in: str, voice: str,
                   music: Optional[str], output: str):
        if music and Path(music).exists():
            self._run([
                str(self.ffmpeg_path), '-y',
                '-i', video_in, '-i', voice, '-i', music,
                '-filter_complex',
                (
                    f"[1:a]volume={self.VOICE_VOL}[v];"
                    f"[2:a]volume={self.MUSIC_VOL},"
                    f"aloop=loop=-1:size=2e+09[m];"
                    f"[v][m]amix=inputs=2:duration=first:dropout_transition=2[a]"
                ),
                '-map', '0:v', '-map', '[a]',
                '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                '-shortest', '-movflags', '+faststart',
                output,
            ], "audio mix with music")
        else:
            self._run([
                str(self.ffmpeg_path), '-y',
                '-i', video_in, '-i', voice,
                '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                '-shortest', '-movflags', '+faststart',
                output,
            ], "audio mix voice only")

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _pick_music(self) -> Optional[str]:
        if not self.music_dir.exists():
            return None
        for ext in ('*.mp3', '*.wav', '*.m4a', '*.aac'):
            files = list(self.music_dir.glob(ext))
            if files:
                return str(files[0])
        return None

    def _duration(self, path: str) -> Optional[float]:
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

    def _ts(self, s: float) -> str:
        """ASS timestamp H:MM:SS.cc"""
        h  = int(s // 3600)
        m  = int((s % 3600) // 60)
        sc = s % 60
        return f"{h}:{m:02d}:{sc:05.2f}"

    def _find_font(self) -> Optional[str]:
        for fp in [
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]:
            if Path(fp).exists():
                return fp
        return None

    def _esc(self, path) -> str:
        """Escape path for FFmpeg filter string."""
        return str(path).replace('\\', '/').replace(':', '\\:')

    def _check_ffmpeg(self):
        if not self.ffmpeg_path.exists():
            raise RuntimeError(f"FFmpeg not found: {self.ffmpeg_path}")

    def _run(self, cmd: list, label: str):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise RuntimeError(f"{label} failed:\n{r.stderr[-600:]}")

    def _rmdir(self, d: Path):
        try:
            import shutil; shutil.rmtree(d)
        except Exception:
            pass
