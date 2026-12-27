# HindiDub

**HindiDub** is a free, desktop-ready Windows application that dubs any video (YouTube URL or local file) from **any language into Hindi**, complete with automatic speaker voice matching (male / female / child / elder + emotion prosody) and studio-grade audio mastering.

## Features

- **Any Language → Hindi:** Auto-detects source language via YouTube captions or `faster-whisper` (`medium`) and translates cleanly to Hindi.
- **Native Windows Desktop App (`HindiDub.exe`):** Dark-themed GUI with zero flashing console window, **Voice Preview**, **BG Level / Ducking sliders**, live 5-step progress bar, **Start Dub ↔ Cancel** toggle, and **Recent Dubs** tab (`Play Latest`, `Show in Folder`, `Open Output`).
- **Auto-Match Voices (`voice_match.py`):** Analyzes each original line's pitch ($F_0$), speaking pace, energy, and punctuation (`!`, `?`, `...`) to pick **Female/Girl** (`Swara`), **Child** (`Swara`, higher pitch), **Male** (`Madhur`), **Elder** (deeper, calmer pace), and emotion shifts (excited / soft / question).
- **Studio Audio Mastering (`audio_master.py`):** `soxr` HQ resampling to **44.1 kHz stereo**, `88 Hz` HPF, `150–350 Hz` de-mud, dynamic split-band de-esser (`5.5–8.0 kHz`), presence lift, background EQ carve, smooth voice-aware ducking (`-12 dB`, `50 ms` / `220 ms`), stereo master bus glue compressor, `2.2 s` outro fade, and two-pass FFmpeg loudnorm (`-14.5 LUFS` / `-1.5 dBTP`).
- **Optional Vocal Separation (`--separate-vocals`):** Strips original speech using `audio-separator` while keeping music and SFX.

## Project Structure

```text
HindiDub/
├── HindiDub.exe        # Native Windows desktop launcher (no console window)
├── app.py              # v2.0 Desktop GUI (tkinter, live progress bar, Recent Dubs)
├── dub.py              # Core dubbing pipeline (download/transcribe/translate/TTS/mux)
├── voice_match.py      # Automatic gender, age & emotion voice matching
├── audio_master.py     # 44.1 kHz stereo DSP, ducking & -14.5 LUFS mastering
├── indicf5_bridge.py   # Multi-character IndicF5 TTS seed bridge
├── hindidub.ico        # Custom desktop app icon
├── README.md           # Project overview
├── MANUAL.md           # Complete User Manual
├── requirements.txt    # Python package list
├── LICENSE             # MIT License
├── CHANGELOG.md        # Version history
├── CONTRIBUTING.md     # Contribution guidelines
├── SECURITY.md         # Privacy & security policy
├── CODE_OF_CONDUCT.md  # Community guidelines
├── .gitignore          # Excludes .venv, work, output, cache, binaries
├── docs/
│   ├── SRS.md          # Software Requirements Specification
│   └── ARCHITECTURE.md # Pipeline diagram & technical design
├── output/             # Finished Hindi MP4 & .hi.srt subtitles (git-ignored)
└── work/               # Cached downloads, TTS & intermediates (git-ignored)
```

## Quick Start

### Desktop App
1. Double-click **`HindiDub.exe`** (or run `python app.py`).
2. Paste a **YouTube URL** or click **Browse...** to choose a local video.
3. Keep **Auto-match voices (girl/male/elder + emotion)** checked (optional: check **Strip original speech** for the cleanest audio).
4. Click **Start Dub** and watch the live progress bar.
5. Open your finished dub from the **Recent Dubs** tab.

### Command Line
```powershell
# Fast dub (auto-matches voices + studio mastering)
python dub.py "<youtube_url_or_video_path>"

# Cleanest dub (removes original speech)
python dub.py "<youtube_url_or_video_path>" --separate-vocals

# Disable auto voice matching and force one voice
python dub.py "<youtube_url_or_video_path>" --no-auto-voice --voice hi-IN-SwaraNeural
```

## Documentation

- **[User Manual](MANUAL.md)** — Setup, GUI walkthrough, CLI options, and troubleshooting.
- **[SRS](docs/SRS.md)** — Functional & non-functional requirements.
- **[Architecture](docs/ARCHITECTURE.md)** — End-to-end pipeline diagram and DSP details.
- **[Changelog](CHANGELOG.md)** — Version history.
- **[Contributing](CONTRIBUTING.md)** — Coding and git guidelines.
- **[Security Policy](SECURITY.md)** — Privacy & local execution notes.
- **[Code of Conduct](CODE_OF_CONDUCT.md)** — Community guidelines.
- **[License](LICENSE)** — MIT License.
