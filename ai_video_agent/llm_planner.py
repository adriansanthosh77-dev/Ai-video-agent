# ai_video_agent/llm_planner.py
"""
LLM Planner v6 — Client-profile-aware content generation.
Every prompt shaped by client identity, offer, audience, brand voice.
Generates: video scripts, blog posts, podcast scripts, social captions.
"""

import json
import re
import time
import logging
import requests
from typing import Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from .client_profile import ClientProfile

PLATFORM_RULES = {
    "instagram": "15-45s, portrait 9:16, hook within 1s, word-by-word captions, strong CTA",
    "youtube":   "30-60s Short or 5-10min long-form, clear value, subscribe CTA",
    "tiktok":    "15-30s, pattern interrupt opening, fast pacing, comment-bait ending",
    "pinterest": "15-60s Idea Pin, inspirational/educational, save-worthy, soft CTA",
    "facebook":  "30-60s Reel, broad audience appeal, share-worthy, link CTA",
    "linkedin":  "60s video + 200-300w post, professional credibility, direct CTA",
    "twitter":   "15s clip + 5-tweet thread, punchy, conversation-starting",
    "blog":      "800-1200 words, SEO-optimized, headers, embedded video, email CTA",
    "podcast":   "5-10 min episode, conversational, deep value, end CTA",
    "general":   "15-60s engaging video, clear message, CTA",
}


