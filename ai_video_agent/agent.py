# ai_video_agent/agent.py  — v6 multi-client
import asyncio, logging, uuid
from pathlib import Path
from typing import Dict, List, Optional, Callable
import yaml

from .memory_system   import MemorySystem
from .llm_planner     import LLMPlanner
from .story_validator import StoryValidator
from .image_generator import ImageGenerator
from .audio_generator import AudioGenerator
from .video_assembler import VideoAssembler
from .video_analyzer  import VideoAnalyzer
from .client_profile  import ClientProfile, ClientManager


def _load_config(path="config.yaml") -> Dict:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    flat = {}
    for v in raw.values():
        if isinstance(v, dict): flat.update(v)
    flat.update(raw)
    return flat


class VideoAgent:

    def __init__(self, config_path="config.yaml",
                 client_profile_path: Optional[str] = None):
        self.config         = _load_config(config_path)
        self.logger         = logging.getLogger(__name__)
        self.client_manager = ClientManager("clients")
        self.active_client: Optional[ClientProfile] = None

        # Load client profile if given
        if client_profile_path:
            self.load_client(client_profile_path)
            cfg = self.active_client.flat_config()
            self.config.update(cfg)

        # Core components
        self.memory    = MemorySystem(self.config.get("memory_dir", "memory"))
        self.llm       = LLMPlanner(self.config, self.memory, self.active_client)
        self.validator = StoryValidator()
        self.images    = ImageGenerator(self.config)
        self.audio     = AudioGenerator(self.config)
        self.video     = VideoAssembler(self.config)
        self.analyzer  = VideoAnalyzer(self.config, self.memory, self.llm)

        self._validate_installation()

    # ------------------------------------------------------------------ #
    # Client management                                                    #
    # ------------------------------------------------------------------ #

    def load_client(self, profile_path: str) -> ClientProfile:
        profile = self.client_manager.load_client(profile_path)
        self.active_client = profile
        cfg = profile.flat_config()
        self.config.update(cfg)

        # Reinitialize components with client config
        if hasattr(self, 'memory'):
            self.memory = MemorySystem(cfg.get("memory_dir", "memory"))
        if hasattr(self, 'llm'):
            self.llm.set_client(profile)
            self.llm.memory = self.memory
        if hasattr(self, 'images'):
            self.images = ImageGenerator(cfg)
        if hasattr(self, 'audio'):
            self.audio  = AudioGenerator(cfg)

        # Validate profile
        warnings = profile.validate()
        for w in warnings:
            self.logger.warning(w)

        self.logger.info(f"Active client: {profile.get('client.name')}")
        return profile

    def load_all_clients(self) -> Dict[str, ClientProfile]:
        return self.client_manager.load_all()

    def list_clients(self) -> List[Dict]:
        return self.client_manager.list_clients()

    # ------------------------------------------------------------------ #
    # Reference learning                                                   #
    # ------------------------------------------------------------------ #

    def learn_from_video(self, video_path: str,
                         platform: str = "instagram",
                         user_notes: str = "") -> Dict:
        return self.analyzer.analyze_video(video_path, platform, user_notes)

    def learn_from_folder(self, folder_path: str,
                          platform: str = "instagram") -> List[Dict]:
        folder = Path(folder_path)
        videos = []
        for ext in ("*.mp4","*.mov","*.avi","*.mkv","*.webm"):
            videos.extend(folder.glob(ext))
        return self.analyzer.analyze_batch([str(v) for v in videos], platform)

    def get_learning_summary(self) -> str:
        return self.analyzer.get_learning_summary()

    # ------------------------------------------------------------------ #
    # Video creation                                                       #
    # ------------------------------------------------------------------ #

    def create_video(self, prompt: str, platform: str = "instagram",
                     progress_cb: Optional[Callable] = None) -> str:
        run_id = uuid.uuid4().hex[:8]
        self.logger.info(f"[{run_id}] {platform} | {prompt[:50]}")

        def _p(msg):
            self.logger.info(f"[{run_id}] {msg}")
            if progress_cb: progress_cb(msg)

        story = None
        try:
            _p("🧠 Planning story…")
            story = self._plan_with_retries(prompt, platform)
            self.memory.record_run(run_id, story, "started")

            _p("🎨 Generating images…")
            imgs = []
            for scene in story["scenes"]:
                _p(f"  Scene {scene['scene_id']}…")
                imgs.append(self.images.generate(
                    scene["image_prompt"], scene["scene_id"], run_id))

            _p("🎙️ Generating audio…")
            audio = self.audio.generate_from_story(story, run_id)

            _p("🎬 Assembling video…")
            path  = self.video.assemble(imgs, audio, story, run_id)

            self.memory.record_success(story)
            self.memory.record_run(run_id, story, "success")
            _p(f"✅ Done: {path}")
            return path
        except Exception as e:
            self.logger.error(f"[{run_id}] Failed: {e}")
            self.memory.record_failure(story, str(e))
            raise

    async def create_video_async(self, prompt: str, platform: str = "instagram",
                                  progress_cb: Optional[Callable] = None) -> str:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, lambda: self.create_video(prompt, platform, progress_cb))

    # ------------------------------------------------------------------ #
    # Blog / podcast / captions                                            #
    # ------------------------------------------------------------------ #

    def create_blog_post(self, topic: str) -> str:
        self.logger.info(f"Blog post: {topic}")
        return self.llm.generate_blog_post(topic)

    def create_podcast_script(self, topic: str) -> str:
        self.logger.info(f"Podcast script: {topic}")
        return self.llm.generate_podcast_script(topic)

    def create_captions(self, topic: str, video_script: Dict) -> Dict[str, str]:
        return self.llm.generate_captions(topic, video_script)

    # ------------------------------------------------------------------ #
    # Daily batch                                                          #
    # ------------------------------------------------------------------ #

    def create_daily_batch(self, topic: str = None,
                           progress_cb: Optional[Callable] = None) -> Dict:
        plan     = self.llm.generate_daily_plan(topic)
        topic    = plan["topic"]
        results  = {"topic": topic, "videos": {}, "blog": None, "podcast": None}

        if progress_cb: progress_cb(f"📅 Topic: {topic}")

        # Videos for all active platforms
        for platform, cfg in plan["platforms"].items():
            if not cfg.get("active"): continue
            if platform in ("blog", "podcast", "spotify"): continue
            try:
                if progress_cb: progress_cb(f"📱 {platform}…")
                path = self.create_video(topic, platform, progress_cb)
                results["videos"][platform] = path
            except Exception as e:
                results["videos"][platform] = f"ERROR: {e}"

        # Blog post
        if self.active_client and self.active_client.is_platform_active("blog"):
            try:
                if progress_cb: progress_cb("📝 Writing blog post…")
                results["blog"] = self.llm.generate_blog_post(topic)
            except Exception as e:
                results["blog"] = f"ERROR: {e}"

        # Podcast script
        if self.active_client and self.active_client.is_platform_active("podcast"):
            try:
                if progress_cb: progress_cb("🎙️ Writing podcast script…")
                results["podcast"] = self.llm.generate_podcast_script(topic)
            except Exception as e:
                results["podcast"] = f"ERROR: {e}"

        return results

    def record_feedback(self, run_id: str, rating: int, comment: str = ""):
        self.memory.record_feedback(run_id, {"rating": rating, "comment": comment})

    # ------------------------------------------------------------------ #
    # Queue                                                                #
    # ------------------------------------------------------------------ #

    async def start_worker(self):
        self._queue = asyncio.Queue()
        asyncio.create_task(self._worker_loop())

    async def _worker_loop(self):
        while True:
            try:
                job = await self._queue.get()
                await self.create_video_async(
                    job["prompt"], job.get("platform","instagram"), job.get("progress_cb"))
                self._queue.task_done()
            except asyncio.CancelledError: break
            except Exception as e:
                self.logger.error(f"Worker: {e}")

    async def queue_video(self, prompt: str, platform: str,
                          progress_cb=None) -> int:
        if not hasattr(self, '_queue'):
            self._queue = asyncio.Queue()
        await self._queue.put({"prompt":prompt,"platform":platform,"progress_cb":progress_cb})
        return self._queue.qsize()

    # ------------------------------------------------------------------ #
    # Internal                                                             #
    # ------------------------------------------------------------------ #

    def _plan_with_retries(self, prompt: str, platform: str,
                           max_attempts: int = 3) -> Dict:
        hint = ""
        for attempt in range(max_attempts):
            story  = self.llm.generate_story_plan(prompt, hint, platform)
            errors = self.validator.validate(story)
            if not errors: return story
            hint   = "Fix these errors:\n" + "\n".join(f"  - {e}" for e in errors)
            self.logger.warning(f"Attempt {attempt+1} errors: {errors}")
        return story

    def _validate_installation(self):
        import requests as req
        checks = []
        try:
            req.get("http://localhost:11434", timeout=3)
            checks.append("✅ Ollama")
        except Exception:
            checks.append("❌ Ollama (not running)")

        if self.active_client:
            checks.append(f"✅ Client: {self.active_client.get('client.name')}")
            warnings = self.active_client.validate()
            checks.extend(warnings)
        else:
            checks.append("⚠️  No client profile loaded")

        refs = len(self.memory.reference_videos) if hasattr(self, 'memory') else 0
        checks.append(f"📚 Reference videos: {refs}")
        self.logger.info("=== Startup ===\n" + "\n".join(checks))
