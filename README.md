# HindiDub

**Studio-Grade Automated Video Dubbing Pipeline & Native Windows Desktop Application**

*Dub any video (YouTube URL or local file) from **any language into Hindi** with **~70% automated dubbing accuracy**, automatic speaker clustering, clean multi-character Hindi voices, parallel vocal separation, and broadcast-grade DSP audio mastering.*

**Version:** `v2.1.0` (Locked Release) · **Accuracy:** ~70% End-to-End Automated · **Platform:** Windows 10/11 (64-bit) · **Audio Standard:** EBU R128 (`-14.5 LUFS` / `-1.5 dBTP`) · **License:** MIT

## Overview

**HindiDub** turns videos from any source language (English, Japanese, Chinese, Korean, Spanish, French, etc.) into **Hindi dubbed videos** in one click with **~70% end-to-end automated dubbing accuracy** out of the box — keeping the original music & SFX clean while removing the original character speech.

## Key Features

- **Any Language → Hindi:** Checks YouTube captions first, otherwise runs `faster-whisper (large-v3-turbo)` via FFmpeg → NumPy (bypasses PyAV issues, auto-loads NVIDIA cuBLAS/cuDNN DLLs, falls back cleanly to CPU).
- **Reliable Hindi Translation:** Uses `GoogleTranslator` with automatic Google Translate (`gtx`) fallback and Devanagari verification — never silently dubs English.
- **Speaker Clustering & Voice Matching (`src/voice_match.py`):** Locks consistent voices per speaker (`MFCC` + `F0` + `AgglomerativeClustering`) with gender, age, and emotion prosody matching.
- **Multi-Engine Voice Synthesis:**
  - `indicf5` *(default)*: Natural Hindi multi-character voices via `ai4bharat/IndicF5` using clean Hindi seed voices (with automatic Edge-TTS fallback for 1-word or glitched clips).
  - `edge`: Fast cloud Hindi voices (`hi-IN-MadhurNeural`, `hi-IN-SwaraNeural`).
  - `clone` *(experimental)*: Zero-shot voice cloning from isolated character clips.
- **Parallel Vocal Separation (ON by default):** Runs `audio-separator` (`UVR-MDX-NET-Inst_HQ_3.onnx`) in parallel with transcription, translation, and TTS to strip original vocals while preserving BGM & SFX.
- **Tight Sync & Universal Final-Line Fit:** Trims dead air on every clip, chains FFmpeg `atempo` safely, clamps every line inside its speaking slot, and dynamically pulls the final line earlier (up to `1.2s` / `3.0×` tempo) when needed so endings never clip.
- **Studio Audio Mastering (`src/audio_master.py`):** 44.1 kHz stereo `float32`, `soxr` HQ resampling, 88 Hz HPF, 150–350 Hz de-mud, dynamic de-esser, voice-aware ducking (`-2.0 dB` BG / `-5.0 dB` duck defaults), stereo bus glue, and two-pass FFmpeg `loudnorm` (**-14.5 LUFS** / **-1.5 dBTP**).
- **Clean Outputs:** Final MP4s in `output\*_hindi.mp4`; standalone Hindi subtitles separated in `output\subtitles\*.hi.srt` (and embedded in the MP4).
- **Native Windows App (`HindiDub.exe`):** DPI-aware dark UI with Windows 11 dark title bar, Start/End trim, live 5-step progress bar, **Start Dub ↔ Cancel** toggle, **Recent Dubs** tab, and **Live Log** tab.

## Quick Setup & One-Time Model Download

Run `setup.bat` once (or follow manually):

```powershell
cd HindiDub
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

`setup.bat` checks FFmpeg (`winget install Gyan.FFmpeg`) and pre-downloads both AI models (`faster-whisper large-v3-turbo` and `UVR-MDX-NET-Inst_HQ_3.onnx`) once upfront.

## Usage

### Desktop App
Double-click **`HindiDub.exe`** (or run `run.bat`), paste a YouTube URL or pick a local video, and click **Start Dub**.

### CLI

```powershell
# Default (clean Hindi IndicF5 voices + vocal separation + studio mastering)
python src/dub.py "<YOUTUBE_URL>"

# Fast Edge-TTS mode
python src/dub.py "video.mp4" --engine edge

# Skip vocal separation (mix over ducked original audio)
python src/dub.py "video.mp4" --keep-original-vocals

# Trim a clip before dubbing
python src/dub.py "video.mp4" --start 00:10 --end 01:30
```

| Flag | Default | Description |
|---|---|---|
| `input` | *(Required)* | YouTube URL or local video path |
| `--engine` | `indicf5` | `indicf5` (clean Hindi seeds), `edge` (fast), or `clone` (experimental) |
| `--voice` | `hi-IN-MadhurNeural` | Default/fallback Edge-TTS Hindi voice |
| `--no-auto-voice` | `False` | Disable speaker clustering and emotion matching |
| `--separate-vocals` | `True` | Strip original speech with `audio-separator` |
| `--keep-original-vocals` | `False` | Skip vocal separation |
| `--whisper-model` | `large-v3-turbo` | Whisper model (fallback: `medium`) |
| `--start` / `--end` | `""` | Optional trim start/end time (`SS`, `MM:SS`, `HH:MM:SS`) |
| `--bg-db` | `-2.0` | Base background level in dB |
| `--duck-db` | `-5.0` | Background ducking during speech in dB |

## Environment Variables (Optional / Portable)

- `HINDIDUB_INDICF5_PY`: Path to the Python executable used for `IndicF5` (auto-falls back to current Python).
- `HINDIDUB_SEEDS_DIR`: Path to the folder containing `seed_registry.json` and Hindi seed WAVs.

## Repository Structure

```text
HindiDub/
├── HindiDub.exe              # Native Windows launcher (no console flash)
├── run.bat                   # Quick launcher script
├── setup.bat                 # 1-click setup + one-time AI model download
├── requirements.txt          # Python dependencies
├── LICENSE                   # MIT License
├── README.md                 # Project overview & quick start
├── MANUAL.md                 # User manual
├── assets/
│   └── hindidub.ico          # App icon
├── src/
│   ├── app.py                # Desktop GUI (tkinter, DPI-aware, dark theme)
│   ├── dub.py                # Main dubbing pipeline & CLI
│   ├── voice_match.py        # Speaker clustering & emotion prosody matcher
│   ├── audio_master.py       # 44.1 kHz stereo DSP & EBU R128 loudnorm engine
│   └── indicf5_bridge.py     # IndicF5 synthesis bridge (read-only seeds)
├── tests/
│   └── test_pipeline.py      # Automated unit tests
├── docs/
│   ├── ARCHITECTURE.md       # Pipeline & DSP specification
│   ├── SRS.md                # Software Requirements Specification
│   ├── CHANGELOG.md          # Release history
│   ├── CONTRIBUTING.md       # Contribution guidelines
│   ├── SECURITY.md           # Security policy
│   └── CODE_OF_CONDUCT.md    # Community code of conduct
├── output/                   # Dubbed MP4s (git-ignored)
│   └── subtitles/            # Separated .hi.srt files (git-ignored)
└── work/                     # Intermediate cache (git-ignored)
```

## Documentation

- [User Manual](MANUAL.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [Software Requirements (SRS)](docs/SRS.md)
- [Changelog](docs/CHANGELOG.md)
- [Contributing Guidelines](docs/CONTRIBUTING.md)
- [Security Policy](docs/SECURITY.md)

## License

Released under the **MIT License**. See [LICENSE](LICENSE).
