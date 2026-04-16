# ai_video_agent/client_profile.py
"""
Client Profile System — the identity layer of the agent.

Each client gets a profile file (YAML or JSON) that contains:
  - Business info (name, niche, offer, USP)
  - Target audience (demographics, pain points, desires)
  - Brand voice (tone, style, words to use/avoid)
  - Platform settings (which platforms, posting schedule)
  - Competitors to learn from
  - API credentials (per client)
  - Content pillars (topic categories that rotate)

The agent reads this file and every single piece of content —
scripts, blog posts, captions, podcast episodes — is shaped by it.

One agent, unlimited clients. Each completely isolated.
"""

import json
import yaml
import logging
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime


# ── Default profile template ──────────────────────────────────────────
# This is what a blank profile looks like.
# Copy this, fill it in for each client.
DEFAULT_PROFILE = {
    "client": {
        "id":           "client_001",
        "name":         "Your Business Name",
        "industry":     "your industry",
        "website":      "https://yourwebsite.com",
        "location":     "Your City, Country",
        "founded":      2020,
    },
    "offer": {
        "primary_offer":     "What you sell / your main service",
        "price_range":       "$XXX - $XXXX",
        "delivery_method":   "online / in-person / hybrid",
        "transformation":    "What client life looks like AFTER buying",
        "usp":               "What makes you different from everyone else",
        "guarantee":         "Any guarantee or risk reversal you offer",
        "cta_link":          "https://yourlink.com/book",
        "cta_text":          "Book a free call",
    },
    "audience": {
        "age_range":         "25-45",
        "gender":            "all",
        "location":          "global / specific country",
        "income_level":      "middle to upper",
        "pain_points": [
            "Main problem they have",
            "Second frustration they feel",
            "Fear that holds them back",
        ],
        "desires": [
            "What they deeply want",
            "The outcome they're chasing",
            "How they want to feel",
        ],
        "objections": [
            "Why they hesitate to buy",
            "What makes them doubt",
        ],
        "awareness_level":   "problem-aware",  # unaware/problem-aware/solution-aware/product-aware
    },
    "brand_voice": {
        "tone":              "professional yet approachable",
        "style":             "storytelling with data",
        "personality":       "expert friend who tells it straight",
        "words_to_use":      ["proven", "results", "transform", "system"],
        "words_to_avoid":    ["guru", "hack", "secret", "crush it"],
        "content_pillars": [
            "Educational — teach something valuable",
            "Inspirational — story or mindset shift",
            "Behind the scenes — build trust",
            "Social proof — results and testimonials",
            "Direct offer — promote the service",
        ],
        "hook_formula":      "bold-claim",  # bold-claim/question/shocking-stat/story/how-to
        "posting_frequency": "daily",
    },
    "platforms": {
        "instagram":  {"active": True,  "account": "@handle"},
        "youtube":    {"active": True,  "account": "Channel Name"},
        "tiktok":     {"active": True,  "account": "@handle"},
        "pinterest":  {"active": True,  "account": "@handle"},
        "facebook":   {"active": True,  "account": "Page Name"},
        "linkedin":   {"active": True,  "account": "Profile/Company"},
        "twitter":    {"active": True,  "account": "@handle"},
        "blog":       {"active": True,  "url": "https://yoursite.com/blog"},
        "podcast":    {"active": False, "show_name": "Your Show Name"},
        "spotify":    {"active": False, "rss_url": ""},
    },
    "api_keys": {
        "replicate_api_token":  "",
        "elevenlabs_api_key":   "",
        "elevenlabs_voice_id":  "TxGEqnHWrfWFTfGW9XjX",
        "instagram_token":      "",
        "instagram_account_id": "",
        "facebook_token":       "",
        "facebook_page_id":     "",
        "youtube_credentials":  "",
        "linkedin_token":       "",
        "twitter_bearer":       "",
        "pinterest_token":      "",
        "wordpress_url":        "",
        "wordpress_user":       "",
        "wordpress_password":   "",
        "telegram_bot_token":   "",
    },
    "learning": {
        "reference_video_dir":  "clients/client_001/reference_videos",
        "memory_dir":           "clients/client_001/memory",
        "competitor_channels": [
            "Competitor or creator name to learn from",
        ],
        "style_preset":         "cinematic",
        "voice_name":           "josh",
    },
    "scheduler": {
        "daily_time":   "09:00",
        "timezone":     "UTC",
        "active":       True,
    },
}


