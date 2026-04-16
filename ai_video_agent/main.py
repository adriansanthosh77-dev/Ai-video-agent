# ai_video_agent/main.py
import logging
import yaml
from .agent        import VideoAgent
from .telegram_bot import TelegramBot

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    )
    with open("config.yaml", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    flat = {}
    for v in raw.values():
        if isinstance(v, dict):
            flat.update(v)
    flat.update(raw)
    agent = VideoAgent("config.yaml")
    bot   = TelegramBot(agent, flat)
    bot.run()

if __name__ == "__main__":
    main()
