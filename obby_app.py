"""PlayGama Bot — Obby: Barry's Prison Break (Tkinter GUI)."""
from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
import traceback
from tkinter import messagebox, ttk

from obby_bot import (
    BotConfig, GAME_URL, ERROR_LOG,
    parse_proxies_with_errors, run_bot, State,
)

CONFIG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "obby_config.json")

BG = "#0f1117"; CARD = "#181b24"; CARD_ALT = "#1f2330"; BORDER = "#2a2f3d"
FG = "#e8eaf2"; MUTED = "#8b93a7"; ACCENT = "#22c55e"; ACCENT_HI = "#16a34a"
DANGER = "#ef4444"; DANGER_HI = "#dc2626"; WARN = "#f59e0b"; LOG_BG = "#0b0d12"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("🎮 PlayGama Bot — Barry's Prison Break")
        self.geometry("820x920")
        self.minsize(760, 640)
        self.configure(bg=BG)

        self.q: queue.Queue = queue.Queue()
        self.state: State | None = None
        self.thread: threading.Thread | None = None

        self._setup_style()
        self._build()
        self._load_config()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._drain_queue)

    def _setup_style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=FG,
                        font=("Segoe UI", 10))
        style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED,
                        font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=BG, foreground=FG,
                        font=("Segoe UI", 22, "bold"))
        style.configure("Sub.TLabel", background=BG, foreground=MUTED,
                        font=("Segoe UI", 10))
        style.configure("Section.TLabel", background=CARD, foreground=ACCENT,
                        font=("Segoe UI", 10, "bold"))
        style.configure("Warn.TLabel", background=CARD, foreground=WARN,
                        font=("Segoe UI", 9))
        style.configure("TButton", background=CARD_ALT, foreground=FG,
                        padding=(12, 8), font=("Segoe UI", 10, "bold"),
                        borderwidth=0)
        style.map("TButton",
                  background=[("active", "#2c3242"), ("disabled", "#1a1d26")],
                  foreground=[("disabled", "#4b5162")])
        style.configure("Accent.TButton", background=ACCENT, foreground="#fff",
                        padding=(12, 10), font=("Segoe UI", 11, "bold"))
        style.map("Accent.TButton",
                  background=[("active", ACCENT_HI), ("disabled", "#1a3a25")])
        style.configure("Danger.TButton", background=DANGER, foreground="#fff",
                        padding=(12, 10), font=("Segoe UI", 11, "bold"))
        style.map("Danger.TButton",
                  background=[("active", DANGER_HI), ("disabled", "#3a1a1a")])
        style.configure("TEntry", fieldbackground=CARD_ALT, foreground=FG,
                        insertcolor=FG, padding=8, borderwidth=0)
        style.configure("TCombobox", fieldbackground=CARD_ALT, foreground=FG,
                        background=CARD_ALT, arrowcolor=FG, padding=6)
        style.configure("TCheckbutton", background=CARD, foreground=FG)
        style.configure("TProgressbar", background=ACCENT,
                        troughcolor=CARD_ALT, thickness=10)

    def _build(self):
        outer = ttk.Frame(self); outer.pack(fill="both", expand=True)
        self._canvas = tk.Canvas(outer, bg=BG, highlightthickness=0)
        self._canvas.pack(side="left", fill="both", expand=True)
        vbar = ttk.Scrollbar(outer, orient="vertical",
                             command=self._canvas.yview)
        vbar.pack(side="right", fill="y")
        self._canvas.configure(yscrollcommand=vbar.set)
        self._inner = ttk.Frame(self._canvas, padding=20)
        self._win = self._canvas.create_window((0, 0), window=self._inner,
                                               anchor="nw")
        self._inner.bind("<Configure>",
                         lambda e: self._canvas.configure(
                             scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>",
                          lambda e: self._canvas.itemconfigure(
                              self._win, width=e.width))
        self._canvas.bind_all(
            "<MouseWheel>",
            lambda e: self._canvas.yview_scroll(
                -1 * int(e.delta / 120), "units"))

        root = self._inner
        ttk.Label(root, text="🎮 Obby: Barry's Prison Break Bot",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(root,
                  text="Waits for game · taps PLAY · plays with WASD like a human",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 12))

        # Target
        ttk.Label(root, text="TARGET", style="Section.TLabel").pack(
            anchor="w", pady=(8, 4))
        f = self._card(root)
        ttk.Label(f, text="Game URL", style="CardMuted.TLabel").pack(
            anchor="w", padx=14, pady=(10, 2))
        self.url_var = tk.StringVar(value=GAME_URL)
        ttk.Entry(f, textvariable=self.url_var).pack(
            fill="x", padx=14, pady=(0, 12))

        # Campaign
        ttk.Label(root, text="PLAY SESSION", style="Section.TLabel").pack(
            anchor="w", pady=(8, 4))
        f = self._card(root)
        grid = ttk.Frame(f, style="Card.TFrame")
        grid.pack(fill="x", padx=14, pady=12)
        ttk.Label(grid, text="Seconds per run",
                  style="CardMuted.TLabel").grid(row=0, column=0, sticky="w")
        self.seconds_var = tk.StringVar(value="60")
        ttk.Entry(grid, textvariable=self.seconds_var, width=10).grid(
            row=1, column=0, sticky="w", pady=(2, 0))
        ttk.Label(grid, text="Total runs",
                  style="CardMuted.TLabel").grid(row=0, column=1,
                                                 sticky="w", padx=(24, 0))
        self.runs_var = tk.StringVar(value="3")
        ttk.Entry(grid, textvariable=self.runs_var, width=10).grid(
            row=1, column=1, sticky="w", padx=(24, 0), pady=(2, 0))
        ttk.Label(grid, text="Parallel browsers",
                  style="CardMuted.TLabel").grid(row=0, column=2,
                                                 sticky="w", padx=(24, 0))
        self.parallel_var = tk.StringVar(value="1")
        ttk.Entry(grid, textvariable=self.parallel_var, width=10).grid(
            row=1, column=2, sticky="w", padx=(24, 0), pady=(2, 0))

        opts = ttk.Frame(f, style="Card.TFrame")
        opts.pack(fill="x", padx=14, pady=(0, 12))
        self.headless_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="Headless (hide browser)",
                        variable=self.headless_var).pack(side="left")

        # Proxies
        ttk.Label(root, text="PROXIES  ·  optional, one per line",
                  style="Section.TLabel").pack(anchor="w", pady=(8, 4))
        f = self._card(root)
        top = ttk.Frame(f, style="Card.TFrame")
        top.pack(fill="x", padx=14, pady=(10, 6))
        ttk.Label(top, text="Default scheme",
                  style="CardMuted.TLabel").pack(side="left")
        self.ptype_var = tk.StringVar(value="http")
        ttk.Combobox(top, textvariable=self.ptype_var, state="readonly",
                     values=["http", "https", "socks4", "socks5"],
                     width=10).pack(side="left", padx=(8, 0))
        self.proxy_count = ttk.Label(top, text="Valid: 0",
                                     style="CardMuted.TLabel")
        self.proxy_count.pack(side="right")
        self.proxy_text = tk.Text(f, height=5, bg=CARD_ALT, fg=FG,
                                  insertbackground=FG, font=("Consolas", 10),
                                  relief="flat", bd=0, padx=8, pady=6)
        self.proxy_text.pack(fill="x", padx=14, pady=(0, 4))
        self.proxy_text.bind("<<Modified>>",
                             lambda e: self._refresh_proxy_count())
        self.proxy_error = ttk.Label(f, text="", style="Warn.TLabel")
        self.proxy_error.pack(anchor="w", padx=14, pady=(0, 10))

        # Controls
        btns = ttk.Frame(root); btns.pack(fill="x", pady=(12, 8))
        self.start_btn = ttk.Button(btns, text="▶  START BOT",
                                    style="Accent.TButton", command=self.start)
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.stop_btn = ttk.Button(btns, text="⏹  STOP",
                                   style="Danger.TButton", command=self.stop,
                                   state="disabled")
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

        prog_card = self._card(root)
        inner = ttk.Frame(prog_card, style="Card.TFrame")
        inner.pack(fill="x", padx=14, pady=12)
        self.progress = ttk.Progressbar(inner, mode="determinate",
                                        maximum=100)
        self.progress.pack(fill="x")
        self.status = ttk.Label(inner, text="Ready",
                                style="CardMuted.TLabel")
        self.status.pack(anchor="w", pady=(6, 0))

        # Log
        ttk.Label(root, text="LOG", style="Section.TLabel").pack(
            anchor="w", pady=(8, 4))
        f = self._card(root)
        log_wrap = ttk.Frame(f, style="Card.TFrame")
        log_wrap.pack(fill="both", expand=True, padx=14, pady=14)
        self.log_text = tk.Text(log_wrap, height=14, bg=LOG_BG, fg="#c9d1e0",
                                insertbackground=FG, font=("Consolas", 9),
                                relief="flat", bd=0, padx=8, pady=6)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(log_wrap, orient="vertical",
                               command=self.log_text.yview)
        scroll.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.tag_configure("err", foreground="#f87171")
        self.log_text.tag_configure("ok", foreground="#4ade80")
        self.log_text.tag_configure("warn", foreground="#fbbf24")

    def _card(self, parent):
        f = ttk.Frame(parent, style="Card.TFrame")
        f.pack(fill="x", pady=(0, 4))
        return f

    def _log(self, msg: str):
        tag = "err" if msg.startswith("❌") else (
            "ok" if "✅" in msg or "🎯" in msg else (
                "warn" if "⚠" in msg or "⛔" in msg else None))
        self.q.put(("log", (msg, tag)))

    def _refresh_proxy_count(self):
        try:
            valid, invalid = parse_proxies_with_errors(
                self.proxy_text.get("1.0", "end"), self.ptype_var.get())
            self.proxy_count.config(text=f"Valid: {len(valid)}")
            self.proxy_error.config(
                text=f"⚠ Invalid lines: {len(invalid)}" if invalid else "")
        except Exception:
            pass
        self.proxy_text.edit_modified(False)

    def _drain_queue(self):
        try:
            while True:
                kind, value = self.q.get_nowait()
                if kind == "log":
                    msg, tag = value
                    self.log_text.insert("end", msg + "\n", tag or ())
                    self.log_text.see("end")
                elif kind == "progress":
                    done, total = value
                    self.progress.config(maximum=max(total, 1), value=done)
                    failed = self.state.failed if self.state else 0
                    self.status.config(
                        text=f"Runs: {done} / {total}"
                             f"{f' · failed: {failed}' if failed else ''}")
                elif kind == "finished":
                    self._finished()
        except queue.Empty:
            pass
        self.after(100, self._drain_queue)

    def _finished(self):
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        if self.state:
            self.status.config(
                text=f"✅ Done — {self.state.done} ok, "
                     f"{self.state.failed} failed / {self.state.total}")
            self._log("🏁 All runs finished")
            if os.path.isfile(ERROR_LOG):
                self._log(f"📝 Error details: {ERROR_LOG}")
        else:
            self.status.config(text="Finished")

    def start(self):
        try:
            runs = int(self.runs_var.get())
            seconds = int(self.seconds_var.get())
            parallel = int(self.parallel_var.get())
        except ValueError:
            messagebox.showerror("Error", "Numbers must be integers.")
            return
        if runs < 1:
            messagebox.showerror("Error", "Total runs must be ≥ 1.")
            return
        if seconds < 1:
            messagebox.showerror("Error", "Seconds per run must be ≥ 1.")
            return
        if parallel < 1:
            messagebox.showerror("Error", "Parallel browsers must be ≥ 1.")
            return

        valid_proxies, invalid = parse_proxies_with_errors(
            self.proxy_text.get("1.0", "end"), self.ptype_var.get())
        if invalid:
            if not messagebox.askyesno(
                "Invalid proxies",
                f"{len(invalid)} proxy line(s) invalid. Continue?"):
                return

        cfg = BotConfig(
            url=self.url_var.get().strip() or GAME_URL,
            total_runs=runs,
            play_seconds=seconds,
            parallel=max(1, min(10, parallel)),
            headless=self.headless_var.get(),
            proxies=valid_proxies,
            default_proxy_type=self.ptype_var.get(),
        )
        self._save_config()

        self.state = State(cfg.total_runs)
        self.progress.config(maximum=max(cfg.total_runs, 1), value=0)
        self.status.config(text=f"Running… 0 / {cfg.total_runs}")
        self.log_text.delete("1.0", "end")
        self._log(f"🚀 Starting {cfg.total_runs} run(s) × {cfg.play_seconds}s "
                  f"· parallel={cfg.parallel} · "
                  f"proxies={len(valid_proxies)}")
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")

        def runner():
            try:
                run_bot(cfg, log=self._log,
                        progress=lambda d, t: self.q.put(
                            ("progress", (d, t))),
                        state=self.state)
            except Exception as e:
                tb = traceback.format_exc()
                self._log(f"❌ Bot crashed: {e}\n{tb}")
            finally:
                self.q.put(("finished", None))

        self.thread = threading.Thread(target=runner, daemon=True)
        self.thread.start()

    def stop(self):
        if self.state:
            self.state.request_stop()
            self._log("⏹ Stopping…")
        self.stop_btn.config(state="disabled")

    def _save_config(self):
        try:
            with open(CONFIG_FILE, "w") as fh:
                json.dump({
                    "url": self.url_var.get(),
                    "seconds": self.seconds_var.get(),
                    "runs": self.runs_var.get(),
                    "parallel": self.parallel_var.get(),
                    "headless": self.headless_var.get(),
                    "ptype": self.ptype_var.get(),
                    "proxies": self.proxy_text.get("1.0", "end"),
                }, fh, indent=2)
        except Exception:
            pass

    def _load_config(self):
        try:
            with open(CONFIG_FILE) as fh:
                d = json.load(fh)
            self.url_var.set(d.get("url", GAME_URL))
            self.seconds_var.set(str(d.get("seconds", 60)))
            self.runs_var.set(str(d.get("runs", 3)))
            self.parallel_var.set(str(d.get("parallel", 1)))
            self.headless_var.set(bool(d.get("headless", False)))
            self.ptype_var.set(d.get("ptype", "http"))
            if d.get("proxies"):
                self.proxy_text.delete("1.0", "end")
                self.proxy_text.insert("1.0", d["proxies"])
            self._refresh_proxy_count()
        except Exception:
            pass

    def _on_close(self):
        if self.state and not self.state.stop.is_set():
            if not messagebox.askokcancel(
                    "Quit", "A run is active. Stop and quit?"):
                return
            self.state.request_stop()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()