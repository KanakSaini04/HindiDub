@echo off
title HindiDub Desktop Launcher
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "src\app.py"
) else (
    echo [.venv] Virtual environment not found! Running setup.bat...
    call setup.bat
)
