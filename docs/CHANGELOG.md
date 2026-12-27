# Changelog

All notable changes to **HindiDub** are documented here.

## [2.0.0] - 2026-12-27

### Added
- **Studio Audio Mastering (`audio_master.py`):** 44.1 kHz stereo `float32` mixing, `soxr` HQ resampling, 88 Hz HPF, 150–350 Hz de-mud, dynamic split-band de-esser, clarity lift, background EQ carve, voice-aware smooth ducking, stereo bus glue compressor, 2.2 s outro fade, and two-pass FFmpeg `loudnorm` (`-14.5 LUFS` / `-1.5 dBTP`).
- **Auto Voice Match (`voice_match.py`):** Per-line pitch/pace/energy/punctuation analysis for female/girl (`Swara`), child, male (`Madhur`), elder (deeper/slower), and emotion prosody shifts.
- **Optional Vocal Separation (`--separate-vocals`):** Strips original speech with `audio-separator`.
- **Native Desktop App (`HindiDub.exe` + `app.py` v2.0):** Dark GUI, custom icon, Voice Preview, BG Level & Ducking sliders, live 5-step progress bar, **Start Dub ↔ Cancel** toggle, **Recent Dubs** tab (`Play Latest`, `Show in Folder`, `Open Output`), and **Live Log** tab.
- **Full Documentation:** `README.md`, `requirements.txt`, `LICENSE`, `docs/MANUAL.md`, `docs/SRS.md`, `docs/ARCHITECTURE.md`, and `docs/CHANGELOG.md`.

### Changed
- Upgraded `dub.py` from hard-clipped 24 kHz mono mixing and flat `volume=0.15` to 44.1 kHz stereo mastered output with `flush=True` progress streaming.
