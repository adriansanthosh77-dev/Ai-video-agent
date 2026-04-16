# ai_video_agent/daily_scheduler.py
"""
Daily Scheduler — runs automatically every day at a set time.
Creates one video per learned platform and saves them to outputs/daily/

Run this separately: python -m ai_video_agent.daily_scheduler
Or add to Windows Task Scheduler to run daily.
"""

import json
import logging
import time
import random
import schedule
import yaml
from datetime import datetime
from pathlib import Path

from .agent import VideoAgent


# ── Daily topic rotation ─────────────────────────────────────────────────
# If no manual topic given, cycles through these automatically.
# Edit this list to match your niche.
DEFAULT_TOPICS = [
    "one habit that changed everything",
    "the morning routine most people skip",
    "why 99% of people never reach their goals",
    "the mindset shift that unlocks success",
    "three things successful people do differently",
    "what nobody tells you about discipline",
    "the secret to staying consistent",
    "how to stop overthinking and start acting",
    "why small wins matter more than big goals",
    "the truth about motivation nobody talks about",
]


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def run_daily_batch(agent: VideoAgent, topic: str = None):
    """Create one video per learned platform for today's topic."""
    if not topic:
        # Rotate through topics based on day of year
        day_idx = datetime.now().timetuple().tm_yday
        topic   = DEFAULT_TOPICS[day_idx % len(DEFAULT_TOPICS)]

    profiles   = agent.memory.platform_profiles
    if not profiles:
        logger.warning("No platform profiles yet — upload reference videos first.")
        return

    date_str   = datetime.now().strftime("%Y-%m-%d")
    output_dir = Path("outputs/daily") / date_str
    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"=== Daily batch: {date_str} | Topic: {topic} ===")
    logger.info(f"Platforms: {list(profiles.keys())}")

    results = {}
    for platform in profiles.keys():
        logger.info(f"Creating {platform} video…")
        try:
            video_path = agent.create_video(
                prompt   = topic,
                platform = platform,
            )
            # Copy to daily output folder
            dest = output_dir / f"{platform}_{date_str}.mp4"
            import shutil
            shutil.copy2(video_path, str(dest))
            results[platform] = str(dest)
            logger.info(f"✅ {platform}: {dest}")
        except Exception as e:
            results[platform] = f"ERROR: {e}"
            logger.error(f"❌ {platform} failed: {e}")

    # Save summary
    summary = {
        "date":      date_str,
        "topic":     topic,
        "results":   results,
        "timestamp": datetime.now().isoformat(),
    }
    with open(output_dir / "summary.json", 'w') as f:
        json.dump(summary, f, indent=2)

    # Print summary
    logger.info("=== Daily batch complete ===")
    for platform, path in results.items():
        status = "✅" if not path.startswith("ERROR") else "❌"
        logger.info(f"  {status} {platform}: {path}")

    return results


if __name__ == "__main__":
    agent = VideoAgent("config.yaml")

    # Read schedule time from config
    with open("config.yaml") as f:
        cfg = yaml.safe_load(f)
    run_time = cfg.get("scheduler", {}).get("daily_time", "09:00")

    logger.info(f"Daily scheduler started — will run at {run_time} every day")
    logger.info("Press Ctrl+C to stop")

    # Run once immediately if --now flag passed
    import sys
    if "--now" in sys.argv:
        logger.info("Running immediately (--now flag)")
        run_daily_batch(agent)

    schedule.every().day.at(run_time).do(run_daily_batch, agent=agent)

    while True:
        schedule.run_pending()
        time.sleep(60)
