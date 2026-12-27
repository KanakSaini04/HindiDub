<div align="center">

# 🎬 HindiDub

**Studio-Grade Automated Video Dubbing Pipeline & Native Windows Desktop Application**

*Dub any video (YouTube URL or local file) from **any language into Hindi** with automatic AI speaker voice matching and broadcast-grade DSP audio mastering.*

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=flat-square&logo=windows&logoColor=white)](https://microsoft.com)
[![License](https://img.shields.io/badge/License-MIT-green.svg?style=flat-square)](LICENSE)
[![Audio Standard](https://img.shields.io/badge/Audio-EBU%20R128%20%2F%20-14.5%20LUFS-orange?style=flat-square)](docs/ARCHITECTURE.md)
[![Status](https://img.shields.io/badge/Status-Active%20v2.0.0-blue?style=flat-square)](docs/CHANGELOG.md)

</div>

---

## 🌟 Overview

**HindiDub** bridges the language gap by transforming videos from any source language (English, Japanese, Chinese, Korean, Spanish, French, etc.) into high-quality **Hindi dubbed videos**. 

Equipped with **pitch-based speaker analysis**, **emotion prosody matching**, **voice-aware audio ducking**, and **EBU R128 compliance (-14.5 LUFS)**, HindiDub delivers professional broadcast-ready audio in minutes.

---

## ✨ Key Features

- **🌐 Any Language → Hindi:** Automatically detects and transcribes source audio using YouTube captions or local `faster-whisper` (`medium` model with CUDA support), then translates to Hindi via `deep-translator`.
- **🖥️ Native Windows Desktop App (`HindiDub.exe`):** Modern dark GUI built with `tkinter`. Features zero console window flashing, live 5-step progress indicators, voice preview, real-time background ducking sliders, and built-in output video manager.
- **🎙️ Automatic AI Voice Matching (`voice_match.py`):** Analyzes original speaker fundamental pitch ($F_0$), speaking pace (chars/sec), RMS energy, and punctuation (`!`, `?`, `...`) to map speakers to appropriate voices:
  - **Female / Girl:** `hi-IN-SwaraNeural`
  - **Child / Young:** `hi-IN-SwaraNeural` (higher pitch offset)
  - **Male:** `hi-IN-MadhurNeural`
  - **Elder (Male/Female):** Calmer tempo + deeper pitch adjustment
  - **Emotion Prosody:** Adjusts rate/pitch/volume for excited, soft, or questioning lines.
- **🎛️ Studio-Grade Audio Mastering (`audio_master.py`):**
  - **44.1 kHz Stereo Float32** processing with `soxr` HQ resampling.
  - **Voice Cleanup:** 88 Hz high-pass filter, 150–350 Hz de-mudding, and dynamic split-band de-esser (5.5–8.0 kHz).
  - **Voice-Aware Ducking:** Automatically attenuates background audio by `-12 dB` during speech with smooth cosine attack/release envelopes (50 ms / 220 ms).
  - **Bus Glue & Mastering:** Stereo master bus glue compression, 2.2s outro fade, and two-pass FFmpeg `loudnorm` targeting **-14.5 LUFS** integrated loudness and **-1.5 dBTP** true-peak ceiling.
- **🎼 Optional Vocal Separation (`--separate-vocals`):** Strips original speech with `audio-separator` while preserving background music and sound effects.

---

## 📐 Pipeline Architecture

```mermaid
flowchart TD
    A["🎥 Video Source\n(YouTube URL or Local File)"] --> B["1. Ingestion & Subtitles\n(yt-dlp / faster-whisper)"]
    B --> C["2. Translation Engine\n(GoogleTranslator auto → hi)"]
    C --> D["3. AI Voice Analyzer\n(voice_match.py F0/Energy/Pace)"]
    D --> E["4. Voiceover Synthesis\n(edge-tts / IndicF5)"]
    E --> F["5. Studio DSP Mastering\n(audio_master.py 44.1kHz / Ducking)"]
    F --> G["6. Video Muxing\n(FFmpeg AAC + MOV_TEXT subs)"]
    G --> H["🎬 Final Hindi Video\n(output/*_hindi.mp4)"]
```

---

## 🛠️ System Requirements & Installation

### Prerequisites
- **OS:** Windows 10 or 11 (64-bit)
- **Python:** Python 3.10+ (recommended inside `.venv`)
- **FFmpeg & FFprobe:** Must be installed and added to system `PATH` ([Download FFmpeg](https://ffmpeg.org/download.html))

### Quick Setup

```powershell
# 1. Clone the repository
git clone https://github.com/KanakSaini04/HindiDub.git
cd HindiDub

# 2. Create virtual environment
python -m venv .venv

# 3. Activate virtual environment
.\.venv\Scripts\activate

# 4. Install dependencies
pip install -r requirements.txt
```

---

## 🚀 Usage Guide

### 1. Windows Desktop Application

Double-click **`HindiDub.exe`** (or execute `python app.py`).

1. **Input:** Paste a YouTube video URL or click **Browse...** to pick a local video file (`.mp4`, `.mkv`, `.mov`, `.avi`, `.webm`).
2. **Configuration:**
   - **Default Voice:** Select default fallback voice (`Madhur` or `Swara`) and click **Preview** to hear a sample.
   - **Sliders:** Fine-tune **BG Level** (`-6 dB` default) and **Ducking Level** (`-12 dB` default).
   - **Auto-match voices:** Enable automatic gender, age, and emotion matching.
   - **Strip original speech:** Check to run neural vocal separation for ultra-clean background audio.
3. **Execution:** Click **Start Dub**. Track live progress across the 5 pipeline stages.
4. **Playback:** Access your completed videos directly under the **Recent Dubs** tab.

### 2. Command Line Interface (CLI)

```powershell
# Fast dub (auto-matches voices + studio mastering)
python dub.py "https://www.youtube.com/watch?v=EXAMPLE"

# High-quality dub with vocal separation
python dub.py "C:\Videos\lecture.mp4" --separate-vocals

# Custom background level and ducking
python dub.py "video.mp4" --bg-db -8.0 --duck-db -14.0

# Force specific voice without auto-matching
python dub.py "video.mp4" --no-auto-voice --voice hi-IN-SwaraNeural
```

#### CLI Parameters

| Flag | Default | Description |
|---|---|---|
| `input` | *(Required)* | YouTube URL or local video file path |
| `--voice` | `hi-IN-MadhurNeural` | Fallback Edge-TTS Hindi voice |
| `--engine` | `edge` | Synthesis engine (`edge` for Edge-TTS cloud, `indicf5` for local seeds) |
| `--no-auto-voice` | `False` | Disable automatic pitch/age/emotion voice assignment |
| `--separate-vocals` | `False` | Neural background vocal separation via `audio-separator` |
| `--bg-db` | `-6.0` | Base background audio level in dB |
| `--duck-db` | `-12.0` | Background ducking amount during voiceovers in dB |

---

## 📊 DSP & Audio Mastering Parameters

| Parameter | Specification | Purpose |
|---|---|---|
| **Sample Rate** | 44,100 Hz (Float32 Stereo) | Broadcast audio fidelity |
| **Resampling** | `soxr` High Quality (HQ) | Artifact-free sample rate conversion |
| **High-Pass Filter** | 88 Hz (3rd-order Butterworth) | Eliminates sub-bass rumble & mic thumps |
| **De-Mud Filter** | 150–350 Hz Bandstop Blend | Removes muddy boxiness from voice clips |
| **De-Esser** | 5.5–8.0 kHz Dynamic Split-Band | Tames harsh sibilance spikes |
| **Voice Ducking** | -12 dB (50ms Attack / 220ms Release) | Maintains speech clarity over music |
| **Master Bus Glue** | Threshold: -14 dB, Ratio: 1.6:1 | Glues voice & background together |
| **Loudness Target** | **-14.5 LUFS**, **-1.5 dBTP Ceiling** | EBU R128 / YouTube Loudness Standard |

---

## 📁 Repository Structure

```text
HindiDub/
├── HindiDub.exe        # Native Windows launcher executable (no console window)
├── app.py              # Desktop GUI (tkinter, live progress bar, recent dubs browser)
├── dub.py              # Main orchestrator (ingest -> transcribe -> translate -> TTS -> master)
├── voice_match.py      # Speaker pitch (F0), pace, energy, and emotion voice matcher
├── audio_master.py     # DSP engine (44.1kHz stereo, ducking, EBU R128 loudnorm)
├── indicf5_bridge.py   # Multi-character IndicF5 TTS seed bridge
├── hindidub.ico        # Desktop app application icon
├── requirements.txt    # Python dependencies
├── LICENSE             # MIT License
├── README.md           # Project documentation
├── MANUAL.md           # Complete User Manual
├── docs/
│   ├── ARCHITECTURE.md # Technical pipeline diagram & DSP specification
│   ├── SRS.md          # Software Requirements Specification
│   ├── CHANGELOG.md    # Version history & release notes
│   ├── CONTRIBUTING.md # Contribution guidelines
│   ├── SECURITY.md     # Security policy
│   └── CODE_OF_CONDUCT.md # Community code of conduct
├── output/             # Output directory for dubbed MP4s and SRTs (git-ignored)
└── work/               # Intermediate processing cache (git-ignored)
```

---

## 📚 Complete Documentation Index

- 📖 **[User Manual](MANUAL.md)** — Step-by-step GUI & CLI walkthroughs and troubleshooting.
- 🏗️ **[Architecture Overview](docs/ARCHITECTURE.md)** — Module breakdown and DSP parameters.
- 📋 **[Software Requirements (SRS)](docs/SRS.md)** — Detailed functional & non-functional requirements.
- 📝 **[Changelog](docs/CHANGELOG.md)** — Version release notes.
- 🤝 **[Contributing Guidelines](docs/CONTRIBUTING.md)** — Developer setup and PR rules.
- 🛡️ **[Security Policy](docs/SECURITY.md)** — Security standards.

---

## 📄 License

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for details.

---

<div align="center">
Made with ❤️ for high-quality automated Hindi content localization.
</div>
