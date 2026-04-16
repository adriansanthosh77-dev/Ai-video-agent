@echo off
REM AI Video Agent v4 Setup
echo ========================================
echo  AI Video Agent v4 - Windows Setup
echo ========================================

cd /d C:\Automation

if not exist venv python -m venv venv
call venv\Scripts\activate

pip install Pillow==10.1.0 numpy==1.24.3 requests==2.31.0 PyYAML==6.0.1 python-telegram-bot==20.7

mkdir outputs\images 2>nul
mkdir outputs\audio 2>nul
mkdir outputs\videos 2>nul
mkdir memory 2>nul
mkdir assets\music 2>nul
mkdir assets\sfx 2>nul

if not exist memory\successful_patterns.json echo [] > memory\successful_patterns.json
if not exist memory\failed_patterns.json echo [] > memory\failed_patterns.json
if not exist memory\feedback.json echo {} > memory\feedback.json
if not exist memory\runs.json echo {} > memory\runs.json

echo.
echo Setup complete! Edit config.yaml then run run_telegram.bat
pause
