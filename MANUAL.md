# HindiDub — User Manual

Step-by-step guide to using **HindiDub v2.0** on Windows.

## 1. Prerequisites
- **OS:** Windows 10 / 11 (64-bit)
- **Python:** Python 3.10+ inside `.venv/` with `pip install -r requirements.txt`
- **FFmpeg / FFprobe:** Must be installed and available on system `PATH`
- **Internet:** Required for YouTube download (`yt-dlp`), Google translation, and `edge-tts` voice synthesis

## 2. Launching the Desktop App
1. Double-click **`HindiDub.exe`** inside `C:\HindiDub\`.
2. Right-click **`HindiDub.exe`** → **Pin to taskbar** or **Create shortcut** on Desktop for one-click access.
3. No black console window opens — the launcher runs `.venv\Scripts\pythonw.exe app.py` directly.

## 3. Dubbing a Video (GUI)
1. **Video File or YouTube URL:** Paste any YouTube link or click **Browse...** to select a local `.mp4`, `.mkv`, `.mov`, `.avi`, or `.webm` file.
2. **Hindi Voice & Preview:** Choose `Madhur (Male)` or `Swara (Female)` as default/fallback voice. Click **Preview** to listen to a short Hindi sample.
3. **BG Level (dB):** Controls overall background audio level (default: `-6.0 dB`).
4. **Ducking (dB):** How much the background dips while Hindi speech plays (default: `-12.0 dB`).
5. **Auto-match voices (girl/male/elder + emotion):** Checked by default. Automatically analyzes each line's original audio to match gender, age, and emotion prosody.
6. **Strip original speech:** Optional (`--separate-vocals`). Removes the original speaker's voice while keeping music and SFX. Slower, cleanest result.
7. **Start Dub / Cancel:** Click **Start Dub** to begin. Watch the live 5-step progress bar (`1. Video` → `2. Translate` → `3. Voice` → `4. Sync` → `5. Master`). Click **Cancel** anytime to stop immediately.
8. **Recent Dubs:** Double-click any video to play, or use **Play Latest**, **Show in Folder**, and **Open Output**. All outputs (`*_hindi.mp4` and `*.hi.srt`) are saved in `C:\HindiDub\output\`.

## 4. Command-Line Usage

```powershell
python dub.py "<input_url_or_path>" [options]
```

| Flag | Default | Description |
|------|---------|-------------|
| `--voice` | `hi-IN-MadhurNeural` | Default/fallback Edge-TTS Hindi voice |
| `--engine` | `edge` | TTS engine (`edge` for Edge-TTS cloud, `indicf5` for IndicF5 character seeds) |
| `--no-auto-voice` | off | Turn off automatic gender/age/emotion voice matching |
| `--separate-vocals` | off | Strip original vocals using `audio-separator` |
| `--bg-db` | `-6.0` | Base background level in dB |
| `--duck-db` | `-12.0` | Background ducking amount during speech in dB |

## 5. Troubleshooting

| Issue | Fix |
|-------|-----|
| **`ffmpeg` not found** | Install FFmpeg and add its `bin\` folder to Windows `PATH` |
| **Translation or TTS retries slowly** | Check your internet connection; cached lines are saved in `work\` so re-runs resume fast |
| **Wrong voice detected on a noisy line** | Uncheck **Auto-match voices** to lock one voice, or check **Strip original speech** |
| **App won't start** | Confirm `.venv\Scripts\pythonw.exe` and `app.py` exist in `C:\HindiDub\` |
| **Disk space growing** | Delete old folders inside `C:\HindiDub\work\` after finishing a project |
