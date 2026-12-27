@echo off
title HindiDub Setup Script
cd /d "%~dp0"

echo [1/5] Checking Python installation...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.10+ is required but not found on PATH!
    pause
    exit /b 1
)

echo [2/5] Creating virtual environment (.venv)...
if not exist ".venv" (
    python -m venv .venv
)

echo [3/5] Installing dependencies from requirements.txt...
call .venv\Scripts\activate.bat
pip install --upgrade pip
pip install -r requirements.txt

echo [4/5] Checking FFmpeg installation...
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo WARNING: FFmpeg not found on PATH!
    echo Install it with: winget install Gyan.FFmpeg
    pause
)

echo [5/5] Pre-downloading AI models (one-time)...
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
python -c "from faster_whisper.utils import download_model; print('  - Whisper large-v3-turbo...'); download_model('large-v3-turbo')"
python -c "from audio_separator.separator import Separator; print('  - Vocal separator UVR-MDX-NET-Inst_HQ_3.onnx...'); s = Separator(); s.load_model('UVR-MDX-NET-Inst_HQ_3.onnx')"

echo.
echo Setup completed successfully!
echo Launching HindiDub...
start "" ".venv\Scripts\pythonw.exe" "src\app.py"
