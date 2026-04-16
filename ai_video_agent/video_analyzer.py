# ai_video_agent/video_analyzer.py
"""
Video Analyzer — extracts the DNA of reference videos you upload.
Analyzes: pacing, scene count, duration, hook style, caption style,
          audio energy, visual tone, platform suitability.
Stores patterns in memory so every future video mimics what works.
"""

import json
import subprocess
import logging
import hashlib
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime


class VideoAnalyzer:

    def __init__(self, config: Dict, memory_system, llm_planner):
        self.config    = config
        self.memory    = memory_system
        self.llm       = llm_planner
        self.logger    = logging.getLogger(__name__)

        self.ffmpeg    = Path(config.get('video', {}).get(
                            'ffmpeg_path',
                            'C:/ffmpeg-8.0.1-full_build/bin/ffmpeg.exe'))
        self.ffprobe   = Path(config.get('video', {}).get(
                            'ffprobe_path',
                            'C:/ffmpeg-8.0.1-full_build/bin/ffprobe.exe'))

        self.reference_dir = Path("reference_videos")
        self.reference_dir.mkdir(exist_ok=True)

    # ------------------------------------------------------------------ #
    # Public — called when user uploads a reference video                 #
    # ------------------------------------------------------------------ #

    def analyze_video(self, video_path: str,
                      platform: str = "instagram",
                      user_notes: str = "") -> Dict:
        """
        Full analysis pipeline for one reference video.
        Returns a DNA dict and stores it in memory.
        """
        path = Path(video_path)
        if not path.exists():
            raise FileNotFoundError(f"Video not found: {video_path}")

        self.logger.info(f"Analyzing reference video: {path.name}")

        # 1. Technical metrics via ffprobe
        metrics = self._extract_metrics(str(path))

        # 2. Scene detection (cut detection via ffmpeg)
        scenes  = self._detect_scenes(str(path))

        # 3. Audio analysis (volume, speech detection)
        audio   = self._analyze_audio(str(path))

        # 4. AI interpretation — ask Ollama what makes this video work
        ai_read = self._ai_interpret(metrics, scenes, audio,
                                     platform, user_notes)

        # 5. Build the DNA profile
        dna = self._build_dna(
            path.name, metrics, scenes, audio, ai_read,
            platform, user_notes
        )

        # 6. Store in memory
        self.memory.record_reference_video(dna)

        self.logger.info(
            f"✅ Analyzed: {path.name} | "
            f"{dna['scene_count']} scenes | "
            f"{dna['duration']:.1f}s | "
            f"platform: {platform}"
        )
        return dna

    def analyze_batch(self, video_paths: List[str],
                      platform: str = "instagram") -> List[Dict]:
        """Analyze multiple reference videos at once."""
        results = []
        for vp in video_paths:
            try:
                dna = self.analyze_video(vp, platform)
                results.append(dna)
            except Exception as e:
                self.logger.error(f"Failed to analyze {vp}: {e}")
        self.logger.info(f"Batch complete: {len(results)}/{len(video_paths)} analyzed")
        return results

    def get_learning_summary(self) -> str:
        """Human-readable summary of what the agent has learned."""
        refs = self.memory.get_reference_videos()
        if not refs:
            return "No reference videos analyzed yet."

        lines = [f"📚 Learned from {len(refs)} reference videos:\n"]
        by_platform: Dict[str, List] = {}
        for r in refs:
            p = r.get("platform", "general")
            by_platform.setdefault(p, []).append(r)

        for platform, vids in by_platform.items():
            lines.append(f"  {platform.upper()} ({len(vids)} videos):")
            avg_dur    = sum(v.get("duration", 0) for v in vids) / len(vids)
            avg_scenes = sum(v.get("scene_count", 0) for v in vids) / len(vids)
            avg_pace   = sum(v.get("avg_scene_duration", 5) for v in vids) / len(vids)
            lines.append(f"    • Avg duration:    {avg_dur:.1f}s")
            lines.append(f"    • Avg scene count: {avg_scenes:.1f}")
            lines.append(f"    • Avg scene pace:  {avg_pace:.1f}s per scene")

            # Collect common hooks
            hooks = [v.get("hook_style","") for v in vids if v.get("hook_style")]
            if hooks:
                lines.append(f"    • Hook styles: {', '.join(set(hooks[:3]))}")

            # Common emotions
            emotions = [v.get("detected_emotion","") for v in vids if v.get("detected_emotion")]
            if emotions:
                lines.append(f"    • Emotions: {', '.join(set(emotions[:3]))}")

        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Technical extraction                                                 #
    # ------------------------------------------------------------------ #

    def _extract_metrics(self, path: str) -> Dict:
        """Extract technical video metrics via ffprobe."""
        try:
            r = subprocess.run(
                [str(self.ffprobe),
                 '-v', 'quiet',
                 '-print_format', 'json',
                 '-show_format',
                 '-show_streams',
                 path],
                capture_output=True, text=True, timeout=30,
            )
            data     = json.loads(r.stdout)
            fmt      = data.get("format", {})
            streams  = data.get("streams", [])

            video_s  = next((s for s in streams if s.get("codec_type") == "video"), {})
            audio_s  = next((s for s in streams if s.get("codec_type") == "audio"), {})

            duration = float(fmt.get("duration", 0))
            width    = int(video_s.get("width",  0))
            height   = int(video_s.get("height", 0))
            fps_raw  = video_s.get("r_frame_rate", "30/1")
            fps      = eval(fps_raw) if '/' in fps_raw else float(fps_raw)

            return {
                "duration":    duration,
                "width":       width,
                "height":      height,
                "fps":         round(fps, 2),
                "aspect":      f"{width}:{height}",
                "orientation": "portrait" if height > width else "landscape",
                "has_audio":   bool(audio_s),
                "audio_codec": audio_s.get("codec_name", "none"),
                "file_size_mb": round(int(fmt.get("size", 0)) / 1024 / 1024, 2),
            }
        except Exception as e:
            self.logger.warning(f"Metrics extraction failed: {e}")
            return {"duration": 0, "width": 0, "height": 0, "fps": 30,
                    "orientation": "unknown", "has_audio": False}

    def _detect_scenes(self, path: str) -> Dict:
        """
        Detect scene cuts using FFmpeg scene detection filter.
        Returns scene count and timing info.
        """
        try:
            r = subprocess.run(
                [str(self.ffmpeg),
                 '-i', path,
                 '-vf', 'select=gt(scene\\,0.3),showinfo',
                 '-f', 'null', '-'],
                capture_output=True, text=True, timeout=120,
            )
            # Parse timestamps from showinfo output
            timestamps = re.findall(
                r'pts_time:([\d.]+)', r.stderr
            )
            cut_times = [float(t) for t in timestamps]

            # Build scene list
            duration   = self._get_duration(path)
            boundaries = [0.0] + cut_times + [duration]
            scene_durs = [
                boundaries[i+1] - boundaries[i]
                for i in range(len(boundaries)-1)
                if boundaries[i+1] - boundaries[i] > 0.5  # ignore sub-0.5s cuts
            ]

            return {
                "scene_count":        len(scene_durs),
                "scene_durations":    [round(d, 2) for d in scene_durs],
                "avg_scene_duration": round(sum(scene_durs)/len(scene_durs), 2) if scene_durs else 5.0,
                "cut_times":          [round(t, 2) for t in cut_times],
                "pacing":             self._classify_pacing(
                                          sum(scene_durs)/len(scene_durs) if scene_durs else 5.0
                                      ),
            }
        except Exception as e:
            self.logger.warning(f"Scene detection failed: {e}")
            return {"scene_count": 1, "scene_durations": [],
                    "avg_scene_duration": 5.0, "pacing": "medium"}

    def _analyze_audio(self, path: str) -> Dict:
        """Analyze audio energy and detect music presence."""
        try:
            r = subprocess.run(
                [str(self.ffmpeg),
                 '-i', path,
                 '-af', 'volumedetect',
                 '-f', 'null', '-'],
                capture_output=True, text=True, timeout=60,
            )
            output = r.stderr

            # Parse volume stats
            mean_vol = re.search(r'mean_volume:\s*([-\d.]+)', output)
            max_vol  = re.search(r'max_volume:\s*([-\d.]+)',  output)

            mean_db  = float(mean_vol.group(1)) if mean_vol else -20.0
            max_db   = float(max_vol.group(1))  if max_vol  else -5.0

            return {
                "mean_volume_db":  mean_db,
                "max_volume_db":   max_db,
                "audio_energy":    self._classify_energy(mean_db),
                "has_music":       mean_db > -25,   # rough heuristic
                "is_loud":         max_db > -3,
            }
        except Exception as e:
            self.logger.warning(f"Audio analysis failed: {e}")
            return {"mean_volume_db": -20, "audio_energy": "medium", "has_music": False}

    # ------------------------------------------------------------------ #
    # AI interpretation                                                    #
    # ------------------------------------------------------------------ #

    def _ai_interpret(self, metrics: Dict, scenes: Dict,
                      audio: Dict, platform: str,
                      user_notes: str) -> Dict:
        """Ask Ollama to interpret the video pattern and name its DNA."""
        summary = (
            f"Video metrics:\n"
            f"  Duration: {metrics.get('duration',0):.1f}s\n"
            f"  Orientation: {metrics.get('orientation','unknown')}\n"
            f"  Scene count: {scenes.get('scene_count',0)}\n"
            f"  Avg scene duration: {scenes.get('avg_scene_duration',5):.1f}s\n"
            f"  Pacing: {scenes.get('pacing','medium')}\n"
            f"  Audio energy: {audio.get('audio_energy','medium')}\n"
            f"  Has background music: {audio.get('has_music',False)}\n"
            f"  Platform: {platform}\n"
            f"  User notes: {user_notes or 'none'}\n"
        )

        prompt = (
            f"{summary}\n\n"
            f"Based on these metrics from a successful {platform} video, "
            f"analyze what makes it effective. Reply with ONLY a JSON object:\n"
            f"{{\n"
            f'  "hook_style": "<how does it open: question/bold-claim/shocking-stat/story/other>",\n'
            f'  "detected_emotion": "<primary emotion this video likely evokes>",\n'
            f'  "content_type": "<talking-head/cinematic/tutorial/motivational/lifestyle/other>",\n'
            f'  "pacing_style": "<fast-cut/slow-burn/rhythmic/other>",\n'
            f'  "narration_style": "<punchy/conversational/dramatic/educational/other>",\n'
            f'  "visual_tone": "<bright/dark/warm/cool/neutral>",\n'
            f'  "why_it_works": "<one sentence explaining why this style performs well>",\n'
            f'  "replication_tip": "<one specific tip for replicating this style>"\n'
            f"}}\n"
            f"OUTPUT ONLY THE JSON:"
        )

        try:
            raw  = self.llm._call_ollama(prompt)
            text = raw[raw.find('{'):raw.rfind('}')+1]
            return json.loads(text)
        except Exception as e:
            self.logger.warning(f"AI interpretation failed: {e}")
            return {
                "hook_style":       "unknown",
                "detected_emotion": "engaged",
                "content_type":     "general",
                "pacing_style":     scenes.get("pacing", "medium"),
                "narration_style":  "conversational",
                "visual_tone":      "neutral",
                "why_it_works":     "Unknown",
                "replication_tip":  "Follow the pacing and scene structure",
            }

    # ------------------------------------------------------------------ #
    # Build DNA                                                            #
    # ------------------------------------------------------------------ #

    def _build_dna(self, filename: str, metrics: Dict, scenes: Dict,
                   audio: Dict, ai_read: Dict,
                   platform: str, user_notes: str) -> Dict:
        return {
            "id":               hashlib.md5(filename.encode()).hexdigest()[:8],
            "filename":         filename,
            "platform":         platform,
            "analyzed_at":      datetime.now().isoformat(),
            "user_notes":       user_notes,
            # Technical
            "duration":         metrics.get("duration", 0),
            "orientation":      metrics.get("orientation", "portrait"),
            "fps":              metrics.get("fps", 30),
            "scene_count":      scenes.get("scene_count", 1),
            "scene_durations":  scenes.get("scene_durations", []),
            "avg_scene_duration": scenes.get("avg_scene_duration", 5),
            "pacing":           scenes.get("pacing", "medium"),
            "audio_energy":     audio.get("audio_energy", "medium"),
            "has_music":        audio.get("has_music", False),
            # AI interpretation
            "hook_style":       ai_read.get("hook_style", "unknown"),
            "detected_emotion": ai_read.get("detected_emotion", ""),
            "content_type":     ai_read.get("content_type", "general"),
            "pacing_style":     ai_read.get("pacing_style", "medium"),
            "narration_style":  ai_read.get("narration_style", "conversational"),
            "visual_tone":      ai_read.get("visual_tone", "neutral"),
            "why_it_works":     ai_read.get("why_it_works", ""),
            "replication_tip":  ai_read.get("replication_tip", ""),
        }

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _get_duration(self, path: str) -> float:
        try:
            r = subprocess.run(
                [str(self.ffprobe), '-v', 'error',
                 '-show_entries', 'format=duration',
                 '-of', 'default=noprint_wrappers=1:nokey=1', path],
                capture_output=True, text=True, timeout=10,
            )
            return float(r.stdout.strip())
        except Exception:
            return 30.0

    def _classify_pacing(self, avg_dur: float) -> str:
        if avg_dur < 2.5:  return "very-fast"
        if avg_dur < 4.0:  return "fast"
        if avg_dur < 6.0:  return "medium"
        if avg_dur < 10.0: return "slow"
        return "very-slow"

    def _classify_energy(self, mean_db: float) -> str:
        if mean_db > -12: return "high"
        if mean_db > -20: return "medium"
        return "low"
