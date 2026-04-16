"""Setup configuration for AI Video Agent v6"""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

setup(
    name="ai-video-agent",
    version="6.0.0",
    author="Your Name",
    author_email="your.email@example.com",
    description="Intelligent video generation and management system with multi-client support",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/AI_Video_Agent_v6",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Topic :: Multimedia :: Video",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
    entry_points={
        "console_scripts": [
            "ai-video-agent=ai_video_agent.main:main",
            "ai-video-scheduler=ai_video_agent.daily_scheduler:main",
            "ai-video-bot=ai_video_agent.telegram_bot:main",
        ],
    },
    include_package_data=True,
    package_data={
        "ai_video_agent": [
            "config.yaml",
            "clients/*.yaml",
            "memory/*.json",
        ],
    },
)
