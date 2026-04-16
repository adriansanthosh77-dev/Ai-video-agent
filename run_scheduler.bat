@echo off
cd /d C:\Automation
call venv\Scripts\activate
echo Daily scheduler starting — will run every day at time set in config.yaml
python -m ai_video_agent.daily_scheduler
pause
