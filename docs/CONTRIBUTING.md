# Contributing to HindiDub

Thanks for helping improve **HindiDub**.

## Guidelines
1. **Keep Modules Focused (`src/`):**
   - `src/app.py` — desktop GUI only
   - `src/dub.py` — pipeline orchestration & CLI
   - `src/voice_match.py` — speaker clustering, gender, age & emotion detection
   - `src/audio_master.py` — DSP, ducking & loudness mastering
   - `src/indicf5_bridge.py` — IndicF5 synthesis bridge (read-only seeds)
2. **Never Commit Generated or Local Files:** Keep `.venv/`, `work/`, `output/`, `.idea/`, `__pycache__/`, and `*.exe` out of git.
3. **Check Syntax & Tests Before Committing:**
   ```powershell
   python -m py_compile src\app.py src\dub.py src\voice_match.py src\audio_master.py src\indicf5_bridge.py
   python -m unittest discover -s tests -v
   ```
4. **Update Docs:** Keep `README.md`, `MANUAL.md`, `docs/SRS.md`, `docs/ARCHITECTURE.md`, and `docs/CHANGELOG.md` in sync with any feature or flag changes.
5. **Commit Messages:** Write short, clear imperative messages (e.g., `Add subtitle font selector`).
