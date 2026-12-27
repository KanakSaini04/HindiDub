# Contributing to HindiDub

Thanks for helping improve **HindiDub**.

## Guidelines
1. **Keep Modules Focused:**
   - `app.py` — desktop GUI only
   - `dub.py` — pipeline orchestration
   - `voice_match.py` — speaker gender, age & emotion detection
   - `audio_master.py` — DSP, ducking & loudness mastering
2. **Never Commit Generated or Local Files:** Keep `.venv/`, `work/`, `output/`, `.idea/`, `__pycache__/`, and `*.exe` out of git.
3. **Check Syntax Before Committing:**
   ```powershell
   python -m py_compile app.py dub.py voice_match.py audio_master.py
   ```
4. **Update Docs:** Keep `MANUAL.md`, `docs/SRS.md`, `docs/ARCHITECTURE.md`, and `CHANGELOG.md` in sync with any feature or flag changes.
5. **Commit Messages:** Write short, clear imperative messages (e.g., `Add subtitle font selector`).
