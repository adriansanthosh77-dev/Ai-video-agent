# ai_video_agent/story_validator.py
"""
Validator - loosened semantic rules so valid LLM output passes more often.
Still catches genuinely bad plans (missing fields, duration mismatch, etc.)
"""

from typing import Dict, Tuple, List
import logging

class StoryValidator:

    # Emotions that are too generic
    _GENERIC_EMOTIONS = {
        "happy", "sad", "angry", "excited", "scared",
        "good", "bad", "nice", "great", "awesome",
        "mad", "glad", "sick", "tired", "fun",
    }

    def __init__(self):
        self.logger   = logging.getLogger(__name__)
        self.warnings: List[str] = []

    # ------------------------------------------------------------------ #
    # Main entry                                                           #
    # ------------------------------------------------------------------ #

    def validate(self, story_json: Dict) -> Tuple[bool, str]:
        self.warnings = []

        # ── Required top-level fields ───────────────────────────────────
        for field in ("theme", "target_emotion", "duration_seconds", "scenes"):
            if field not in story_json:
                return self._fail(f"Missing required field: '{field}'")

        # ── Theme ───────────────────────────────────────────────────────
        theme = story_json["theme"]
        if not isinstance(theme, str) or len(theme.strip()) < 5:
            return self._fail("'theme' must be a non-empty string (≥5 chars)")

        # ── Emotion ─────────────────────────────────────────────────────
        emotion = story_json["target_emotion"].lower().strip()
        if emotion in self._GENERIC_EMOTIONS:
            return self._fail(
                f"'target_emotion' is too generic ('{emotion}'). "
                f"Use a compound emotion like 'curious anticipation' or 'quiet determination'."
            )

        # ── Duration ────────────────────────────────────────────────────
        dur = story_json["duration_seconds"]
        if not isinstance(dur, (int, float)):
            return self._fail("'duration_seconds' must be a number")
        if not (5 <= dur <= 120):
            return self._fail("'duration_seconds' must be between 5 and 120")

        # ── Scenes list ─────────────────────────────────────────────────
        scenes = story_json["scenes"]
        if not isinstance(scenes, list) or len(scenes) == 0:
            return self._fail("'scenes' must be a non-empty list")
        if len(scenes) > 12:
            self.warnings.append(f"Many scenes ({len(scenes)}); consider fewer for quality")

        total_dur = 0
        seen_ids  = set()

        for i, scene in enumerate(scenes):
            ok, err = self._validate_scene(scene, i, seen_ids)
            if not ok:
                return False, err
            seen_ids.add(scene["scene_id"])
            total_dur += scene["duration"]

        # ── Duration sum ────────────────────────────────────────────────
        if abs(total_dur - dur) > 1.0:          # 1-second tolerance
            return self._fail(
                f"Scene durations sum to {total_dur}s but 'duration_seconds' is {dur}s. "
                f"Adjust scene durations to add up correctly."
            )

        for w in self.warnings:
            self.logger.warning(f"Validation warning: {w}")

        self.logger.info(f"Story validated: {len(scenes)} scenes, {total_dur}s")
        return True, ""

    # ------------------------------------------------------------------ #
    # Scene-level                                                          #
    # ------------------------------------------------------------------ #

    def _validate_scene(self, scene: Dict, index: int,
                        seen_ids: set) -> Tuple[bool, str]:
        label = f"Scene index {index}"

        for field in ("scene_id", "narration_text", "image_prompt", "duration"):
            if field not in scene:
                return False, f"{label}: missing field '{field}'"

        sid = scene["scene_id"]
        if not isinstance(sid, int):
            return False, f"{label}: 'scene_id' must be an integer"
        if sid in seen_ids:
            return False, f"Duplicate scene_id: {sid}"

        narration = scene["narration_text"]
        if not isinstance(narration, str) or len(narration.strip()) < 10:
            return False, f"Scene {sid}: 'narration_text' too short (min 10 chars)"

        image_prompt = scene["image_prompt"]
        if not isinstance(image_prompt, str) or len(image_prompt.strip()) < 10:
            return False, f"Scene {sid}: 'image_prompt' too short (min 10 chars)"

        # Loose alignment: at least one meaningful word must overlap
        if not self._loosely_aligned(narration, image_prompt):
            return False, (
                f"Scene {sid}: 'narration_text' and 'image_prompt' seem unrelated. "
                f"They should describe the same moment."
            )

        d = scene["duration"]
        if not isinstance(d, (int, float)) or d < 1:
            return False, f"Scene {sid}: 'duration' must be a number ≥ 1"
        if d > 30:
            self.warnings.append(f"Scene {sid}: long duration ({d}s)")

        return True, ""

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    _STOPWORDS = {
        "the","a","an","and","or","but","in","on","at","to","for","of",
        "with","by","from","as","is","are","was","were","be","been",
        "being","this","that","these","those","it","its","they","them",
        "their","he","she","his","her","we","our","you","your","i","my",
    }

    def _keywords(self, text: str) -> set:
        return {
            w for w in text.lower().split()
            if w not in self._STOPWORDS and len(w) > 2
        }

    def _loosely_aligned(self, narration: str, image_prompt: str) -> bool:
        kn = self._keywords(narration)
        ki = self._keywords(image_prompt)
        return len(kn & ki) >= 1          # at least one shared keyword

    def _fail(self, msg: str) -> Tuple[bool, str]:
        self.logger.error(f"Validation failed: {msg}")
        return False, msg