class ClientProfile:

    def __init__(self, profile_path: str):
        self.logger  = logging.getLogger(__name__)
        self.path    = Path(profile_path)
        self.data    = self._load(profile_path)
        self.client_id = self.data.get("client", {}).get("id", "unknown")

        self.logger.info(
            f"Client loaded: {self.get('client.name')} | "
            f"ID: {self.client_id} | "
            f"Platforms: {self._active_platforms()}"
        )

    # ------------------------------------------------------------------ #
    # Load                                                                 #
    # ------------------------------------------------------------------ #

    def _load(self, path: str) -> Dict:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Client profile not found: {path}")

        suffix = p.suffix.lower()
        with open(p, encoding='utf-8') as f:
            if suffix in ('.yaml', '.yml'):
                return yaml.safe_load(f)
            elif suffix == '.json':
                return json.load(f)
            else:
                raise ValueError(f"Profile must be .yaml or .json, got: {suffix}")

    # ------------------------------------------------------------------ #
    # Access helpers                                                       #
    # ------------------------------------------------------------------ #

    def get(self, dotpath: str, default=None):
        """Get value by dot-notation path e.g. 'offer.primary_offer'"""
        parts = dotpath.split('.')
        val   = self.data
        for part in parts:
            if isinstance(val, dict):
                val = val.get(part)
            else:
                return default
            if val is None:
                return default
        return val

    def flat_config(self) -> Dict:
        """
        Returns a flat dict suitable for passing to all agent components.
        Merges api_keys, learning settings, and platform info.
        """
        cfg = {}

        # API keys
        cfg.update(self.get('api_keys', {}))

        # Learning / style
        learning = self.get('learning', {})
        cfg['output_dir']      = f"clients/{self.client_id}/outputs"
        cfg['memory_dir']      = learning.get('memory_dir', f"clients/{self.client_id}/memory")
        cfg['style_preset']    = learning.get('style_preset', 'cinematic')
        cfg['voice_name']      = learning.get('voice_name', 'josh')
        cfg['ollama_model']    = 'llama3.1:8b'
        cfg['api_base']        = 'http://localhost:11434/api/generate'
        cfg['max_tokens']      = 1024
        cfg['temperature']     = 0.7
        cfg['sfx_dir']         = 'assets/sfx'
        cfg['music_dir']       = 'assets/music'
        cfg['ffmpeg_path']     = 'C:/ffmpeg-8.0.1-full_build/bin/ffmpeg.exe'
        cfg['ffprobe_path']    = 'C:/ffmpeg-8.0.1-full_build/bin/ffprobe.exe'
        cfg['piper_path']      = 'C:/piper/piper.exe'
        cfg['model_path']      = 'C:/piper/models/en_US-bryce-medium.onnx'

        # Content profile (what Ollama uses)
        cfg['content_niche']    = self.get('client.industry', 'general')
        cfg['target_audience']  = self._audience_summary()
        cfg['content_tone']     = self.get('brand_voice.tone', 'professional')
        cfg['content_style']    = self.get('brand_voice.style', 'storytelling')

        # Scheduler
        cfg['daily_time'] = self.get('scheduler.daily_time', '09:00')
        cfg['bot_token']  = self.get('api_keys.telegram_bot_token', '')

        return cfg

    # ------------------------------------------------------------------ #
    # Prompt injection                                                     #
    # ------------------------------------------------------------------ #

    def get_master_prompt_block(self) -> str:
        """
        The complete identity block injected into EVERY prompt.
        This is what makes every piece of content sound like this specific client.
        """
        pain_points = "\n".join(
            f"    - {p}" for p in self.get('audience.pain_points', [])
        )
        desires = "\n".join(
            f"    - {d}" for d in self.get('audience.desires', [])
        )
        objections = "\n".join(
            f"    - {o}" for o in self.get('audience.objections', [])
        )
        pillars = "\n".join(
            f"    - {p}" for p in self.get('brand_voice.content_pillars', [])
        )
        use_words  = ", ".join(self.get('brand_voice.words_to_use', []))
        avoid_words = ", ".join(self.get('brand_voice.words_to_avoid', []))

        return f"""
╔══════════════════════════════════════════════════════════════╗
║                    CLIENT IDENTITY                           ║
╚══════════════════════════════════════════════════════════════╝

BUSINESS:
  Name:        {self.get('client.name')}
  Industry:    {self.get('client.industry')}
  Website:     {self.get('client.website')}

OFFER:
  What we sell:      {self.get('offer.primary_offer')}
  Price range:       {self.get('offer.price_range')}
  Transformation:    {self.get('offer.transformation')}
  USP:               {self.get('offer.usp')}
  Guarantee:         {self.get('offer.guarantee')}
  CTA:               {self.get('offer.cta_text')} → {self.get('offer.cta_link')}

TARGET AUDIENCE:
  Age / Gender:  {self.get('audience.age_range')} / {self.get('audience.gender')}
  Location:      {self.get('audience.location')}
  Pain points:
{pain_points}
  Desires:
{desires}
  Objections:
{objections}
  Awareness:     {self.get('audience.awareness_level')}

BRAND VOICE:
  Tone:          {self.get('brand_voice.tone')}
  Style:         {self.get('brand_voice.style')}
  Personality:   {self.get('brand_voice.personality')}
  Words to USE:  {use_words}
  Words to AVOID: {avoid_words}
  Hook formula:  {self.get('brand_voice.hook_formula')}

CONTENT PILLARS (rotate through these):
{pillars}

EVERY piece of content MUST:
  1. Speak directly to the pain points and desires above
  2. Use the brand voice and tone above
  3. End with or reference the CTA
  4. Sound like: {self.get('brand_voice.personality')}
  5. Never use these words: {avoid_words}
╔══════════════════════════════════════════════════════════════╝
"""

    def get_platform_cta(self, platform: str) -> str:
        """Platform-specific CTA adapted from the offer."""
        base_cta  = self.get('offer.cta_text', 'Learn more')
        base_link = self.get('offer.cta_link', '')
        ctas = {
            "instagram": f"{base_cta} — link in bio",
            "youtube":   f"{base_cta} — link in description",
            "tiktok":    f"{base_cta} — link in bio",
            "pinterest": f"{base_cta} — link below",
            "facebook":  f"{base_cta} — {base_link}",
            "linkedin":  f"{base_cta} — {base_link}",
            "twitter":   f"{base_cta} 👇 {base_link}",
            "blog":      f"{base_cta} → {base_link}",
            "podcast":   f"{base_cta} at {base_link}",
        }
        return ctas.get(platform, f"{base_cta} — {base_link}")

    def get_next_content_pillar(self, day_number: int = None) -> str:
        """Rotate through content pillars by day."""
        pillars = self.get('brand_voice.content_pillars', [])
        if not pillars:
            return "Educational"
        if day_number is None:
            from datetime import datetime
            day_number = datetime.now().timetuple().tm_yday
        return pillars[day_number % len(pillars)]

    # ------------------------------------------------------------------ #
    # Platform helpers                                                     #
    # ------------------------------------------------------------------ #

    def _active_platforms(self) -> List[str]:
        platforms = self.get('platforms', {})
        return [p for p, cfg in platforms.items()
                if isinstance(cfg, dict) and cfg.get('active', False)]

    def active_platforms(self) -> List[str]:
        return self._active_platforms()

    def is_platform_active(self, platform: str) -> bool:
        return bool(self.get(f'platforms.{platform}.active', False))

    # ------------------------------------------------------------------ #
    # Audience summary                                                     #
    # ------------------------------------------------------------------ #

    def _audience_summary(self) -> str:
        age  = self.get('audience.age_range', 'adults')
        loc  = self.get('audience.location', 'global')
        pain = self.get('audience.pain_points', [])
        pain_str = pain[0] if pain else 'general problems'
        return f"{age} in {loc} struggling with {pain_str}"

    # ------------------------------------------------------------------ #
    # Validation                                                           #
    # ------------------------------------------------------------------ #

    def validate(self) -> List[str]:
        """Check profile is complete enough to use. Returns list of warnings."""
        warnings = []
        required = [
            ('client.name',          'Business name missing'),
            ('offer.primary_offer',  'Primary offer not defined'),
            ('offer.cta_link',       'CTA link missing — leads have nowhere to go'),
            ('audience.pain_points', 'Audience pain points not defined'),
            ('brand_voice.tone',     'Brand voice tone not set'),
        ]
        for dotpath, msg in required:
            val = self.get(dotpath)
            if not val or val == DEFAULT_PROFILE.get(dotpath.split('.')[0], {}).get(dotpath.split('.')[1], ''):
                warnings.append(f"⚠️  {msg}")

        api_keys = self.get('api_keys', {})
        if not api_keys.get('replicate_api_token'):
            warnings.append("⚠️  No Replicate token — will use placeholder images")
        if not api_keys.get('elevenlabs_api_key'):
            warnings.append("⚠️  No ElevenLabs key — will use Piper TTS")

        return warnings