class LLMPlanner:

    def __init__(self, config: Dict, memory_system,
                 client_profile=None):
        self.config   = config
        self.memory   = memory_system
        self.profile  = client_profile
        self.logger   = logging.getLogger(__name__)
        self.api_gen  = config.get('api_base',  'http://localhost:11434/api/generate')
        self.api_chat = 'http://localhost:11434/api/chat'

        # Fallbacks if no profile
        self.niche    = config.get('content_niche',   'general')
        self.audience = config.get('target_audience', 'general audience')
        self.tone     = config.get('content_tone',    'engaging')
        self.style    = config.get('content_style',   'storytelling')

    def set_client(self, profile):
        self.profile = profile
        self.logger.info(f"Client: {profile.get('client.name')}")

    # ------------------------------------------------------------------ #
    # Video story plan                                                     #
    # ------------------------------------------------------------------ #

    def generate_story_plan(self, user_prompt: str,
                            extra_hint: str = "",
                            platform: str = "instagram") -> Dict:
        learning = self.memory.get_learning_context(platform)
        prompt   = self._build_video_prompt(user_prompt, learning, extra_hint, platform)
        self.logger.info(f"Generating {platform} story plan…")
        raw   = self._call_ollama(prompt)
        story = json.loads(self._extract_json(raw))
        story["platform"] = platform
        story.setdefault("theme",            user_prompt[:60])
        story.setdefault("hook",             "")
        story.setdefault("target_emotion",   "curious anticipation")
        story.setdefault("duration_seconds", self._default_duration(platform))
        story.setdefault("scenes",           [])
        story.setdefault("cta",              self._platform_cta(platform))
        return story

    # ------------------------------------------------------------------ #
    # Blog post                                                            #
    # ------------------------------------------------------------------ #

    def generate_blog_post(self, topic: str) -> str:
        identity = self._identity_block()
        cta      = self._platform_cta("blog")
        prompt   = f"""{identity}

Write a 900-1100 word SEO-optimized blog post about: "{topic}"

REQUIREMENTS:
- Compelling title with primary keyword
- Hook opening that hits the main pain point immediately
- 3-4 sections with H2 headers
- Practical actionable advice, not theory
- Tone: {self.tone}
- End with strong CTA: "{cta}"
- Naturally include topic keywords 4-6 times
- No fluff — every paragraph earns its place

OUTPUT: full blog post in markdown, ready to publish."""
        return self._call_ollama(prompt, max_tokens=2000)

    # ------------------------------------------------------------------ #
    # Podcast script                                                       #
    # ------------------------------------------------------------------ #

    def generate_podcast_script(self, topic: str) -> str:
        identity = self._identity_block()
        cta      = self._platform_cta("podcast")
        prompt   = f"""{identity}

Write a 5-8 minute podcast episode script about: "{topic}"

STRUCTURE:
- Intro (30s): hook + what listener learns today
- Main content (4-6 min): 3 key points with stories and examples
- Outro (30s): summary + CTA: "{cta}"

TONE: conversational, like talking to a trusted friend
STYLE: {self.style}
Write as natural flowing speech, no bullet points.
Add [PAUSE] where host should breathe.

OUTPUT: full script ready to record."""
        return self._call_ollama(prompt, max_tokens=2500)

    # ------------------------------------------------------------------ #
    # Social captions                                                      #
    # ------------------------------------------------------------------ #

    def generate_captions(self, topic: str, video_script: Dict) -> Dict[str, str]:
        identity  = self._identity_block()
        narration = " ".join(
            s.get("narration_text", "")
            for s in video_script.get("scenes", [])
        )
        prompt = f"""{identity}

Video topic: "{topic}"
Video narration: "{narration[:300]}"

Write captions for each platform. OUTPUT ONLY JSON:
{{
  "instagram": "<caption 150 words max, 3-5 hashtags, CTA>",
  "youtube":   "<description 200 words, keywords, link CTA>",
  "tiktok":    "<punchy 50 words max, trending hashtags>",
  "pinterest": "<keyword-rich 100 words, what viewer learns>",
  "facebook":  "<conversational 100-150 words, question for comments>",
  "linkedin":  "<professional 150-200 words, insight + CTA, 3 hashtags>",
  "twitter":   "<5 tweets separated by | — max 280 chars each>"
}}

Brand voice: {self.tone}
Every caption ends with the appropriate platform CTA."""
        raw = self._call_ollama(prompt, max_tokens=1500)
        try:
            text = raw[raw.find('{'):raw.rfind('}')+1]
            return json.loads(text)
        except Exception:
            return {p: f"{topic} — {self._platform_cta(p)}" for p in PLATFORM_RULES}

    # ------------------------------------------------------------------ #
    # Daily plan                                                           #
    # ------------------------------------------------------------------ #

    def generate_daily_plan(self, topic: str = None) -> Dict:
        identity = self._identity_block()
        pillar   = (self.profile.get_next_content_pillar()
                    if self.profile else "Educational")
        if not topic:
            prompt = f"""{identity}

Today's content pillar: {pillar}

Suggest ONE specific video/content topic for today that:
1. Addresses a real pain point of the target audience
2. Can be turned into content on all platforms
3. Naturally leads to the offer/CTA

Reply with ONE topic sentence only (10-15 words):"""
            topic = self._call_ollama(prompt, max_tokens=50).strip().strip('"')

        return {
            "topic":          topic,
            "content_pillar": pillar,
            "date":           __import__('datetime').datetime.now().strftime("%Y-%m-%d"),
            "platforms": {
                p: {"active": self.profile.is_platform_active(p) if self.profile else True,
                    "cta":    self._platform_cta(p)}
                for p in PLATFORM_RULES.keys()
            }
        }

    # ------------------------------------------------------------------ #
    # Chat + intent                                                        #
    # ------------------------------------------------------------------ #

    def get_chat_response(self, messages: list) -> str:
        identity = self._identity_block(short=True)
        sys_msg  = {"role": "system",
                    "content": f"You manage content for {self._client_name()}.\n{identity}"}
        try:
            r = requests.post(
                self.api_chat,
                json={"model":    self.config['ollama_model'],
                      "messages": [sys_msg] + messages, "stream": False,
                      "options":  {"temperature": 0.7}},
                timeout=30,
            )
            r.raise_for_status()
            return r.json().get('message', {}).get('content', '')
        except Exception as e:
            return f"⚠️ Error: {e}"

    def detect_video_intent(self, msg: str) -> bool:
        try:
            r = requests.post(
                self.api_chat,
                json={"model": self.config['ollama_model'],
                      "messages": [
                          {"role": "system", "content": "Reply YES or NO only. Does the user want a video created?"},
                          {"role": "user",   "content": msg},
                      ], "stream": False, "options": {"temperature": 0.0}},
                timeout=10,
            )
            r.raise_for_status()
            return r.json().get('message',{}).get('content','').strip().upper().startswith("YES")
        except Exception:
            return False

    def detect_platform(self, msg: str) -> str:
        for p in ("instagram","youtube","pinterest","tiktok",
                  "facebook","linkedin","twitter","blog","podcast"):
            if p in msg.lower():
                return p
        return "instagram"

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _identity_block(self, short: bool = False) -> str:
        if self.profile:
            return self.profile.get_master_prompt_block() if not short else (
                f"Business: {self.profile.get('client.name')}\n"
                f"Offer: {self.profile.get('offer.primary_offer')}\n"
                f"Tone: {self.profile.get('brand_voice.tone')}"
            )
        return f"Niche: {self.niche}\nAudience: {self.audience}\nTone: {self.tone}"

    def _platform_cta(self, platform: str) -> str:
        if self.profile:
            return self.profile.get_platform_cta(platform)
        return {"instagram":"Follow for more.","youtube":"Subscribe.",
                "tiktok":"Follow for tips.","pinterest":"Save this.",
                "facebook":"Like and share.","linkedin":"Connect with me.",
                "twitter":"Follow for more.","blog":"Read more.",
                "podcast":"Subscribe to the show."}.get(platform, "Learn more.")

    def _client_name(self) -> str:
        return self.profile.get('client.name', 'this business') if self.profile else 'this business'

    def _best_example(self, platform: str) -> Optional[Dict]:
        try:
            ps    = [p for p in self.memory.successful_patterns
                     if p.get("platform","").lower() == platform.lower()]
            if not ps: ps = self.memory.successful_patterns
            rated = [p for p in ps if p.get("avg_rating",0) >= 4] or ps
            if not rated: return None
            best  = max(rated, key=lambda p: p.get("avg_rating",0))
            return {k: best.get(k) for k in ("theme","target_emotion","duration_seconds","scene_count")}
        except Exception:
            return None

    def _build_video_prompt(self, user_prompt: str, learning: str,
                            extra_hint: str, platform: str) -> str:
        identity     = self._identity_block()
        platform_rule = PLATFORM_RULES.get(platform, PLATFORM_RULES["general"])
        best         = self._best_example(platform)
        dur_range    = self._duration_range(platform)
        cta          = self._platform_cta(platform)

        system = f"""{identity}

Writing for: {platform.upper()} — {platform_rule}

OUTPUT ONLY valid JSON. No markdown. No explanation.

SCHEMA:
{{
  "theme":            "<specific concrete theme>",
  "hook":             "<opening hook, 6-10 words>",
  "target_emotion":   "<compound emotion>",
  "duration_seconds": <integer {dur_range}>,
  "platform":         "{platform}",
  "scenes": [
    {{
      "scene_id":       <integer from 1>,
      "narration_text": "<12-25 words, speaks to audience pain/desire>",
      "image_prompt":   "<photorealistic visual matching narration>",
      "duration":       <integer seconds>
    }}
  ],
  "cta": "{cta}"
}}

RULES: durations sum exactly | scene 1 = hook | narration addresses pain points | compound emotion only"""

        parts = [system, f"TOPIC: {user_prompt}"]
        if learning:
            parts.append("LEARNED STYLE:\n" + learning)
        if best:
            parts.append("BEST EXAMPLE:\n" + json.dumps(best, indent=2))
        if extra_hint:
            parts.append(extra_hint)
        parts.append("OUTPUT ONLY THE JSON:")
        return "\n\n".join(parts)

    def _default_duration(self, p: str) -> int:
        return {"instagram":30,"youtube":45,"tiktok":20,"pinterest":30,
                "facebook":30,"linkedin":45,"twitter":15}.get(p, 30)

    def _duration_range(self, p: str) -> str:
        return {"instagram":"15-45","youtube":"30-60","tiktok":"15-30",
                "pinterest":"15-45","facebook":"20-60","linkedin":"30-60",
                "twitter":"10-20"}.get(p, "15-60")

    def _call_ollama(self, prompt: str, retries: int = 3, max_tokens: int = None) -> str:
        payload = {
            "model":  self.config['ollama_model'],
            "prompt": prompt, "stream": False,
            "options": {
                "num_predict":    max_tokens or self.config.get('max_tokens', 1024),
                "temperature":    self.config.get('temperature', 0.7),
                "top_p":          0.9, "repeat_penalty": 1.1,
            },
        }
        for attempt in range(retries):
            try:
                r = requests.post(self.api_gen, json=payload, timeout=180)
                r.raise_for_status()
                return r.json().get('response', '').strip()
            except requests.exceptions.Timeout:
                if attempt < retries - 1: time.sleep(2)
                else: raise RuntimeError("Ollama timed out")
            except Exception as e:
                if attempt < retries - 1: time.sleep(2)
                else: raise RuntimeError(f"Ollama: {e}")

    def _extract_json(self, text: str) -> str:
        text  = re.sub(r'```json\s*', '', text)
        text  = re.sub(r'```\s*',     '', text)
        start = text.find('{'); end = text.rfind('}')+1
        if start != -1 and end > start:
            return text[start:end]
        raise RuntimeError("No JSON in Ollama response")
