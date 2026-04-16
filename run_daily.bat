@echo off
cd /d C:\Automation
call venv\Scripts\activate
python -m ai_video_agent.daily_scheduler --now
pause
