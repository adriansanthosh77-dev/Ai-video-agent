# ai_video_agent/telegram_bot.py — v6 multi-client
"""
Telegram Bot v6 — manages multiple clients.
/client  — switch between clients or create new one
/learn   — upload reference videos for active client
/make    — create video for active client
/daily   — run full daily batch for active client
/status  — active client stats
/clients — list all loaded clients
"""

import asyncio, logging, sqlite3, tempfile
from pathlib import Path
from typing import Dict, Optional
import yaml

from telegram import (Update, InlineKeyboardButton,
                      InlineKeyboardMarkup)
from telegram.ext import (Application, CommandHandler, MessageHandler,
                           CallbackQueryHandler, ContextTypes, filters)
from .agent          import VideoAgent
from .client_profile import ClientProfile, ClientManager, create_template

PLATFORMS = ["instagram","youtube","tiktok","pinterest",
             "facebook","linkedin","twitter","blog","podcast"]
PE = {"instagram":"📸","youtube":"▶️","tiktok":"🎵","pinterest":"📌",
      "facebook":"👥","linkedin":"💼","twitter":"🐦","blog":"📝","podcast":"🎙️"}

WELCOME = """🎬 *AI Video Agent v6 — Multi-Client*

Create content for multiple businesses from one agent.

*Commands:*
/clients  — see all loaded clients
/client   — switch active client
/learn    — upload reference videos to train
/make     — create a video
/daily    — full daily content batch
/status   — what agent has learned
/help     — full command list
"""


