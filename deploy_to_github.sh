#!/bin/bash
# GitHub Deployment Script for AI Video Agent v6
# This script initializes git, creates remote, and pushes your codebase

set -e  # Exit on error

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}╔════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  AI Video Agent v6 - GitHub Setup     ║${NC}"
echo -e "${GREEN}╚════════════════════════════════════════╝${NC}"
echo ""

# Check if git is installed
if ! command -v git &> /dev/null; then
    echo -e "${RED}❌ Git is not installed. Please install git first.${NC}"
    exit 1
fi

# Check if already a git repo
if [ -d .git ]; then
    echo -e "${YELLOW}⚠️  This directory is already a git repository.${NC}"
    read -p "Do you want to reinitialize? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf .git
    else
        echo "Exiting..."
        exit 0
    fi
fi

# Initialize git repository
echo -e "${GREEN}📦 Initializing git repository...${NC}"
git init
git config user.name "${GIT_USER_NAME:-Your Name}"
git config user.email "${GIT_USER_EMAIL:-your.email@example.com}"

# Create initial commit
echo -e "${GREEN}📝 Creating initial commit...${NC}"
git add .
git commit -m "Initial commit: AI Video Agent v6 Multi-Client Edition"

# Get repository URL
echo ""
echo -e "${YELLOW}Please enter your GitHub repository URL:${NC}"
echo "(Format: https://github.com/username/repository.git)"
echo -n "> "
read REPO_URL

if [ -z "$REPO_URL" ]; then
    echo -e "${RED}❌ Repository URL cannot be empty.${NC}"
    exit 1
fi

# Add remote and push
echo ""
echo -e "${GREEN}🚀 Configuring remote and pushing code...${NC}"
git remote add origin "$REPO_URL"
git branch -M main
git push -u origin main

echo ""
echo -e "${GREEN}╔════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  ✅ Successfully pushed to GitHub!     ║${NC}"
echo -e "${GREEN}╚════════════════════════════════════════╝${NC}"
echo ""
echo -e "${GREEN}Repository URL: ${REPO_URL}${NC}"
echo ""
echo "Next steps:"
echo "1. Visit your repository on GitHub"
echo "2. Add collaborators if needed"
echo "3. Configure branch protection rules"
echo "4. Set up GitHub Actions for CI/CD (optional)"
echo ""
echo "To add more commits:"
echo "  git add ."
echo "  git commit -m 'Your message'"
echo "  git push origin main"
