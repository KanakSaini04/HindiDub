#!/usr/bin/env python3
"""
HindiDub Desktop App
Simple native Windows GUI for C:\\HindiDub\\dub.py (zero extra pip deps).
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

BASE = Path(__file__).resolve().parent
DUB_SCRIPT = BASE / "dub.py"
OUT_DIR = BASE / "output"
ICON_PATH = BASE / "hindidub.ico"
PYTHON = BASE / ".venv" / "Scripts" / "python.exe"
if not PYTHON.exists():
    PYTHON = Path(sys.executable)

BG = "#121417"
CARD = "#1b1f24"
INPUT_BG = "#0f1115"
BORDER = "#2b313a"
TEXT = "#eef1f4"
MUTED = "#9aa4b2"
ACCENT = "#2563eb"
DANGER = "#ef4444"
OK = "#22c55e"


class HindiDubApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("HindiDub")
        self.root.geometry("760x560")
        self.root.minsize(640, 480)
        self.root.configure(bg=BG)
        if ICON_PATH.exists():
            try:
                self.root.iconbitmap(str(ICON_PATH))
            except Exception:
                pass

        self.proc: subprocess.Popen | None = None
        self.is_running = False
        self.canceled = False
        self.started_at = 0.0

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground=INPUT_BG, background=CARD, foreground=TEXT, arrowcolor=TEXT)

        outer = tk.Frame(self.root, bg=BG, padx=18, pady=16)
        outer.pack(fill="both", expand=True)

        tk.Label(outer, text="HindiDub", bg=BG, fg=TEXT, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(
            outer,
            text="Free Hindi video dubber with studio mastering (-14.5 LUFS / ducking)",
            bg=BG, fg=MUTED, font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(0, 12))

        card = tk.Frame(outer, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=16, pady=14)
        card.pack(fill="x")

        tk.Label(card, text="Video file or YouTube URL", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w")
        self.input_var = tk.StringVar()
        inp_entry = tk.Entry(
            card, textvariable=self.input_var, bg=INPUT_BG, fg=TEXT,
            insertbackground=TEXT, relief="flat", font=("Segoe UI", 10),
            highlightbackground=BORDER, highlightthickness=1,
        )
        inp_entry.grid(row=1, column=0, columnspan=3, sticky="ew", ipady=6, pady=(4, 10))
        tk.Button(
            card, text="Browse...", command=self._browse, bg=BORDER, fg=TEXT,
            relief="flat", font=("Segoe UI", 9), padx=12, pady=5, cursor="hand2",
        ).grid(row=1, column=3, padx=(8, 0), pady=(4, 10), sticky="ew")

        tk.Label(card, text="Hindi Voice", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).grid(row=2, column=0, sticky="w")
        self.voice_var = tk.StringVar(value="hi-IN-MadhurNeural")
        voice_cb = ttk.Combobox(
            card, textvariable=self.voice_var,
            values=["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"],
            state="readonly", font=("Segoe UI", 9),
        )
        voice_cb.grid(row=3, column=0, sticky="ew", pady=(4, 10), padx=(0, 10))

        tk.Label(card, text="BG Level (dB)", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).grid(row=2, column=1, sticky="w")
        self.bg_db_var = tk.StringVar(value="-6.0")
        tk.Entry(
            card, textvariable=self.bg_db_var, bg=INPUT_BG, fg=TEXT,
            insertbackground=TEXT, relief="flat", font=("Segoe UI", 9),
            highlightbackground=BORDER, highlightthickness=1, width=10,
        ).grid(row=3, column=1, sticky="ew", ipady=4, pady=(4, 10), padx=(0, 10))

        tk.Label(card, text="Ducking (dB)", bg=CARD, fg=MUTED, font=("Segoe UI", 9)).grid(row=2, column=2, sticky="w")
        self.duck_db_var = tk.StringVar(value="-12.0")
        tk.Entry(
            card, textvariable=self.duck_db_var, bg=INPUT_BG, fg=TEXT,
            insertbackground=TEXT, relief="flat", font=("Segoe UI", 9),
            highlightbackground=BORDER, highlightthickness=1, width=10,
        ).grid(row=3, column=2, sticky="ew", ipady=4, pady=(4, 10))

        self.sep_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            card, text="Strip original speech (--separate-vocals, slower)",
            variable=self.sep_var, bg=CARD, fg=TEXT, selectcolor=INPUT_BG,
            activebackground=CARD, activeforeground=TEXT, font=("Segoe UI", 9),
        ).grid(row=4, column=0, columnspan=4, sticky="w", pady=(0, 10))

        btn_row = tk.Frame(card, bg=CARD)
        btn_row.grid(row=5, column=0, columnspan=4, sticky="ew")

        self.go_btn = tk.Button(
            btn_row, text="Start Dub", command=self._toggle_run,
            bg=ACCENT, fg="#ffffff", relief="flat",
            font=("Segoe UI", 10, "bold"), padx=20, pady=7, cursor="hand2",
        )
        self.go_btn.pack(side="left")

        tk.Button(
            btn_row, text="Open Output", command=self._open_output,
            bg=BORDER, fg=TEXT, relief="flat",
            font=("Segoe UI", 9), padx=14, pady=7, cursor="hand2",
        ).pack(side="left", padx=(10, 0))

        self.status_lbl = tk.Label(btn_row, text="Ready.", bg=CARD, fg=MUTED, font=("Segoe UI", 9))
        self.status_lbl.pack(side="right")

        card.columnconfigure(0, weight=3)
        card.columnconfigure(1, weight=1)
        card.columnconfigure(2, weight=1)
        card.columnconfigure(3, weight=0)

        tk.Label(outer, text="Log", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(12, 4))
        self.log = scrolledtext.ScrolledText(
            outer, bg=INPUT_BG, fg=TEXT, insertbackground=TEXT,
            relief="flat", font=("Consolas", 9),
            highlightbackground=BORDER, highlightthickness=1, state="disabled",
        )
        self.log.pack(fill="both", expand=True)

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

    def _append_log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _set_running_ui(self, running: bool) -> None:
        self.is_running = running
        if running:
            self.go_btn.configure(text="Cancel", bg=DANGER)
        else:
            self.go_btn.configure(text="Start Dub", bg=ACCENT)

    def _tick_timer(self) -> None:
        if not self.is_running:
            return
        sec = int(time.perf_counter() - self.started_at)
        self.status_lbl.configure(text=f"Running... {sec}s", fg=MUTED)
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
        try:
            bg_db = float(self.bg_db_var.get().strip())
            duck_db = float(self.duck_db_var.get().strip())
        except ValueError:
            messagebox.showwarning("HindiDub", "BG Level and Ducking must be numbers (e.g. -6.0 and -12.0).")
            return

        cmd = [
            str(PYTHON), "-u", str(DUB_SCRIPT), inp,
            "--voice", self.voice_var.get(),
            "--bg-db", str(bg_db),
            "--duck-db", str(duck_db),
        ]
        if self.sep_var.get():
            cmd.append("--separate-vocals")

        self._clear_log()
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
                cleaned = line.replace("\r", "\n")
                self.root.after(0, self._append_log, cleaned)
            rc = self.proc.wait()
        except Exception as exc:
            self.root.after(0, self._append_log, f"\nError: {exc}\n")
        finally:
            self.proc = None
            elapsed = round(time.perf_counter() - self.started_at, 1)
            self.root.after(0, self._on_finished, rc, elapsed)

    def _on_finished(self, rc: int, elapsed: float) -> None:
        self._set_running_ui(False)
        if self.canceled:
            self.status_lbl.configure(text="Canceled.", fg=MUTED)
            self._append_log("\n[Canceled]\n")
        elif rc == 0:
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
    root = tk.Tk()
    HindiDubApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
