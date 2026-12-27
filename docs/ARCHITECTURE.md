# System Architecture

High-level architecture of **HindiDub v2.0**.

## 1. Pipeline Diagram

```mermaid
flowchart LR
    EXE["HindiDub.exe\n(Native Launcher)"] --> GUI["app.py\n(tkinter v2.0 GUI)"]
    GUI -->|"subprocess + live stdout"| DUB["dub.py\n(Orchestrator)"]
    DUB -->|"Step 1"| IN["yt-dlp / faster-whisper\n(source.srt)"]
    DUB -->|"Step 2"| TR["GoogleTranslator\n(any lang -> Hindi)"]
    DUB -->|"Step 3a"| VM["voice_match.py\n(F0 + energy + pace)"]
    VM --> TTS["edge-tts\n(Swara / Madhur + prosody)"]
    DUB -->|"Step 4"| AM1["audio_master.py\n(shape_voice_clip, 44.1kHz)"]
    DUB -->|"Step 5 optional"| SEP["audio-separator\n(instrumental stem)"]
    AM1 --> AM2["audio_master.py\n(ducking, glue, -14.5 LUFS)"]
    SEP --> AM2
    AM2 --> OUT["output/*_hindi.mp4\n& *.hi.srt"]
```

## 2. Module Responsibilities

| File | Responsibility |
|------|----------------|
| `HindiDub.exe` | Tiny native Win32 GUI launcher (no console flash, embedded `hindidub.ico`) that spawns `.venv\Scripts\pythonw.exe app.py`. |
| `app.py` | Dark desktop UI with sliders, Voice Preview, real-time stdout progress parser (`Translated X/Y`, `TTS X/Y`, `Mastering`, `Saving`), **Cancel**, and **Recent Dubs** browser. |
| `dub.py` | Coordinates download/transcription, subtitle cleaning/merging, batched Hindi translation, TTS generation, sync/tempo alignment, optional vocal separation, and FFmpeg muxing. |
| `voice_match.py` | Estimates median voiced pitch (`librosa.yin`), speaking pace (chars/sec), relative RMS energy, and punctuation per cue to assign gender, age, and emotion prosody. |
| `audio_master.py` | Pure DSP & mastering engine: `soxr` HQ resampling, 88 Hz HPF, 150–350 Hz de-mud, dynamic split-band de-esser, clarity lift, background EQ carve, smooth ducking, bus glue compressor, 2.2 s outro fade, and two-pass FFmpeg `loudnorm`. |

## 3. DSP & Mastering Parameters

- **Sample Rate / Format:** `44,100 Hz`, stereo, `float32` internal
- **Voice HPF:** `88 Hz`, 3rd-order Butterworth
- **Voice De-Mud:** `150–350 Hz` bandstop blend (`0.48` dry / `0.52` filtered)
- **De-Esser:** `5.5–8.0 kHz` dynamic split-band (`-30.5 dB` threshold, `8.0 dB` max reduction)
- **Background Carve:** `180–380 Hz` & `1.0–3.5 kHz` gentle bandstop blend
- **Ducking:** `-12.0 dB` default (`50 ms` attack / `220 ms` release)
- **Master Bus Glue:** `-14.0 dB` threshold, `1.6:1` ratio (`25 ms` / `220 ms`)
- **Loudness Target:** `-14.5 LUFS`, `-1.5 dBTP` true-peak ceiling
