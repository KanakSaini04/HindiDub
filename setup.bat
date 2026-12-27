@echo off
title HindiDub Setup Script
cd /d "%~dp0"

echo [1/3] Checking Python installation...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3.10+ is required but not found on PATH!
    pause
    exit /b 1
)

echo [2/3] Creating virtual environment (.venv)...
if not exist ".venv" (
    python -m venv .venv
)

echo [3/4] Installing dependencies from requirements.txt...
call .venv\Scripts\activate.bat
pip install --upgrade pip
pip install -r requirements.txt

echo [4/4] Checking FFmpeg installation...
ffmpeg -version >nul 2>&1
if errorlevel 1 (
    echo WARNING: FFmpeg not found on PATH!
    echo Install it with: winget install Gyan.FFmpeg
    pause
)

echo.
echo Setup completed successfully!
echo Launching HindiDub...
start "" ".venv\Scripts\pythonw.exe" "src\app.py"
