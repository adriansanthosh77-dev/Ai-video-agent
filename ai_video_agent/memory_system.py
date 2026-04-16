# ai_video_agent/memory_system.py
"""
Memory System — stores reference video DNA, platform profiles,
successful patterns, and feedback. The agent's long-term brain.
"""

import json
import hashlib
import shutil
import logging
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime


class MemorySystem:

    def __init__(self, memory_dir: str = "memory"):
        self.logger     = logging.getLogger(__name__)
        self.memory_dir = Path(memory_dir)
        self.memory_dir.mkdir(parents=True, exist_ok=True)

        # File paths
        self._sp   = self.memory_dir / "successful_patterns.json"
        self._fp   = self.memory_dir / "failed_patterns.json"
        self._fb   = self.memory_dir / "feedback.json"
        self._run  = self.memory_dir / "runs.json"
        self._ref  = self.memory_dir / "reference_videos.json"   # NEW
        self._plat = self.memory_dir / "platform_profiles.json"  # NEW

        # Load everything
        self.successful_patterns: List[Dict] = self._load(self._sp,   [])
        self.failed_patterns:     List[Dict] = self._load(self._fp,   [])
        self.feedback_log:        Dict       = self._load(self._fb,   {})
        self.runs:                Dict       = self._load(self._run,  {})
        self.reference_videos:    List[Dict] = self._load(self._ref,  [])
        self.platform_profiles:   Dict       = self._load(self._plat, {})

        self.logger.info(
            f"Memory: {len(self.successful_patterns)} successes | "
            f"{len(self.reference_videos)} reference videos | "
            f"{len(self.platform_profiles)} platform profiles"
        )

    # ------------------------------------------------------------------ #
    # Reference video storage                                              #
    # ------------------------------------------------------------------ #

    def record_reference_video(self, dna: Dict):
        """Store analyzed reference video DNA."""
        vid_id = dna.get("id", "")
        # Avoid duplicates
        existing = [r for r in self.reference_videos if r.get("id") == vid_id]
        if existing:
            # Update existing entry
            idx = self.reference_videos.index(existing[0])
            self.reference_videos[idx] = dna
        else:
            self.reference_videos.append(dna)

        # Keep last 200
        self.reference_videos = self.reference_videos[-200:]
        self._save(self._ref, self.reference_videos)

        # Update platform profile
        self._update_platform_profile(dna)
        self.logger.info(f"Reference video stored: {dna.get('filename','?')}")

    def get_reference_videos(self, platform: str = None) -> List[Dict]:
        """Get all reference videos, optionally filtered by platform."""
        if platform:
            return [r for r in self.reference_videos
                    if r.get("platform", "").lower() == platform.lower()]
        return self.reference_videos

    def _update_platform_profile(self, dna: Dict):
        """
        Aggregate all reference videos for a platform into a
        single learned profile that gets injected into prompts.
        """
        platform = dna.get("platform", "general").lower()
        refs     = [r for r in self.reference_videos
                    if r.get("platform", "").lower() == platform]

        if not refs:
            return

        # Compute averages
        avg_dur    = sum(r.get("duration", 30)         for r in refs) / len(refs)
        avg_scenes = sum(r.get("scene_count", 5)       for r in refs) / len(refs)
        avg_pace   = sum(r.get("avg_scene_duration",5) for r in refs) / len(refs)

        # Most common values
        def most_common(lst):
            if not lst: return "unknown"
            return max(set(lst), key=lst.count)

        hook_styles   = [r.get("hook_style","")      for r in refs if r.get("hook_style")]
        emotions      = [r.get("detected_emotion","") for r in refs if r.get("detected_emotion")]
        content_types = [r.get("content_type","")    for r in refs if r.get("content_type")]
        pacing_styles = [r.get("pacing_style","")    for r in refs if r.get("pacing_style")]
        nar_styles    = [r.get("narration_style","") for r in refs if r.get("narration_style")]
        visual_tones  = [r.get("visual_tone","")     for r in refs if r.get("visual_tone")]

        # Collect all replication tips
        tips = [r.get("replication_tip","") for r in refs if r.get("replication_tip")]
        tips = list(set(tips))[:5]  # unique, max 5

        self.platform_profiles[platform] = {
            "platform":           platform,
            "reference_count":    len(refs),
            "updated_at":         datetime.now().isoformat(),
            # Learned metrics
            "avg_duration":       round(avg_dur, 1),
            "avg_scene_count":    round(avg_scenes, 1),
            "avg_scene_duration": round(avg_pace, 1),
            # Learned styles
            "dominant_hook_style":    most_common(hook_styles),
            "dominant_emotion":       most_common(emotions),
            "dominant_content_type":  most_common(content_types),
            "dominant_pacing":        most_common(pacing_styles),
            "dominant_narration":     most_common(nar_styles),
            "dominant_visual_tone":   most_common(visual_tones),
            # All observed variations
            "hook_styles_seen":   list(set(hook_styles)),
            "emotions_seen":      list(set(emotions)),
            # Replication tips
            "replication_tips":   tips,
        }

        self._save(self._plat, self.platform_profiles)
        self.logger.info(f"Platform profile updated: {platform} ({len(refs)} videos)")

    def get_platform_profile(self, platform: str) -> Optional[Dict]:
        return self.platform_profiles.get(platform.lower())

    def get_platform_context(self, platform: str) -> str:
        """
        Generate a prompt injection block from the learned platform profile.
        This is what gets injected into every story generation prompt.
        """
        profile = self.get_platform_profile(platform.lower())
        if not profile:
            return ""

        n    = profile.get("reference_count", 0)
        tips = profile.get("replication_tips", [])
        tip_lines = "\n".join(f"    • {t}" for t in tips[:3]) if tips else "    • None yet"

        return f"""
=== LEARNED FROM {n} REFERENCE {platform.upper()} VIDEOS ===

TARGET METRICS (match these exactly):
  • Duration:         {profile['avg_duration']}s
  • Scene count:      {profile['avg_scene_count']} scenes
  • Avg scene length: {profile['avg_scene_duration']}s per scene

DOMINANT STYLE (replicate this):
  • Hook style:    {profile['dominant_hook_style']}
  • Emotion:       {profile['dominant_emotion']}
  • Content type:  {profile['dominant_content_type']}
  • Pacing:        {profile['dominant_pacing']}
  • Narration:     {profile['dominant_narration']}
  • Visual tone:   {profile['dominant_visual_tone']}

REPLICATION TIPS (from top-performing videos):
{tip_lines}

YOU MUST match the duration, scene count, and dominant style above.
=== END REFERENCE LEARNING ===
"""

    # ------------------------------------------------------------------ #
    # Standard pattern storage (unchanged from v4)                        #
    # ------------------------------------------------------------------ #

    def record_success(self, story_json: Dict, degraded: bool = False):
        try:
            p = self._extract(story_json)
            if not p:
                return
            h = p["hash"]
            if not any(x.get("hash") == h for x in self.successful_patterns):
                p["degraded"] = degraded
                self.successful_patterns.append(p)
                self.successful_patterns = self.successful_patterns[-200:]
                self._save(self._sp, self.successful_patterns)
        except Exception as e:
            self.logger.error(f"record_success: {e}")

    def record_failure(self, story_json: Optional[Dict], error: str):
        try:
            p = self._extract(story_json) if story_json else {
                "error": error[:100], "ts": datetime.now().isoformat()
            }
            if story_json:
                p["error"] = error[:200]
            self.failed_patterns.append(p)
            self.failed_patterns = self.failed_patterns[-100:]
            self._save(self._fp, self.failed_patterns)
        except Exception as e:
            self.logger.error(f"record_failure: {e}")

    def record_run(self, run_id: str, story_json, status: str):
        try:
            self.runs[run_id] = {
                "story": story_json, "status": status,
                "ts": datetime.now().isoformat(), "feedback": None,
            }
            if len(self.runs) > 1000:
                oldest = sorted(self.runs, key=lambda k: self.runs[k].get("ts", ""))
                for k in oldest[:-1000]:
                    del self.runs[k]
            self._save(self._run, self.runs)
        except Exception as e:
            self.logger.error(f"record_run: {e}")

    def record_feedback(self, run_id: str, feedback: Dict):
        try:
            self.feedback_log[run_id] = {
                **feedback, "ts": datetime.now().isoformat()
            }
            if run_id in self.runs:
                self.runs[run_id]["feedback"] = feedback
            self._save(self._fb, self.feedback_log)
            self._save(self._run, self.runs)
            self._learn(run_id, feedback)
        except Exception as e:
            self.logger.error(f"record_feedback: {e}")

    def _learn(self, run_id: str, feedback: Dict):
        try:
            story  = self.runs.get(run_id, {}).get("story", {})
            rating = feedback.get("rating", 0)
            if not rating:
                return
            h = self._hash(story)
            if rating >= 4:
                for p in self.successful_patterns:
                    if p.get("hash") == h:
                        n = p.get("feedback_count", 0)
                        p["avg_rating"]     = (p.get("avg_rating", 0) * n + rating) / (n + 1)
                        p["feedback_count"] = n + 1
                self._save(self._sp, self.successful_patterns)
            elif rating <= 2:
                p = self._extract(story)
                if p:
                    p["avoid"] = True; p["rating"] = rating
                    self.failed_patterns.append(p)
                    self.failed_patterns = self.failed_patterns[-100:]
                    self._save(self._fp, self.failed_patterns)
        except Exception as e:
            self.logger.error(f"_learn: {e}")

    def get_learning_context(self, platform: str = "general") -> str:
        """Full learning context: platform profile + pattern history."""
        parts = []

        # Platform-specific learning (most important)
        platform_ctx = self.get_platform_context(platform)
        if platform_ctx:
            parts.append(platform_ctx)

        # Pattern history
        if self.successful_patterns:
            parts.append("SUCCESSFUL VIDEO PATTERNS (sorted by rating):")
            rated = sorted(self.successful_patterns,
                           key=lambda p: p.get("avg_rating", 0), reverse=True)[:5]
            for p in rated:
                tag = f" [⭐{p['avg_rating']:.1f}]" if p.get("avg_rating") else ""
                parts.append(
                    f"  • {p.get('theme','')[:50]} | "
                    f"{p.get('target_emotion','')} | "
                    f"{p.get('scene_count',0)} scenes{tag}"
                )

        if self.failed_patterns:
            avoids = [p for p in self.failed_patterns if p.get("avoid")][:3]
            if avoids:
                parts.append("AVOID THESE (rated poorly):")
                for p in avoids:
                    parts.append(f"  ✗ {p.get('theme','')[:40]}")

        return "\n".join(parts) if parts else ""

    def get_stats(self) -> Dict:
        return {
            "successful_patterns": len(self.successful_patterns),
            "failed_patterns":     len(self.failed_patterns),
            "feedback_entries":    len(self.feedback_log),
            "total_runs":          len(self.runs),
            "reference_videos":    len(self.reference_videos),
            "platform_profiles":   list(self.platform_profiles.keys()),
        }

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _load(self, path: Path, default):
        if path.exists():
            try:
                with open(path, encoding='utf-8') as f:
                    return json.load(f)
            except json.JSONDecodeError:
                shutil.copy2(path, path.with_suffix('.corrupted.json'))
            except Exception as e:
                self.logger.error(f"Load {path}: {e}")
        return default

    def _save(self, path: Path, data):
        try:
            if path.exists():
                shutil.copy2(path, path.with_suffix('.bak'))
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.logger.error(f"Save {path}: {e}")

    def _hash(self, sj: Dict) -> str:
        if not sj:
            return ""
        key = json.dumps({
            "theme":          sj.get("theme",""),
            "target_emotion": sj.get("target_emotion",""),
            "scene_count":    len(sj.get("scenes",[])),
        }, sort_keys=True)
        return hashlib.md5(key.encode()).hexdigest()

    def _extract(self, sj: Dict) -> Dict:
        if not sj:
            return {}
        return {
            "hash":             self._hash(sj),
            "theme":            sj.get("theme",""),
            "target_emotion":   sj.get("target_emotion",""),
            "duration_seconds": sj.get("duration_seconds", 30),
            "scene_count":      len(sj.get("scenes",[])),
            "platform":         sj.get("platform","general"),
            "ts":               datetime.now().isoformat(),
        }
