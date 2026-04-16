@echo off
REM GitHub Deployment Script for AI Video Agent v6 (Windows)
REM This script initializes git, creates remote, and pushes your codebase

setlocal enabledelayedexpansion

echo.
echo ╔════════════════════════════════════════╗
echo ║  AI Video Agent v6 - GitHub Setup     ║
echo ╚════════════════════════════════════════╝
echo.

REM Check if git is installed
git --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Git is not installed. Please install git first.
    echo Visit: https://git-scm.com/download/win
    pause
    exit /b 1
)

REM Check if already a git repo
if exist .git (
    echo ⚠️  This directory is already a git repository.
    set /p REINIT="Do you want to reinitialize? (y/n): "
    if /i "!REINIT!"=="y" (
        rmdir /s /q .git
    ) else (
        echo Exiting...
        pause
        exit /b 0
    )
)

REM Initialize git repository
echo.
echo 📦 Initializing git repository...
git init

REM Get git user info
set /p GIT_USER="Enter your Git username [default: Your Name]: "
if "!GIT_USER!"=="" set "GIT_USER=Your Name"

set /p GIT_EMAIL="Enter your Git email [default: your.email@example.com]: "
if "!GIT_EMAIL!"=="" set "GIT_EMAIL=your.email@example.com"

git config user.name "!GIT_USER!"
git config user.email "!GIT_EMAIL!"

REM Create initial commit
echo.
echo 📝 Creating initial commit...
git add .
git commit -m "Initial commit: AI Video Agent v6 Multi-Client Edition"

REM Get repository URL
echo.
echo Please enter your GitHub repository URL:
echo (Format: https://github.com/username/repository.git)
set /p REPO_URL="Repository URL: "

if "!REPO_URL!"=="" (
    echo ❌ Repository URL cannot be empty.
    pause
    exit /b 1
)

REM Add remote and push
echo.
echo 🚀 Configuring remote and pushing code...
git remote add origin !REPO_URL!
git branch -M main
git push -u origin main

if errorlevel 1 (
    echo.
    echo ❌ Failed to push to GitHub. Please check:
    echo - Your GitHub credentials are configured
    echo - The repository URL is correct
    echo - You have push access to this repository
    echo.
    echo To manually push later, run:
    echo   git push -u origin main
    pause
    exit /b 1
)

echo.
echo ╔════════════════════════════════════════╗
echo ║  ✅ Successfully pushed to GitHub!     ║
echo ╚════════════════════════════════════════╝
echo.
echo Repository URL: !REPO_URL!
echo.
echo Next steps:
echo 1. Visit your repository on GitHub
echo 2. Add collaborators if needed
echo 3. Configure branch protection rules
echo 4. Set up GitHub Actions for CI/CD (optional)
echo.
echo To add more commits:
echo   git add .
echo   git commit -m "Your message"
echo   git push origin main
echo.
pause
