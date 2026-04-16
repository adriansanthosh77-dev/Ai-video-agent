"""
AI Video Creation Agent - Production System
CPU-only, Windows-optimized, Intelligence-First Architecture
Version: 1.0.0
"""

__version__ = "1.0.0"
__author__ = "AI Systems Engineer"

import os
from pathlib import Path

# Ensure directories exist
PROJECT_ROOT = Path(__file__).parent.parent
os.makedirs(PROJECT_ROOT / "memory", exist_ok=True)
os.makedirs(PROJECT_ROOT / "outputs", exist_ok=True)
os.makedirs(PROJECT_ROOT / "outputs/images", exist_ok=True)
os.makedirs(PROJECT_ROOT / "outputs/audio", exist_ok=True)
os.makedirs(PROJECT_ROOT / "outputs/videos", exist_ok=True)
