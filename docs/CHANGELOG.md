# Changelog

All notable changes to **HindiDub** are documented here.

## [2.1.0] - 2026-12-27 (Locked Release)

### Fixed
- **Whisper PyAV Crash:** Decodes audio via FFmpeg into 16 kHz mono `float32` NumPy arrays before calling `faster-whisper`.
- **Whisper CUDA DLL Loading:** Auto-registers pip-installed `nvidia/*/bin` DLL directories on Windows and falls back cleanly to CPU (`int8`) if GPU fails.
- **Silent English Fallback in Translation:** Added Google Translate (`gtx`) backup and Devanagari validation so untranslated English is never cached or dubbed.
- **YouTube Cache Reuse:** Checks local `work/<id>/video.mp4` before calling `yt-dlp`, and prints real stderr on failures.
- **Speech Sync & Overlap:** Trims leading/trailing silence on TTS clips, chains FFmpeg `atempo` safely, hard-clamps lines to their speaking slot, and dynamically fits the final line before video end (up to `1.2s` earlier start / `3.0×` tempo).
- **IndicF5 Short/Glitched Clips:** Detects 1-word, empty, or high-ZCR screech clips and regenerates them cleanly with Edge-TTS.
- **BGM/SFX Clarity:** Raised defaults to `-2.0 dB` base / `-5.0 dB` ducking with vocal separation enabled by default.

### Added
- **Parallel Vocal Separation:** Runs `UVR-MDX-NET-Inst_HQ_3.onnx` in a background thread alongside transcription, translation, voice analysis, and TTS.
- **Clean Hindi Subtitle Separation:** Moves generated `.hi.srt` files into `output/subtitles/`.
- **One-Time Model Pre-Download:** Added step `[5/5]` to `setup.bat` to pre-download `large-v3-turbo` and `UVR-MDX-NET-Inst_HQ_3.onnx`.
- **Experimental Original Voice Cloning (`--engine clone`):** Optional zero-shot cloning from isolated vocal stems via `indicf5_bridge.py`.
- **Portability Env Vars:** `HINDIDUB_INDICF5_PY` and `HINDIDUB_SEEDS_DIR` for forked environments.

### Changed
- **Structural Reform:** All Python source organized under `src/`, icon under `assets/`, tests under `tests/`, and supporting docs under `docs/`.
- **Default Engine:** Locked to `indicf5` (clean Hindi seeds) for glitch-free natural speech.
- **UI Polish:** Windows DPI awareness, dark title bar, flat `ttk.Scale` sliders, Start/End trim controls, and centered `920×700` layout.

## [2.0.0] - 2026-12-27

### Added
- **Studio Audio Mastering (`audio_master.py`):** 44.1 kHz stereo `float32` mixing, `soxr` HQ resampling, 88 Hz HPF, 150–350 Hz de-mud, dynamic split-band de-esser, clarity lift, background EQ carve, voice-aware smooth ducking, stereo bus glue compressor, 2.2 s outro fade, and two-pass FFmpeg `loudnorm` (`-14.5 LUFS` / `-1.5 dBTP`).
- **Auto Voice Match (`voice_match.py`):** Per-line pitch/pace/energy/punctuation analysis for female/girl (`Swara`), child, male (`Madhur`), elder (deeper/slower), and emotion prosody shifts.
- **Native Desktop App (`HindiDub.exe` + `app.py` v2.0):** Dark GUI, Voice Preview, sliders, live 5-step progress bar, **Start Dub ↔ Cancel**, **Recent Dubs**, and **Live Log**.