class TelegramBot:

    def __init__(self, agent: VideoAgent, config: Dict):
        self.agent   = agent
        self.config  = config
        self.logger  = logging.getLogger(__name__)
        self.db_path = Path("memory/conversations.db")
        self._init_db()
        self.token   = config.get("bot_token","")
        self.allowed = set(str(c) for c in config.get("allowed_chats",[]))
        self.user_state: Dict[int, Dict] = {}

    def run(self):
        if not self.token:
            raise RuntimeError("No bot_token in config.yaml")
        app = Application.builder().token(self.token).build()
        app.add_handler(CommandHandler("start",   self._cmd_start))
        app.add_handler(CommandHandler("clients", self._cmd_clients))
        app.add_handler(CommandHandler("client",  self._cmd_client))
        app.add_handler(CommandHandler("learn",   self._cmd_learn))
        app.add_handler(CommandHandler("make",    self._cmd_make))
        app.add_handler(CommandHandler("daily",   self._cmd_daily))
        app.add_handler(CommandHandler("status",  self._cmd_status))
        app.add_handler(CommandHandler("help",    self._cmd_help))
        app.add_handler(CallbackQueryHandler(self._cb_handler))
        app.add_handler(MessageHandler(
            filters.VIDEO | filters.Document.VIDEO, self._handle_video))
        app.add_handler(MessageHandler(
            filters.Document.FileExtension("yaml") |
            filters.Document.FileExtension("yml"),
            self._handle_profile_upload))
        app.add_handler(MessageHandler(
            filters.TEXT & ~filters.COMMAND, self._handle_text))
        self.logger.info("🤖 Bot started (v6 multi-client)")
        app.run_polling(drop_pending_updates=True)

    # ------------------------------------------------------------------ #
    # Commands                                                             #
    # ------------------------------------------------------------------ #

    async def _cmd_start(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        stats = self.agent.memory.get_stats()
        client_name = self._active_client_name()
        await u.message.reply_text(
            WELCOME +
            f"\n*Active client:* {client_name}\n"
            f"*Reference videos:* {stats['reference_videos']}\n"
            f"*Videos created:* {stats['total_runs']}",
            parse_mode="Markdown")

    async def _cmd_clients(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        clients = self.agent.list_clients()
        if not clients:
            await u.message.reply_text(
                "No clients loaded yet.\n\n"
                "To add a client:\n"
                "1. Fill in a client profile YAML file\n"
                "2. Send it here as a file attachment\n\n"
                "I'll send you a blank template now.")
            await self._send_template(u, ctx)
            return
        lines = ["👥 *Loaded Clients:*\n"]
        for c in clients:
            active = "◉" if c['id'] == self._active_client_id() else "○"
            lines.append(
                f"{active} *{c['name']}*\n"
                f"  {c['industry']} | {', '.join(c['platforms'][:4])}")
        keyboard = [[InlineKeyboardButton(
            f"Switch to {c['name']}", callback_data=f"switch_client_{c['id']}"
        )] for c in clients]
        await u.message.reply_text(
            "\n".join(lines),
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown")

    async def _cmd_client(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        uid = u.effective_user.id
        keyboard = [
            [InlineKeyboardButton("📎 Upload client profile YAML",
                                  callback_data="upload_profile")],
            [InlineKeyboardButton("📄 Get blank template",
                                  callback_data="get_template")],
        ]
        clients = self.agent.list_clients()
        if clients:
            for c in clients:
                keyboard.insert(0, [InlineKeyboardButton(
                    f"{'✅ ' if c['id']==self._active_client_id() else ''}{c['name']}",
                    callback_data=f"switch_client_{c['id']}")])
        await u.message.reply_text(
            "👤 *Client Management*\n\n"
            "Switch between clients or add a new one by uploading a profile YAML.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown")

    async def _cmd_learn(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        uid = u.effective_user.id
        self.user_state[uid] = {"mode": "awaiting_platform_for_learn"}
        keyboard = [[
            InlineKeyboardButton(f"{PE.get(p,'')} {p.title()}",
                                 callback_data=f"learn_platform_{p}")
            for p in PLATFORMS[:3]
        ],[
            InlineKeyboardButton(f"{PE.get(p,'')} {p.title()}",
                                 callback_data=f"learn_platform_{p}")
            for p in PLATFORMS[3:6]
        ],[
            InlineKeyboardButton(f"{PE.get(p,'')} {p.title()}",
                                 callback_data=f"learn_platform_{p}")
            for p in PLATFORMS[6:]
        ]]
        client_name = self._active_client_name()
        await u.message.reply_text(
            f"📚 *Learn from reference videos*\n"
            f"Client: *{client_name}*\n\n"
            f"Which platform are these videos from?",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown")

    async def _cmd_make(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        uid = u.effective_user.id
        self.user_state[uid] = {"mode": "awaiting_platform_for_make"}
        keyboard = [[
            InlineKeyboardButton(f"{PE.get(p,'')} {p.title()}",
                                 callback_data=f"make_platform_{p}")
            for p in PLATFORMS[:3]
        ],[
            InlineKeyboardButton(f"{PE.get(p,'')} {p.title()}",
                                 callback_data=f"make_platform_{p}")
            for p in PLATFORMS[3:6]
        ],[
            InlineKeyboardButton(f"{PE.get(p,'')} {p.title()}",
                                 callback_data=f"make_platform_{p}")
            for p in PLATFORMS[6:]
        ]]
        client_name = self._active_client_name()
        learned = []
        for p in PLATFORMS:
            prof = self.agent.memory.get_platform_profile(p)
            if prof:
                learned.append(f"  {PE.get(p,'')} {p.title()}: {prof['reference_count']} videos ✅")
        extra = ("\n\n*Learned:*\n" + "\n".join(learned)) if learned else ""
        await u.message.reply_text(
            f"🎬 *Create video for {client_name}*{extra}\n\nPick platform:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown")

    async def _cmd_daily(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        uid = u.effective_user.id
        self.user_state[uid] = {"mode": "awaiting_daily_topic"}
        client_name = self._active_client_name()
        profiles    = self.agent.memory.platform_profiles
        if profiles:
            ready = ", ".join(p.title() for p in profiles)
            msg   = (f"📅 *Daily batch for {client_name}*\n\n"
                     f"Platforms ready: *{ready}*\n\n"
                     f"What topic should today's content cover?\n"
                     f"(Or say 'auto' and I'll pick from your content pillars)")
        else:
            msg   = (f"📅 *Daily batch for {client_name}*\n\n"
                     f"⚠️ No platforms learned yet.\n"
                     f"Use /learn to upload reference videos first.")
        keyboard = [[
            InlineKeyboardButton("🎲 Auto-pick topic", callback_data="daily_auto"),
            InlineKeyboardButton("❌ Cancel",           callback_data="cancel"),
        ]]
        await u.message.reply_text(
            msg, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

    async def _cmd_status(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        stats   = self.agent.memory.get_stats()
        summary = self.agent.get_learning_summary()
        client  = self.agent.active_client
        offer   = client.get('offer.primary_offer','—') if client else '—'
        aud     = client.get('audience.age_range','—') if client else '—'
        await u.message.reply_text(
            f"📊 *Agent Status*\n\n"
            f"*Active client:* {self._active_client_name()}\n"
            f"*Offer:* {offer}\n"
            f"*Audience:* {aud}\n\n"
            f"*Reference videos:* {stats['reference_videos']}\n"
            f"*Patterns learned:* {stats['successful_patterns']}\n"
            f"*Videos created:* {stats['total_runs']}\n"
            f"*Platforms:* {', '.join(stats['platform_profiles']) or 'none yet'}\n\n"
            f"{summary}",
            parse_mode="Markdown")

    async def _cmd_help(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        await u.message.reply_text(
            "📖 *Full Command List*\n\n"
            "/clients — list all clients\n"
            "/client  — switch/add client\n"
            "/learn   — upload reference videos\n"
            "/make    — create a video\n"
            "/daily   — full daily content batch\n"
            "/status  — learning stats\n\n"
            "*To add a new client:*\n"
            "1. Use /client → Get blank template\n"
            "2. Fill in the YAML file\n"
            "3. Send the file here — I'll load it automatically\n\n"
            "*To train on reference videos:*\n"
            "1. Use /learn → pick platform\n"
            "2. Send videos one by one\n"
            "3. Agent extracts DNA and learns the style",
            parse_mode="Markdown")

    # ------------------------------------------------------------------ #
    # File handlers                                                        #
    # ------------------------------------------------------------------ #

    async def _handle_profile_upload(self, u: Update,
                                      ctx: ContextTypes.DEFAULT_TYPE):
        """User uploads a client profile YAML file."""
        if not self._ok(u): return
        doc = u.message.document
        await u.message.reply_text("📎 Loading client profile…")
        try:
            tg_file  = await ctx.bot.get_file(doc.file_id)
            tmp      = Path(tempfile.mkdtemp()) / "profile.yaml"
            await tg_file.download_to_drive(str(tmp))

            profile = self.agent.load_client(str(tmp))
            warnings = profile.validate()

            # Save to permanent location
            cid  = profile.client_id
            dest = Path(f"clients/{cid}.yaml")
            dest.parent.mkdir(exist_ok=True)
            import shutil; shutil.copy2(str(tmp), str(dest))

            warn_text = ("\n\n⚠️ Warnings:\n" + "\n".join(warnings)) if warnings else ""
            await u.message.reply_text(
                f"✅ *Client loaded!*\n\n"
                f"*Name:* {profile.get('client.name')}\n"
                f"*Industry:* {profile.get('client.industry')}\n"
                f"*Offer:* {profile.get('offer.primary_offer')}\n"
                f"*Active platforms:* {', '.join(profile.active_platforms())}\n"
                f"*Audience:* {profile.get('audience.age_range')}"
                + warn_text +
                f"\n\nThis is now the active client. Use /learn to upload reference videos.",
                parse_mode="Markdown")
        except Exception as e:
            await u.message.reply_text(f"❌ Failed to load profile: {e}")

    async def _handle_video(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Reference video upload."""
        if not self._ok(u): return
        uid   = u.effective_user.id
        state = self.user_state.get(uid, {})
        if state.get("mode") != "learning":
            await u.message.reply_text(
                "Use /learn first to set the platform, then send videos.")
            return
        platform = state.get("platform","instagram")
        file_obj = u.message.video or u.message.document
        if not file_obj: return
        await u.message.reply_text(f"⬇️ Downloading for {platform} analysis…")
        try:
            tg_file  = await ctx.bot.get_file(file_obj.file_id)
            tmp      = Path(tempfile.mkdtemp()) / "ref.mp4"
            await tg_file.download_to_drive(str(tmp))
            await u.message.reply_text("🔍 Analyzing DNA… (~30 seconds)")
            loop  = asyncio.get_event_loop()
            notes = state.get("notes","")
            dna   = await loop.run_in_executor(
                None, lambda: self.agent.learn_from_video(str(tmp), platform, notes))
            total = len(self.agent.memory.get_reference_videos(platform))
            await u.message.reply_text(
                f"✅ *Video analyzed!*\n\n"
                f"Platform: {PE.get(platform,'')} {platform.title()}\n"
                f"Duration: {dna.get('duration',0):.1f}s | "
                f"Scenes: {dna.get('scene_count',0)} | "
                f"Pace: {dna.get('pacing','?')}\n"
                f"Hook: _{dna.get('hook_style','?')}_\n"
                f"Emotion: _{dna.get('detected_emotion','?')}_\n"
                f"Why it works: _{dna.get('why_it_works','?')}_\n\n"
                f"📚 Total {platform.title()} videos: *{total}*",
                parse_mode="Markdown")
        except Exception as e:
            await u.message.reply_text(f"❌ Analysis failed: {e}")

    async def _send_template(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        """Send a blank client profile template."""
        tmp_path = Path(tempfile.mkdtemp()) / "client_template.yaml"
        from .client_profile import create_template
        create_template(str(tmp_path))
        with open(tmp_path, 'rb') as f:
            await ctx.bot.send_document(
                chat_id=u.effective_chat.id,
                document=f,
                filename="client_template.yaml",
                caption=(
                    "📄 *Blank client profile template*\n\n"
                    "Fill in every field for your client, then send the file back here.\n"
                    "The agent will load it automatically."
                ),
                parse_mode="Markdown")

    # ------------------------------------------------------------------ #
    # Callback handler                                                     #
    # ------------------------------------------------------------------ #

    async def _cb_handler(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        q    = u.callback_query
        await q.answer()
        uid  = q.from_user.id
        data = q.data

        if data.startswith("switch_client_"):
            cid     = data.replace("switch_client_","")
            profile = self.agent.client_manager.get_client(cid)
            if profile:
                self.agent.load_client(
                    str(Path(f"clients/{cid}.yaml")))
                await q.edit_message_text(
                    f"✅ Switched to *{profile.get('client.name')}*",
                    parse_mode="Markdown")
            else:
                await q.edit_message_text("Client not found.")

        elif data == "upload_profile":
            await q.edit_message_text(
                "Send your client profile YAML file as an attachment.\n"
                "I'll load it automatically.")

        elif data == "get_template":
            await q.edit_message_text("Sending template…")
            await self._send_template(u, ctx)

        elif data.startswith("learn_platform_"):
            platform = data.replace("learn_platform_","")
            self.user_state[uid] = {"mode":"learning_notes","platform":platform}
            await q.edit_message_text(
                f"📚 Learning {PE.get(platform,'')} *{platform.title()}*\n\n"
                f"Any notes about these videos?\n"
                f"e.g. 'fitness motivation', 'cooking tutorial', 'real estate'\n"
                f"Or say 'none' to skip.",
                parse_mode="Markdown")

        elif data.startswith("make_platform_"):
            platform = data.replace("make_platform_","")
            self.user_state[uid] = {"mode":"awaiting_prompt","platform":platform}
            prof = self.agent.memory.get_platform_profile(platform)
            hint = ""
            if prof:
                hint = (f"\n\n💡 Learned from *{prof['reference_count']}* videos: "
                        f"~{prof['avg_duration']}s, {prof['dominant_hook_style']} hook")
            await q.edit_message_text(
                f"🎬 *{platform.title()}* video for *{self._active_client_name()}*{hint}\n\n"
                f"What should the video be about?",
                parse_mode="Markdown")

        elif data == "daily_auto":
            self.user_state[uid] = {}
            await q.edit_message_text("🤖 Auto-picking topic…")
            await self._run_daily(u, ctx, topic=None, message=q.message)

        elif data.startswith("rate_"):
            parts  = data.split("_")
            rating = int(parts[1])
            run_id = parts[2]
            self.agent.record_feedback(run_id, rating)
            stars  = "⭐" * rating
            msg    = (f"{stars} Saved!\n" +
                      ("🔥 Making more like this!" if rating >= 4
                       else "📝 Avoiding this style next time." if rating <= 2
                       else "👍 Got it."))
            await q.edit_message_text(msg)

        elif data == "cancel":
            self.user_state.pop(uid, None)
            await q.edit_message_text("Cancelled.")

    # ------------------------------------------------------------------ #
    # Text handler                                                         #
    # ------------------------------------------------------------------ #

    async def _handle_text(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not self._ok(u): return
        uid   = u.effective_user.id
        text  = u.message.text.strip()
        state = self.user_state.get(uid,{})
        self._save_msg(uid,"user",text)

        if state.get("mode") == "awaiting_prompt":
            platform = state.get("platform","instagram")
            self.user_state[uid] = {}
            await self._create_video_flow(u, ctx, text, platform)

        elif state.get("mode") == "awaiting_daily_topic":
            self.user_state[uid] = {}
            topic = None if text.lower() in ("auto","none","") else text
            await self._run_daily(u, ctx, topic)

        elif state.get("mode") == "learning_notes":
            notes = "" if text.lower() == "none" else text
            self.user_state[uid] = {
                "mode":     "learning",
                "platform": state.get("platform"),
                "notes":    notes,
            }
            await u.message.reply_text(
                f"Ready! Send your reference videos for "
                f"{state.get('platform','?').title()}.\n"
                f"You can send multiple videos one by one.")

        else:
            loop     = asyncio.get_event_loop()
            is_video = await loop.run_in_executor(
                None, lambda: self.agent.llm.detect_video_intent(text))
            if is_video:
                platform = self.agent.llm.detect_platform(text)
                await self._create_video_flow(u, ctx, text, platform)
            else:
                history  = self._load_history(uid)
                response = await loop.run_in_executor(
                    None, lambda: self.agent.llm.get_chat_response(
                        history + [{"role":"user","content":text}]))
                self._save_msg(uid,"assistant",response)
                await u.message.reply_text(response)

    # ------------------------------------------------------------------ #
    # Video creation flow                                                  #
    # ------------------------------------------------------------------ #

    async def _create_video_flow(self, u: Update,
                                  ctx: ContextTypes.DEFAULT_TYPE,
                                  prompt: str, platform: str):
        progress_msg = await u.message.reply_text(
            f"{PE.get(platform,'')} Creating *{platform.title()}* video…\n"
            f"_{prompt[:60]}_",
            parse_mode="Markdown")
        last = [None]
        run_id = [None]

        async def update(msg):
            if msg == last[0]: return
            last[0] = msg
            try:
                await progress_msg.edit_text(
                    f"{PE.get(platform,'')} *{platform.title()}* — _{prompt[:40]}_\n\n{msg}",
                    parse_mode="Markdown")
            except Exception: pass

        def sync_progress(msg):
            asyncio.run_coroutine_threadsafe(
                update(msg), asyncio.get_event_loop())

        try:
            loop       = asyncio.get_event_loop()
            video_path = await loop.run_in_executor(
                None, lambda: self.agent.create_video(prompt, platform, sync_progress))
            if self.agent.memory.runs:
                run_id[0] = sorted(
                    self.agent.memory.runs,
                    key=lambda k: self.agent.memory.runs[k].get("ts",""))[-1]
            await progress_msg.edit_text(f"✅ *{platform.title()} video ready!*",
                                          parse_mode="Markdown")
            with open(video_path,'rb') as vf:
                await ctx.bot.send_video(
                    chat_id=u.effective_chat.id, video=vf,
                    caption=f"🎬 {platform.title()} | {self._active_client_name()} | {prompt[:60]}",
                    supports_streaming=True)
            if run_id[0]:
                rid      = run_id[0]
                keyboard = [[InlineKeyboardButton(
                    f"{'⭐'*i}", callback_data=f"rate_{i}_{rid}") for i in range(1,6)]]
                await ctx.bot.send_message(
                    chat_id=u.effective_chat.id,
                    text="Rate this video:",
                    reply_markup=InlineKeyboardMarkup(keyboard))
        except Exception as e:
            await progress_msg.edit_text(f"❌ Failed: {str(e)[:200]}")

    # ------------------------------------------------------------------ #
    # Daily batch flow                                                     #
    # ------------------------------------------------------------------ #

    async def _run_daily(self, u: Update, ctx: ContextTypes.DEFAULT_TYPE,
                          topic: str = None, message=None):
        profiles = self.agent.memory.platform_profiles
        if not profiles:
            msg = u.message or message
            await (msg or u.message).reply_text(
                "No platforms learned yet. Use /learn first.")
            return
        status_msg = await (u.message).reply_text(
            f"🚀 Starting daily batch for *{self._active_client_name()}*…",
            parse_mode="Markdown")
        loop = asyncio.get_event_loop()

        def sync_progress(msg):
            asyncio.run_coroutine_threadsafe(
                status_msg.edit_text(
                    f"📅 *Daily batch* — {self._active_client_name()}\n\n{msg}",
                    parse_mode="Markdown"),
                loop)

        results = await loop.run_in_executor(
            None, lambda: self.agent.create_daily_batch(topic, sync_progress))

        # Send each video
        for platform, path in results.get("videos",{}).items():
            if not path.startswith("ERROR"):
                try:
                    with open(path,'rb') as vf:
                        await ctx.bot.send_video(
                            chat_id=u.effective_chat.id, video=vf,
                            caption=f"{PE.get(platform,'')} {platform.title()} | {results['topic'][:60]}",
                            supports_streaming=True)
                except Exception as e:
                    await ctx.bot.send_message(
                        u.effective_chat.id,
                        f"❌ {platform}: {e}")

        # Send blog post
        if results.get("blog"):
            await ctx.bot.send_message(
                u.effective_chat.id,
                f"📝 *Blog post ready:*\n\n{results['blog'][:1000]}…",
                parse_mode="Markdown")

        await status_msg.edit_text(
            f"✅ *Daily batch complete!*\n"
            f"Topic: _{results['topic']}_\n"
            f"Videos: {len([v for v in results['videos'].values() if not v.startswith('ERROR')])} created",
            parse_mode="Markdown")

    # ------------------------------------------------------------------ #
    # Helpers                                                              #
    # ------------------------------------------------------------------ #

    def _active_client_name(self) -> str:
        if self.agent.active_client:
            return self.agent.active_client.get('client.name','Unknown')
        return "No client loaded"

    def _active_client_id(self) -> str:
        if self.agent.active_client:
            return self.agent.active_client.client_id
        return ""

    def _ok(self, u: Update) -> bool:
        if not self.allowed: return True
        return str(u.effective_chat.id) in self.allowed

    def _init_db(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.execute("""CREATE TABLE IF NOT EXISTS messages
            (uid INTEGER, role TEXT, content TEXT,
             ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        conn.commit(); conn.close()

    def _save_msg(self, uid, role, content):
        try:
            conn = sqlite3.connect(self.db_path)
            conn.execute("INSERT INTO messages(uid,role,content) VALUES(?,?,?)",
                         (uid, role, content[:2000]))
            conn.execute(
                "DELETE FROM messages WHERE uid=? AND rowid NOT IN "
                "(SELECT rowid FROM messages WHERE uid=? ORDER BY ts DESC LIMIT 40)",
                (uid, uid))
            conn.commit(); conn.close()
        except Exception: pass

    def _load_history(self, uid) -> list:
        try:
            conn = sqlite3.connect(self.db_path)
            rows = conn.execute(
                "SELECT role,content FROM messages WHERE uid=? ORDER BY ts DESC LIMIT 20",
                (uid,)).fetchall()
            conn.close()
            return [{"role":r,"content":c} for r,c in reversed(rows)]
        except Exception:
            return []