class ClientManager:
    """
    Manages multiple client profiles.
    One agent, many clients — each isolated with their own
    memory, reference videos, outputs, and API keys.
    """

    def __init__(self, clients_dir: str = "clients"):
        self.logger      = logging.getLogger(__name__)
        self.clients_dir = Path(clients_dir)
        self.clients_dir.mkdir(exist_ok=True)
        self._profiles: Dict[str, ClientProfile] = {}

    def load_client(self, profile_path: str) -> ClientProfile:
        profile = ClientProfile(profile_path)
        self._profiles[profile.client_id] = profile
        self._setup_client_dirs(profile)
        return profile

    def load_all(self) -> Dict[str, ClientProfile]:
        """Load every .yaml profile in the clients/ directory."""
        for f in self.clients_dir.rglob("*.yaml"):
            if f.name != "template.yaml":
                try:
                    p = self.load_client(str(f))
                    self.logger.info(f"Loaded: {p.get('client.name')}")
                except Exception as e:
                    self.logger.error(f"Failed to load {f}: {e}")
        return self._profiles

    def get_client(self, client_id: str) -> Optional[ClientProfile]:
        return self._profiles.get(client_id)

    def list_clients(self) -> List[Dict]:
        return [
            {
                "id":        p.client_id,
                "name":      p.get('client.name'),
                "industry":  p.get('client.industry'),
                "platforms": p.active_platforms(),
            }
            for p in self._profiles.values()
        ]

    def _setup_client_dirs(self, profile: ClientProfile):
        """Create all necessary directories for a client."""
        cid = profile.client_id
        dirs = [
            f"clients/{cid}/memory",
            f"clients/{cid}/outputs/videos",
            f"clients/{cid}/outputs/images",
            f"clients/{cid}/outputs/audio",
            f"clients/{cid}/outputs/daily",
            f"clients/{cid}/reference_videos/instagram",
            f"clients/{cid}/reference_videos/youtube",
            f"clients/{cid}/reference_videos/tiktok",
            f"clients/{cid}/reference_videos/pinterest",
            f"clients/{cid}/reference_videos/facebook",
            f"clients/{cid}/reference_videos/linkedin",
            f"clients/{cid}/reference_videos/twitter",
            f"clients/{cid}/reference_videos/blog",
        ]
        for d in dirs:
            Path(d).mkdir(parents=True, exist_ok=True)

        # Initialize memory files
        import json
        memory_dir = Path(f"clients/{cid}/memory")
        for fname, default in [
            ("successful_patterns.json", []),
            ("failed_patterns.json",     []),
            ("feedback.json",            {}),
            ("runs.json",                {}),
            ("reference_videos.json",    []),
            ("platform_profiles.json",   {}),
        ]:
            fpath = memory_dir / fname
            if not fpath.exists():
                with open(fpath, 'w') as f:
                    json.dump(default, f)


def create_template(output_path: str = "clients/template.yaml"):
    """Generate a blank client profile template."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        yaml.dump(DEFAULT_PROFILE, f,
                  default_flow_style=False,
                  allow_unicode=True,
                  sort_keys=False)
    print(f"Template created: {output_path}")
    print("Fill it in for each client, save as clients/CLIENT_NAME.yaml")
    return output_path
