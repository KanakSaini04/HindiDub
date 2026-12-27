# Security Policy

## Local Execution & Privacy
- **HindiDub** runs locally on your Windows PC.
- No account login, API keys, or telemetry are collected by this project.
- External requests are made only to download the URL you provide (`yt-dlp`), translate subtitle text (`deep-translator`), and synthesize Hindi speech (`edge-tts`).

## Safe Practices
- Do not commit videos, subtitles, cached audio (`work/`, `output/`), or local environment files.
- Keep `ffmpeg`, `yt-dlp`, and Python packages updated inside `.venv/`.

## Reporting Issues
If you discover a security or privacy bug in this project, please open a private report or issue on the GitHub repository describing steps to reproduce.
