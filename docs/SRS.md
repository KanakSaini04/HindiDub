# Software Requirements Specification (SRS)

**Project:** HindiDub  
**Version:** 2.0.0  
**Author:** Kanak Saini  
**Date:** 2026-12-27  

## 1. Purpose
HindiDub is a Windows desktop application and CLI pipeline for translating and dubbing videos from any source language into Hindi with automatic speaker voice matching and studio-grade audio mastering.

## 2. Functional Requirements

| ID | Requirement | Status |
|----|-------------|--------|
| **FR-1** | Accept either a local video file or a YouTube URL as input. | Implemented |
| **FR-2** | Extract existing captions or transcribe automatically using `faster-whisper` (`medium`, CUDA if available). | Implemented |
| **FR-3** | Translate source dialogue from any language (`source="auto"`) to Hindi and export `.hi.srt` subtitles. | Implemented |
| **FR-4** | Auto-match per-line voice gender/age (`male`, `female`, `child`, `elder`) and emotion prosody (excited, soft, question) from the original audio. | Implemented |
| **FR-5** | Resample and mix in 44.1 kHz stereo float32 with voice shaping (88 Hz HPF, de-mud, de-esser, clarity lift), voice-aware ducking, bus glue, and two-pass `-14.5 LUFS` / `-1.5 dBTP` mastering. | Implemented |
| **FR-6** | Support optional original-vocal removal via `audio-separator` (`--separate-vocals`). | Implemented |
| **FR-7** | Provide a native Windows desktop app (`HindiDub.exe` → `app.py`) with Voice Preview, sliders, live 5-step progress bar, **Start Dub ↔ Cancel**, and **Recent Dubs** playback/folder access. | Implemented |
| **FR-8** | Cache intermediate downloads, translations, TTS clips, and stems inside `work/` for fast resume. | Implemented |

## 3. Non-Functional Requirements

| ID | Category | Requirement |
|----|----------|-------------|
| **NFR-1** | **Audio Quality** | Mastered output targets `-14.5 LUFS` integrated loudness and `-1.5 dBTP` true-peak ceiling with zero hard clipping. |
| **NFR-2** | **Responsiveness** | GUI runs `dub.py` in a background worker thread so controls and Cancel stay responsive. |
| **NFR-3** | **Process Safety** | Cancel terminates the full subprocess tree (`taskkill /F /T /PID`) on Windows. |
| **NFR-4** | **Maintainability** | Pipeline, voice matching, DSP mastering, and GUI are separated into focused modules (`dub.py`, `voice_match.py`, `audio_master.py`, `app.py`). |
| **NFR-5** | **Repo Hygiene** | `.venv/`, `work/`, `output/`, `.idea/`, `__pycache__/`, and `*.exe` are excluded by `.gitignore`. |

## 4. Constraints
- Windows 10/11 (64-bit) with FFmpeg/FFprobe installed on `PATH`.
- Requires internet access for YouTube fetch, translation, and `edge-tts` synthesis.
- Pitch-based auto-matching is heuristic; noisy or overlapping speakers may occasionally misclassify.
