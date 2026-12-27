#!/usr/bin/env python3
"""
HindiDub Desktop App (v2.0)
Modern dark-themed Windows GUI connected live to C:\\HindiDub\\dub.py.
Zero extra pip dependencies beyond Python's stdlib tkinter + existing venv.
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

BASE = Path(__file__).resolve().parent.parent
DUB_SCRIPT = BASE / "src" / "dub.py"
OUT_DIR = BASE / "output"
WORK_DIR = BASE / "work"
ICON_PATH = BASE / "assets" / "hindidub.ico"
PYTHON = BASE / ".venv" / "Scripts" / "python.exe"
if not PYTHON.exists():
    PYTHON = Path(sys.executable)

BG = "#0d1117"
CARD = "#161b22"
INPUT_BG = "#0b0f14"
BORDER = "#2a313c"
TEXT = "#f0f3f6"
MUTED = "#8b949e"
ACCENT = "#2563eb"
ACCENT_HOVER = "#1d4ed8"
DANGER = "#dc2626"
OK = "#16a34a"
PILL_IDLE = "#21262d"
PILL_ACTIVE = "#2563eb"
PILL_DONE = "#166534"

STEPS = ["1. Video", "2. Translate", "3. Voice", "4. Sync", "5. Master"]
VOICE_OPTIONS = {
    "Madhur (Male)": "hi-IN-MadhurNeural",
    "Swara (Female)": "hi-IN-SwaraNeural",
}


class HindiDubApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("HindiDub")
        w, h = 920, 700
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 20)}")
        self.root.minsize(780, 600)
        self.root.configure(bg=BG)
        if ICON_PATH.exists():
            try:
                self.root.iconbitmap(str(ICON_PATH))
            except Exception:
                pass
        if sys.platform == "win32":
            try:
                import ctypes
                self.root.update_idletasks()
                hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(1)), ctypes.sizeof(ctypes.c_int))
            except Exception:
                pass

        self.proc: subprocess.Popen | None = None
        self.is_running = False
        self.canceled = False
        self.started_at = 0.0
        self.current_step = 0
        self.step_labels: list[tk.Label] = []
        self.last_output: Path | None = None

        self._setup_styles()
        self._build_ui()
        self._refresh_recent()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "TCombobox",
            fieldbackground=INPUT_BG,
            background=CARD,
            foreground=TEXT,
            arrowcolor=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
        )
        style.map("TCombobox", fieldbackground=[("readonly", INPUT_BG)], foreground=[("readonly", TEXT)])
        style.configure(
            "Dub.Horizontal.TProgressbar",
            troughcolor=INPUT_BG,
            background=ACCENT,
            bordercolor=BORDER,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=8,
        )
        style.configure(
            "Modern.Horizontal.TScale",
            background=CARD,
            troughcolor=INPUT_BG,
            bordercolor=BORDER,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            sliderthickness=14,
        )
        style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=[0, 0, 0, 0], lightcolor=BG, darkcolor=BG)
        style.layout("TNotebook", [("TNotebook.client", {"sticky": "nswe"})])
        style.configure(
            "TNotebook.Tab",
            background=BG,
            foreground=MUTED,
            padding=(16, 8),
            borderwidth=0,
            lightcolor=BG,
            darkcolor=BG,
            focuscolor=CARD,
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", CARD), ("active", PILL_IDLE)],
            foreground=[("selected", TEXT), ("active", TEXT)],
            lightcolor=[("selected", CARD)],
            darkcolor=[("selected", CARD)],
        )

    def _build_ui(self) -> None:
        outer = tk.Frame(self.root, bg=BG, padx=20, pady=16)
        outer.pack(fill="both", expand=True)

        # Header
        hdr = tk.Frame(outer, bg=BG)
        hdr.pack(fill="x", pady=(0, 12))
        left_hdr = tk.Frame(hdr, bg=BG)
        left_hdr.pack(side="left")
        title_row = tk.Frame(left_hdr, bg=BG)
        title_row.pack(anchor="w")
        tk.Label(title_row, text="HindiDub", bg=BG, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(side="left")
        tk.Label(
            title_row, text="  v2.0  ", bg=PILL_IDLE, fg=MUTED,
            font=("Segoe UI", 8, "bold"), padx=4, pady=1,
        ).pack(side="left", padx=(8, 0), pady=(4, 0))
        tk.Label(
            left_hdr,
            text="Studio-mastered Hindi video dubbing  •  -14.5 LUFS  •  Voice-aware ducking",
            bg=BG, fg=MUTED, font=("Segoe UI", 9),
        ).pack(anchor="w")

        # Main Card
        card = tk.Frame(outer, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=18, pady=16)
        card.pack(fill="x")

        tk.Label(card, text="VIDEO FILE OR YOUTUBE URL", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).grid(
            row=0, column=0, columnspan=4, sticky="w"
        )
        self.input_var = tk.StringVar()
        tk.Entry(
            card, textvariable=self.input_var, bg=INPUT_BG, fg=TEXT,
            insertbackground=TEXT, relief="flat", font=("Segoe UI", 10),
            highlightbackground=BORDER, highlightthickness=1,
        ).grid(row=1, column=0, columnspan=3, sticky="ew", ipady=7, pady=(4, 14))
        tk.Button(
            card, text="Browse...", command=self._browse, bg=PILL_IDLE, fg=TEXT,
            activebackground=BORDER, activeforeground=TEXT, relief="flat",
            font=("Segoe UI", 9, "bold"), padx=14, pady=6, cursor="hand2",
        ).grid(row=1, column=3, padx=(10, 0), pady=(4, 14), sticky="ew")

        # Voice + Preview
        tk.Label(card, text="HINDI VOICE", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).grid(row=2, column=0, sticky="w")
        voice_frame = tk.Frame(card, bg=CARD)
        voice_frame.grid(row=3, column=0, sticky="ew", pady=(4, 14), padx=(0, 14))
        self.voice_label_var = tk.StringVar(value="Madhur (Male)")
        ttk.Combobox(
            voice_frame, textvariable=self.voice_label_var,
            values=list(VOICE_OPTIONS.keys()), state="readonly", font=("Segoe UI", 9),
        ).pack(side="left", fill="x", expand=True)
        self.preview_btn = tk.Button(
            voice_frame, text="Preview", command=self._preview_voice,
            bg=PILL_IDLE, fg=TEXT, activebackground=BORDER, activeforeground=TEXT,
            relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=4, cursor="hand2",
        )
        self.preview_btn.pack(side="left", padx=(6, 0))

        # BG Level Slider
        bg_hdr = tk.Frame(card, bg=CARD)
        bg_hdr.grid(row=2, column=1, sticky="ew", padx=(0, 14))
        tk.Label(bg_hdr, text="BG LEVEL", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(side="left")
        self.bg_val_lbl = tk.Label(bg_hdr, text="-6.0 dB", bg=CARD, fg=TEXT, font=("Segoe UI", 8, "bold"))
        self.bg_val_lbl.pack(side="right")
        self.bg_db_var = tk.DoubleVar(value=-6.0)
        ttk.Scale(
            card, from_=-24.0, to=0.0, orient="horizontal",
            variable=self.bg_db_var, style="Modern.Horizontal.TScale",
            command=lambda v: self.bg_val_lbl.configure(text=f"{round(float(v)*2)/2:.1f} dB"),
        ).grid(row=3, column=1, sticky="ew", pady=(4, 14), padx=(0, 14))

        # Ducking Slider
        dk_hdr = tk.Frame(card, bg=CARD)
        dk_hdr.grid(row=2, column=2, columnspan=2, sticky="ew")
        tk.Label(dk_hdr, text="DUCKING", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(side="left")
        self.dk_val_lbl = tk.Label(dk_hdr, text="-12.0 dB", bg=CARD, fg=TEXT, font=("Segoe UI", 8, "bold"))
        self.dk_val_lbl.pack(side="right")
        self.duck_db_var = tk.DoubleVar(value=-12.0)
        ttk.Scale(
            card, from_=-24.0, to=0.0, orient="horizontal",
            variable=self.duck_db_var, style="Modern.Horizontal.TScale",
            command=lambda v: self.dk_val_lbl.configure(text=f"{round(float(v)*2)/2:.1f} dB"),
        ).grid(row=3, column=2, columnspan=2, sticky="ew", pady=(4, 14))

        opts_row = tk.Frame(card, bg=CARD)
        opts_row.grid(row=4, column=0, columnspan=4, sticky="w", pady=(0, 8))
        tk.Label(opts_row, text="Engine:", bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 6))
        self.engine_var = tk.StringVar(value="Clone Original Voices (IndicF5)")
        ttk.Combobox(
            opts_row, textvariable=self.engine_var,
            values=["Fast (Edge-TTS)", "Real Characters (IndicF5)", "Clone Original Voices (IndicF5)"],
            state="readonly", width=29, font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 16))
        self.auto_voice_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opts_row, text="Auto-match voices",
            variable=self.auto_voice_var, bg=CARD, fg=TEXT, selectcolor=INPUT_BG,
            activebackground=CARD, activeforeground=TEXT, font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 14))
        self.sep_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opts_row, text="Strip original speech",
            variable=self.sep_var, bg=CARD, fg=TEXT, selectcolor=INPUT_BG,
            activebackground=CARD, activeforeground=TEXT, font=("Segoe UI", 9),
        ).pack(side="left")

        trim_row = tk.Frame(card, bg=CARD)
        trim_row.grid(row=5, column=0, columnspan=4, sticky="w", pady=(0, 12))
        tk.Label(trim_row, text="TRIM (optional):", bg=CARD, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 8))
        tk.Label(trim_row, text="Start", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        self.start_var = tk.StringVar(value="")
        tk.Entry(
            trim_row, textvariable=self.start_var, bg=INPUT_BG, fg=TEXT,
            insertbackground=TEXT, relief="flat", width=8, font=("Segoe UI", 9),
            highlightbackground=BORDER, highlightthickness=1,
        ).pack(side="left", ipady=3, padx=(0, 12))
        tk.Label(trim_row, text="End", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        self.end_var = tk.StringVar(value="")
        tk.Entry(
            trim_row, textvariable=self.end_var, bg=INPUT_BG, fg=TEXT,
            insertbackground=TEXT, relief="flat", width=8, font=("Segoe UI", 9),
            highlightbackground=BORDER, highlightthickness=1,
        ).pack(side="left", ipady=3, padx=(0, 10))
        tk.Label(trim_row, text="e.g. 00:10 to 01:30 (leave blank for full video)", bg=CARD, fg=MUTED, font=("Segoe UI", 8)).pack(side="left")

        # Step Pills + Progress Bar
        pill_row = tk.Frame(card, bg=CARD)
        pill_row.grid(row=6, column=0, columnspan=4, sticky="ew", pady=(0, 6))
        for i, label in enumerate(STEPS):
            lbl = tk.Label(
                pill_row, text=label, bg=PILL_IDLE, fg=MUTED,
                font=("Segoe UI", 8, "bold"), padx=10, pady=4,
            )
            lbl.pack(side="left", expand=True, fill="x", padx=(0 if i == 0 else 4, 0))
            self.step_labels.append(lbl)

        self.progress = ttk.Progressbar(
            card, style="Dub.Horizontal.TProgressbar", mode="determinate", maximum=100, value=0
        )
        self.progress.grid(row=7, column=0, columnspan=4, sticky="ew", pady=(0, 14))

        # Actions
        btn_row = tk.Frame(card, bg=CARD)
        btn_row.grid(row=8, column=0, columnspan=4, sticky="ew")

        self.go_btn = tk.Button(
            btn_row, text="Start Dub", command=self._toggle_run,
            bg=ACCENT, fg="#ffffff", activebackground=ACCENT_HOVER, activeforeground="#ffffff",
            relief="flat", font=("Segoe UI", 10, "bold"), padx=22, pady=8, cursor="hand2",
        )
        self.go_btn.pack(side="left")

        self.play_btn = tk.Button(
            btn_row, text="Play Latest", command=self._play_latest,
            bg=PILL_IDLE, fg=TEXT, activebackground=BORDER, activeforeground=TEXT,
            relief="flat", font=("Segoe UI", 9, "bold"), padx=14, pady=8, cursor="hand2",
        )
        self.play_btn.pack(side="left", padx=(10, 0))

        tk.Button(
            btn_row, text="Open Output", command=self._open_output,
            bg=PILL_IDLE, fg=TEXT, activebackground=BORDER, activeforeground=TEXT,
            relief="flat", font=("Segoe UI", 9), padx=14, pady=8, cursor="hand2",
        ).pack(side="left", padx=(8, 0))

        self.status_lbl = tk.Label(btn_row, text="Ready.", bg=CARD, fg=MUTED, font=("Segoe UI", 9, "bold"))
        self.status_lbl.pack(side="right")

        card.columnconfigure(0, weight=3)
        card.columnconfigure(1, weight=2)
        card.columnconfigure(2, weight=2)
        card.columnconfigure(3, weight=0)

        # Bottom Tabs: Recent Dubs & Live Log
        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True, pady=(14, 0))

        recent_tab = tk.Frame(self.tabs, bg=CARD, padx=12, pady=10)
        log_tab = tk.Frame(self.tabs, bg=CARD, padx=10, pady=10)
        self.tabs.add(recent_tab, text="Recent Dubs")
        self.tabs.add(log_tab, text="Live Log")

        r_bar = tk.Frame(recent_tab, bg=CARD)
        r_bar.pack(fill="x", pady=(0, 6))
        tk.Label(r_bar, text="Double-click a video to play", bg=CARD, fg=MUTED, font=("Segoe UI", 8)).pack(side="left")
        tk.Button(
            r_bar, text="Refresh", command=self._refresh_recent,
            bg=PILL_IDLE, fg=TEXT, relief="flat", font=("Segoe UI", 8), padx=10, pady=3, cursor="hand2",
        ).pack(side="right")
        tk.Button(
            r_bar, text="Show in Folder", command=self._reveal_selected,
            bg=PILL_IDLE, fg=TEXT, relief="flat", font=("Segoe UI", 8), padx=10, pady=3, cursor="hand2",
        ).pack(side="right", padx=(0, 6))
        tk.Button(
            r_bar, text="Play Selected", command=self._play_selected,
            bg=PILL_IDLE, fg=TEXT, relief="flat", font=("Segoe UI", 8, "bold"), padx=10, pady=3, cursor="hand2",
        ).pack(side="right", padx=(0, 6))

        self.recent_list = tk.Listbox(
            recent_tab, bg=INPUT_BG, fg=TEXT, selectbackground=ACCENT, selectforeground="#ffffff",
            relief="flat", font=("Segoe UI", 9), highlightbackground=BORDER, highlightthickness=1,
            activestyle="none",
        )
        self.recent_list.pack(fill="both", expand=True)
        self.recent_list.bind("<Double-Button-1>", lambda _e: self._play_selected())
        self.recent_paths: list[Path] = []

        self.log = scrolledtext.ScrolledText(
            log_tab, bg=INPUT_BG, fg=TEXT, insertbackground=TEXT,
            relief="flat", font=("Consolas", 9),
            highlightbackground=BORDER, highlightthickness=1, state="disabled",
        )
        self.log.pack(fill="both", expand=True)

    def _set_step(self, step: int) -> None:
        """Highlight steps 1..5 (0 = reset, 6 = all done)."""
        self.current_step = step
        for idx, lbl in enumerate(self.step_labels, start=1):
            if step == 6 or idx < step:
                lbl.configure(bg=PILL_DONE, fg="#dcfce7")
            elif idx == step:
                lbl.configure(bg=PILL_ACTIVE, fg="#ffffff")
            else:
                lbl.configure(bg=PILL_IDLE, fg=MUTED)
        pct = 0 if step <= 0 else (100 if step >= 6 else min(95, (step - 1) * 20 + 10))
        self.progress["value"] = pct

    def _browse(self) -> None:
        path = filedialog.askopenfilename(
            title="Select Video",
            filetypes=[("Video files", "*.mp4 *.mkv *.mov *.avi *.webm"), ("All files", "*.*")],
        )
        if path:
            self.input_var.set(path)

    def _open_output(self) -> None:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(OUT_DIR))

    def _refresh_recent(self) -> None:
        self.recent_list.delete(0, "end")
        self.recent_paths = []
        if not OUT_DIR.exists():
            return
        files = sorted(
            [p for p in OUT_DIR.glob("*.mp4") if p.is_file()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for p in files:
            mb = p.stat().st_size / (1024.0 * 1024.0)
            self.recent_list.insert("end", f"  {p.name}   ({mb:.1f} MB)")
            self.recent_paths.append(p)
        if self.recent_paths:
            self.last_output = self.recent_paths[0]

    def _play_selected(self) -> None:
        sel = self.recent_list.curselection()
        if not sel:
            self._play_latest()
            return
        path = self.recent_paths[sel[0]]
        if path.exists():
            os.startfile(str(path))

    def _reveal_selected(self) -> None:
        sel = self.recent_list.curselection()
        path = self.recent_paths[sel[0]] if sel else self.last_output
        if path and path.exists():
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            self._open_output()

    def _play_latest(self) -> None:
        self._refresh_recent()
        if self.last_output and self.last_output.exists():
            os.startfile(str(self.last_output))
        else:
            messagebox.showinfo("HindiDub", "No dubbed videos yet.")

    def _preview_voice(self) -> None:
        voice = VOICE_OPTIONS[self.voice_label_var.get()]
        self.preview_btn.configure(state="disabled", text="...")
        threading.Thread(target=self._preview_worker, args=(voice,), daemon=True).start()

    def _preview_worker(self, voice: str) -> None:
        WORK_DIR.mkdir(parents=True, exist_ok=True)
        out_mp3 = WORK_DIR / f"preview_{voice}.mp3"
        sample = "नमस्ते, यह हिंदी डब आवाज का एक छोटा नमूना है।"
        try:
            if not out_mp3.exists():
                import edge_tts
                asyncio.run(edge_tts.Communicate(sample, voice).save(str(out_mp3)))
            os.startfile(str(out_mp3))
        except Exception as exc:
            self.root.after(0, lambda: messagebox.showerror("HindiDub", f"Voice preview failed:\n{exc}"))
        finally:
            self.root.after(0, lambda: self.preview_btn.configure(state="normal", text="Preview"))

    def _append_log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")
        m = re.search(r"\[([1-5])/5\]", text)
        if m:
            self._set_step(int(m.group(1)))
        mt = re.search(r"Translated\s+(\d+)/(\d+)", text)
        if mt and int(mt.group(2)) > 0:
            ratio = int(mt.group(1)) / int(mt.group(2))
            self.progress["value"] = 20 + ratio * 20
        mv = re.search(r"TTS\s+(\d+)/(\d+)", text)
        if mv and int(mv.group(2)) > 0:
            ratio = int(mv.group(1)) / int(mv.group(2))
            self.progress["value"] = 40 + ratio * 25
        if "Mastering" in text:
            self.progress["value"] = 85
        elif "Saving " in text:
            self.progress["value"] = 95

    def _clear_log(self) -> None:
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _set_running_ui(self, running: bool) -> None:
        self.is_running = running
        if running:
            self.go_btn.configure(text="Cancel", bg=DANGER, activebackground="#b91c1c")
        else:
            self.go_btn.configure(text="Start Dub", bg=ACCENT, activebackground=ACCENT_HOVER)

    def _tick_timer(self) -> None:
        if not self.is_running:
            return
        sec = int(time.perf_counter() - self.started_at)
        step_txt = f"Step {self.current_step}/5  •  " if 1 <= self.current_step <= 5 else ""
        self.status_lbl.configure(text=f"{step_txt}{sec}s", fg=MUTED)
        self.root.after(500, self._tick_timer)

    def _toggle_run(self) -> None:
        if self.is_running:
            self.canceled = True
            self.status_lbl.configure(text="Canceling...", fg=MUTED)
            proc = self.proc
            if proc is not None and proc.poll() is None:
                try:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            return

        inp = self.input_var.get().strip()
        if not inp:
            messagebox.showwarning("HindiDub", "Please enter a YouTube URL or pick a video file.")
            return

        voice = VOICE_OPTIONS[self.voice_label_var.get()]
        cmd = [
            str(PYTHON), "-u", str(DUB_SCRIPT), inp,
            "--voice", voice,
            "--bg-db", f"{float(self.bg_db_var.get()):.1f}",
            "--duck-db", f"{float(self.duck_db_var.get()):.1f}",
        ]
        eng = self.engine_var.get()
        if "Clone" in eng:
            cmd.extend(["--engine", "clone"])
        elif "IndicF5" in eng:
            cmd.extend(["--engine", "indicf5"])
        if not self.auto_voice_var.get():
            cmd.append("--no-auto-voice")
        if self.sep_var.get():
            cmd.append("--separate-vocals")
        else:
            cmd.append("--keep-original-vocals")
        if self.start_var.get().strip():
            cmd.extend(["--start", self.start_var.get().strip()])
        if self.end_var.get().strip():
            cmd.extend(["--end", self.end_var.get().strip()])

        self._clear_log()
        self._set_step(1)
        self.tabs.select(1)
        self.canceled = False
        self.started_at = time.perf_counter()
        self._set_running_ui(True)
        self._tick_timer()
        threading.Thread(target=self._run_worker, args=(cmd,), daemon=True).start()

    def _run_worker(self, cmd: list[str]) -> None:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        rc = -1
        try:
            self.proc = subprocess.Popen(
                cmd, cwd=str(BASE), env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                creationflags=flags,
            )
            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                self.root.after(0, self._append_log, line.replace("\r", "\n"))
            rc = self.proc.wait()
        except Exception as exc:
            self.root.after(0, self._append_log, f"\nError: {exc}\n")
        finally:
            self.proc = None
            elapsed = round(time.perf_counter() - self.started_at, 1)
            self.root.after(0, self._on_finished, rc, elapsed)

    def _on_finished(self, rc: int, elapsed: float) -> None:
        self._set_running_ui(False)
        self._refresh_recent()
        if self.canceled:
            self._set_step(0)
            self.status_lbl.configure(text="Canceled.", fg=MUTED)
            self._append_log("\n[Canceled]\n")
        elif rc == 0:
            self._set_step(6)
            self.tabs.select(0)
            self.status_lbl.configure(text=f"Done in {elapsed}s", fg=OK)
        else:
            self.status_lbl.configure(text=f"Failed (exit {rc})", fg=DANGER)

    def _on_close(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)], capture_output=True)
            except Exception:
                pass
        self.root.destroy()


def main() -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    root = tk.Tk()
    if sys.platform == "win32":
        try:
            dpi = root.winfo_fpixels("1i")
            root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass
    HindiDubApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
