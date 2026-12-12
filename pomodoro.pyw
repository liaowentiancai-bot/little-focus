"""小番茄 · local desktop focus timer. Python standard library only."""
import json
import math
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
import time
import tkinter as tk
from tkinter import font, messagebox

BASE = Path(__file__).resolve().parent


def default_config():
    if getattr(sys, "frozen", False):
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LittleFocus"
        folder.mkdir(parents=True, exist_ok=True)
        return folder / "settings.json"
    return BASE / "settings.json"

BG = "#171D23"
PANEL = "#222B33"
TEXT = "#EEF3EE"
MUTED = "#A4B1B8"
GREEN = "#B7E3AE"
AMBER = "#F3CB8B"
MAX_TOTAL = 240
PRESETS = ((25, 5), (45, 15), (50, 10))


class DailyFocus:
    """Store elapsed focus time by local calendar date, separately from settings."""
    def __init__(self, path, wall_clock=datetime.now):
        self.path = path
        self.now = wall_clock
        self.totals = {}
        self.dirty = False
        self.last_save = time.monotonic()
        self.error = False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.totals = {k: v for k, v in data.items()
                           if type(v) in (int, float) and 0 <= v < math.inf}
        except FileNotFoundError:
            pass
        except (AttributeError, ValueError, OSError):
            self.error = True

    def add(self, seconds, late=0):
        end = self.now() - timedelta(seconds=late)
        midnight = end.replace(hour=0, minute=0, second=0, microsecond=0)
        today = min(seconds, (end - midnight).total_seconds())
        # A focus phase is shorter than a day, so it can cross only one midnight.
        for date, amount in ((end.date(), today), (end.date() - timedelta(days=1), seconds - today)):
            if amount > 0:
                key = date.isoformat()
                self.totals[key] = self.totals.get(key, 0) + amount
                self.dirty = True

    def today(self):
        return int(self.totals.get(self.now().date().isoformat(), 0))

    def save(self, force=False):
        if not self.dirty or (not force and time.monotonic() - self.last_save < 10):
            return
        self.last_save = time.monotonic()
        try:
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.totals, indent=2), encoding="utf-8")
            os.replace(temp, self.path)
            self.dirty = self.error = False
        except OSError:
            self.error = True


def split_minutes(total, ratio):
    """Reserve at least one whole minute for each phase."""
    focus = max(1, min(total - 1, math.floor(total * ratio + 0.5)))
    return focus, total - focus


class Timer:
    """Deadline-based countdown: GUI callback delays do not accumulate."""
    def __init__(self, focus=25, rest=5, clock=time.monotonic, daily=None):
        self.clock = clock
        self.daily = daily
        self.accounted = None
        self.durations = {"focus": focus * 60, "rest": rest * 60}
        self.phase = "focus"
        self.remaining = self.durations[self.phase]
        self.deadline = None
        self.completed = 0

    @property
    def running(self):
        return self.deadline is not None

    def seconds(self):
        return max(0, self.deadline - self.clock()) if self.running else self.remaining

    def start(self):
        if not self.running:
            self.accounted = self.clock()
            self.deadline = self.accounted + self.remaining

    def checkpoint(self, force=False):
        if self.daily is None or not self.running or self.phase != "focus":
            return
        now = self.clock()
        end = min(now, self.deadline)
        if end > self.accounted:
            self.daily.add(end - self.accounted, now - end)
            self.accounted = end
        self.daily.save(force=force)

    def pause(self):
        self.checkpoint(force=True)
        self.remaining = self.seconds()
        self.deadline = None

    def reset(self, phase=None):
        self.checkpoint(force=True)
        if phase is not None:
            self.phase = phase
        self.deadline = None
        self.remaining = self.durations[self.phase]

    def poll(self, auto_rest=True):
        self.checkpoint()
        if not self.running or self.seconds() > 0:
            return None
        finished = self.phase
        if finished == "focus":
            self.completed += 1
            self.reset("rest")
            if auto_rest:
                self.start()
        else:
            self.reset("focus")
        return finished


def load_settings(path):
    defaults = dict(focus=25, rest=5, sound=True, topmost=True, auto_rest=True)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        focus, rest = data.get("focus"), data.get("rest")
        if (type(focus) is int and type(rest) is int
                and min(focus, rest) >= 1 and focus + rest <= MAX_TOTAL):
            defaults.update(focus=focus, rest=rest)
        for key in ("sound", "topmost", "auto_rest"):
            val = data.get(key)
            if type(val) is bool:
                defaults[key] = val
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return defaults


class RoundButton(tk.Canvas):
    """A small keyboard-operable button drawn against the surrounding panel."""
    def __init__(self, parent, text, command, accent=False, small=False):
        self.command = command
        self.face = font.Font(root=parent, family="Microsoft YaHei UI",
                              size=9 if small else 11, weight="bold" if accent else "normal")
        self.pad = 10 if small else 17
        self.radius = 8 if small else 12
        self.hover = self.pressed = False
        self.text = text
        self.fill = GREEN if accent else ("#303C46" if parent["bg"] == PANEL else PANEL)
        self.ink = BG if accent else TEXT
        super().__init__(parent, bg=parent["bg"], bd=0, highlightthickness=0,
                         cursor="hand2", takefocus=1, width=self.face.measure(text)+2*self.pad,
                         height=self.face.metrics("linespace")+(14 if small else 21))
        self.bind("<Configure>", self.paint)
        self.bind("<FocusIn>", self.paint)
        self.bind("<FocusOut>", self.paint)
        self.bind("<Enter>", lambda e: self.feedback(True, self.pressed))
        self.bind("<Leave>", lambda e: self.feedback(False, False))
        self.bind("<ButtonPress-1>", lambda e: self.feedback(True, True))
        self.bind("<ButtonRelease-1>", self.release)
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda e: self.invoke())

    def feedback(self, hover, pressed):
        self.hover, self.pressed = hover, pressed
        self.paint()

    def release(self, event):
        clicked = self.pressed and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        self.feedback(clicked, False)
        if clicked:
            self.invoke()

    def invoke(self):
        if self["state"] != "disabled":
            return self.command()

    def style(self, text=None, fill=None, ink=None):
        new = text or self.text, fill or self.fill, ink or self.ink
        if new != (self.text, self.fill, self.ink):
            if new[0] != self.text:
                self.configure(width=self.face.measure(new[0])+2*self.pad)
            self.text, self.fill, self.ink = new
            self.paint()

    def paint(self, *_):
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            return
        self.delete("all")
        r = min(self.radius, w/2, h/2)
        color = self.fill
        if self.hover:
            rgb = self.winfo_rgb(color)
            change = -16 if self.pressed else 14
            color = "#" + "".join(f"{min(255, max(0, v//257+change)):02x}" for v in rgb)
        self.create_polygon(r,1, w-r,1, w-1,1, w-1,r, w-1,h-r, w-1,h-1,
                            w-r,h-1, r,h-1, 1,h-1, 1,h-r, 1,r, 1,1,
                            smooth=True, fill=color, disabledfill="#34414B",
                            outline=TEXT if self.focus_get() == self else "")
        self.create_text(w/2, h/2 + int(self.pressed), text=self.text, font=self.face,
                         fill=self.ink, disabledfill=MUTED)


class App:
    def __init__(self, root, config_path=None):
        self.root = root
        self.config_path = config_path or default_config()
        cfg = load_settings(self.config_path)
        self.daily = DailyFocus(self.config_path.with_name("focus-history.json"))
        self.timer = Timer(cfg["focus"], cfg["rest"], daily=self.daily)
        self.compact = False
        self.expanded = False
        self.closed = False
        self.job = None
        root.title("小番茄 · 专注与休息")
        root.configure(bg=BG)
        root.resizable(False, False)
        self.sound = tk.BooleanVar(root, cfg["sound"])
        self.pinned = tk.BooleanVar(root, cfg["topmost"])
        self.auto_rest = tk.BooleanVar(root, cfg["auto_rest"])
        self.editing_time = False
        self.total_input = tk.StringVar(root)
        self.ratio = cfg["focus"] / (cfg["focus"] + cfg["rest"])
        self.time_text = tk.StringVar(root)
        self.status_text = tk.StringVar(root, "一次只做一件事，慢慢来。")
        root.attributes("-topmost", self.pinned.get())
        # A tiny native icon; no external image, web request or dependency.
        self.icon = tk.PhotoImage(width=32, height=32)
        self.icon.put(BG, to=(0, 0, 32, 32))
        self.icon.put(GREEN, to=(7, 10, 25, 27))
        self.icon.put("#689A70", to=(14, 4, 18, 12))
        root.iconphoto(True, self.icon)
        # Use the same multi-resolution icon as the desktop shortcut.
        if os.name == "nt" and (BASE / "timer-green.ico").is_file():
            root.iconbitmap(default=str(BASE / "timer-green.ico"))
            root.iconbitmap(str(BASE / "timer-green.ico"))
        self.body = tk.Frame(root, bg=BG)
        self.body.pack(fill="both", expand=True, padx=22, pady=16)
        header = tk.Frame(self.body, bg=BG)
        header.pack(fill="x")
        self.heading = self.label(header, "小番茄", 13, TEXT)
        self.heading.pack(side="left")
        self.mini_btn = self.button(header, "迷你", self.toggle_compact, small=True)
        self.mini_btn.pack(side="right")
        self.duration_btn = self.button(header, "", self.toggle_duration, small=True)
        self.duration_btn.pack(side="right", padx=(0, 6))
        self.duration_btn.style(ink=GREEN)
        self.build_duration_panel()
        self.update_duration_button()
        root.bind("<Escape>", lambda event: self.hide_duration())
        self.mode_label = self.label(self.body, "FOCUS / 专注", 10, GREEN)
        self.mode_label.pack(pady=(12, 0))
        self.clock_label = tk.Label(self.body, textvariable=self.time_text, bg=BG,
                                   fg=TEXT, font=("Consolas", 54, "bold"))
        self.clock_label.pack(pady=(0, 2))
        self.track = tk.Canvas(self.body, width=1, height=6, bg=BG, bd=0, highlightthickness=0)
        self.track.pack(fill="x", pady=(0, 8))
        self.track.bind("<Configure>", lambda e: self.draw_progress())
        stats = tk.Frame(self.body, bg=BG)
        stats.pack(fill="x", pady=(0, 10))
        self.today_label = self.label(stats, "今日专注", 9, MUTED)
        self.today_label.pack(side="left")
        self.today_clock = tk.Label(stats, bg=BG, fg=GREEN, font=("Consolas", 11, "bold"))
        self.today_clock.pack(side="left", padx=(4, 0))
        self.count_label = self.label(stats, "本次 0 轮", 9, MUTED)
        self.count_label.pack(side="right")
        controls = tk.Frame(self.body, bg=BG)
        controls.pack(fill="x")
        self.start_btn = self.button(controls, "开始专注", self.toggle, accent=True)
        self.start_btn.pack(side="left", fill="x", expand=True)
        self.reset_btn = self.button(controls, "重置", self.reset)
        self.reset_btn.pack(side="left", padx=(8, 0))
        self.status_label = tk.Label(self.body, textvariable=self.status_text, bg=BG,
                                     fg=MUTED, font=("Microsoft YaHei UI", 9), wraplength=310)
        self.status_label.pack(pady=(9, 0))
        self.details = tk.Frame(self.body, bg=BG)
        self.details.pack(fill="x")
        modes = tk.Frame(self.details, bg=BG)
        modes.pack(fill="x", pady=(12, 0))
        self.button(modes, "专注", lambda: self.change_phase("focus"), small=True).pack(side="left")
        self.button(modes, "休息", lambda: self.change_phase("rest"), small=True).pack(side="left", padx=6)
        self.settings_btn = self.button(modes, "设置", self.toggle_settings, small=True)
        self.settings_btn.pack(side="right")
        self.settings_box = tk.Frame(self.details, bg=PANEL, padx=12, pady=10)
        for label, var, callback in (("窗口保持置顶", self.pinned, self.set_topmost),
                                     ("提示音", self.sound, self.save_settings),
                                     ("专注结束后自动开始休息", self.auto_rest, self.save_settings)):
            tk.Checkbutton(self.settings_box, text=label, variable=var, command=callback,
                           bg=PANEL, fg=TEXT, activebackground=PANEL, activeforeground=TEXT,
                           selectcolor=BG, font=("Microsoft YaHei UI", 9), bd=0,
                           highlightthickness=0).pack(anchor="w")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.render()
        self.resize()
        root.update_idletasks()
        x = max(0, root.winfo_screenwidth() - root.winfo_width() - 40)
        root.geometry(f"+{x}+90")
        self.tick()

    def label(self, parent, text, size, color):
        return tk.Label(parent, text=text, bg=BG, fg=color, font=("Microsoft YaHei UI", size))

    def button(self, parent, text, command, accent=False, small=False):
        return RoundButton(parent, text, command, accent, small)

    def resize(self):
        self.root.update_idletasks()
        width = max(300 if self.compact else 360, self.root.winfo_reqwidth())
        height = self.root.winfo_reqheight()
        geometry = f"{width}x{height}"
        # Keep the controls visible if the panel opens near a screen edge.
        x, y = self.root.winfo_x(), self.root.winfo_y()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        if 0 <= x < sw and 0 <= y < sh and (x + width > sw - 16 or y + height > sh - 88):
            geometry += f"+{max(0, min(x, sw - width - 16))}+{max(0, min(y, sh - height - 88))}"
        self.root.geometry(geometry)

    def build_duration_panel(self):
        box = self.duration_box = tk.Frame(self.body, bg=PANEL, padx=12, pady=10)
        quick = tk.Frame(box, bg=PANEL)
        quick.pack(fill="x", pady=(0, 10))
        self.presets = {}
        for i, (focus, rest) in enumerate(PRESETS):
            btn = self.button(quick, f"{focus} + {rest}",
                              lambda f=focus, r=rest: self.use_preset(f, r), small=True)
            quick.columnconfigure(i, weight=1, uniform="presets")
            btn.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 3, 0 if i == 2 else 3))
            self.presets[focus, rest] = btn
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill="x")
        tk.Label(row, text="总时长", font=("Microsoft YaHei UI", 10), bg=PANEL,
                 fg=TEXT).pack(side="left")
        tk.Label(row, text="分钟", font=("Microsoft YaHei UI", 9), bg=PANEL,
                 fg=MUTED).pack(side="right", padx=(6, 0))
        self.total_entry = tk.Spinbox(row, from_=2, to=MAX_TOTAL, width=5, justify="center",
                                      font=("Consolas", 15, "bold"), bg=BG, fg=TEXT,
                                      textvariable=self.total_input, insertbackground=GREEN,
                                      relief="flat", bd=3, buttonbackground=PANEL)
        self.total_entry.pack(side="right")
        labels = tk.Frame(box, bg=PANEL)
        labels.pack(fill="x", pady=(10, 0))
        self.focus_label = tk.Label(labels, font=("Microsoft YaHei UI", 9), fg=GREEN, bg=PANEL)
        self.rest_label = tk.Label(labels, font=("Microsoft YaHei UI", 9), fg=AMBER, bg=PANEL)
        self.focus_label.pack(side="left")
        self.rest_label.pack(side="right")
        bar = self.split_bar = tk.Canvas(box, width=1, height=38, bg=PANEL, bd=0,
                                         highlightthickness=0, cursor="sb_h_double_arrow", takefocus=1)
        bar.pack(fill="x")
        bar.bind("<Button-1>", self.drag_split)
        bar.bind("<B1-Motion>", self.drag_split)
        for event in ("<Configure>", "<FocusIn>", "<FocusOut>"):
            bar.bind(event, self.draw_split)
        bar.bind("<Left>", lambda event: self.nudge_split(-1))
        bar.bind("<Right>", lambda event: self.nudge_split(1))
        self.hint = tk.Label(box, bg=PANEL, fg=MUTED, font=("Microsoft YaHei UI", 8))
        self.hint.pack(pady=(0, 8))
        actions = tk.Frame(box, bg=PANEL)
        actions.pack(fill="x")
        self.button(actions, "取消", self.hide_duration, small=True).pack(side="left")
        self.apply_btn = self.button(actions, "应用时长", self.apply_settings, accent=True, small=True)
        self.apply_btn.pack(side="right", fill="x", expand=True, padx=(8, 0))
        for widget in (self.total_entry, bar):
            widget.bind("<Return>", lambda event: self.apply_settings())
        self.total_input.trace_add("write", self.draw_split)

    def update_duration_button(self):
        total = sum(self.timer.durations.values()) // 60
        self.duration_btn.style(text=f"时长 {total} 分" if not self.editing_time else "收起时长")

    def use_preset(self, focus, rest):
        self.ratio = focus / (focus + rest)
        self.total_input.set(str(focus + rest))
        self.apply_settings()

    def toggle_duration(self):
        if self.editing_time:
            self.hide_duration()
            return
        if self.expanded:
            self.toggle_settings()
        self.editing_time = True
        durations = self.timer.durations
        self.ratio = durations["focus"] / sum(durations.values())
        self.total_input.set(str(sum(durations.values()) // 60))
        self.duration_box.pack(before=self.mode_label, fill="x", pady=(12, 0))
        self.update_duration_button()
        self.resize()
        self.total_entry.focus_set()
        self.total_entry.selection_range(0, "end")

    def hide_duration(self):
        if self.editing_time:
            self.editing_time = False
            self.duration_box.pack_forget()
            self.update_duration_button()
            self.root.focus_set()
            self.resize()

    def total_minutes(self):
        raw = self.total_input.get().strip()
        if raw.isdecimal() and len(raw) <= 3 and 2 <= int(raw) <= MAX_TOTAL:
            return int(raw)
        return None

    def drag_split(self, event):
        self.split_bar.focus_set()
        span = max(1, self.split_bar.winfo_width() - 24)
        if self.total_minutes():
            self.ratio = min(1, max(0, (event.x - 12) / span))
            self.draw_split()

    def nudge_split(self, delta):
        total = self.total_minutes()
        if total:
            focus, _ = split_minutes(total, self.ratio)
            self.ratio = min(total - 1, max(1, focus + delta)) / total
            self.draw_split()

    def draw_split(self, *_):
        bar = self.split_bar
        bar.delete("all")
        total = self.total_minutes()
        self.apply_btn.configure(state="normal" if total else "disabled")
        selected = split_minutes(total, self.ratio) if total else None
        for pair, btn in self.presets.items():
            btn.style(fill="#354F45" if pair == selected else "#303C46",
                      ink=GREEN if pair == selected else TEXT)
        if not total:
            self.focus_label.configure(text="专注 —")
            self.rest_label.configure(text="休息 —")
            self.hint.configure(text=f"请输入 2–{MAX_TOTAL} 之间的整数", fg=AMBER)
            return
        focus, rest = selected
        self.focus_label.configure(text=f"专注 {focus} 分钟")
        self.rest_label.configure(text=f"休息 {rest} 分钟")
        self.hint.configure(text="拖动分配时间，方向键微调", fg=MUTED)
        end = max(13, bar.winfo_width() - 12)
        x = 12 + (end - 12) * focus / total
        bar.create_line(12, 15, end, 15, fill=AMBER, width=8, capstyle="round")
        bar.create_line(12, 15, x, 15, fill=GREEN, width=8, capstyle="round")
        for i in range(11):
            tick = 12 + (end - 12) * i / 10
            bar.create_line(tick, 27, tick, 34 if i % 5 == 0 else 30, fill="#70808C")
        bar.create_oval(x-11, 4, x+11, 26, fill=PANEL,
                        outline=GREEN if bar.focus_get() == bar else PANEL)
        bar.create_oval(x-9, 6, x+9, 24, fill=TEXT, outline="")
        for dx in (-2, 2):
            bar.create_line(x+dx, 12, x+dx, 18, fill=PANEL, width=2, capstyle="round")

    def render(self):
        seconds = math.ceil(self.timer.seconds())
        self.time_text.set(f"{seconds // 60:02d}:{seconds % 60:02d}")
        focus = self.timer.phase == "focus"
        color = GREEN if focus else AMBER
        self.mode_label.configure(text="FOCUS / 专注" if focus else "BREAK / 休息", fg=color)
        self.start_btn.style(fill=color,
                                 text="暂停" if self.timer.running else
                                 ("继续" if self.timer.remaining < self.timer.durations[self.timer.phase] else
                                  ("开始专注" if focus else "开始休息")))
        hours, tail = divmod(self.daily.today(), 3600)
        self.today_clock.configure(text=f"{hours:02d}:{tail // 60:02d}:{tail % 60:02d}")
        self.today_label.configure(text="尚未保存" if self.daily.error else "今日专注",
                                   fg=AMBER if self.daily.error else MUTED)
        self.count_label.configure(text=f"本次 {self.timer.completed} 轮")
        self.draw_progress()

    def draw_progress(self):
        self.track.delete("all")
        total = self.timer.durations[self.timer.phase]
        progress = max(0, min(1, 1 - self.timer.seconds() / total))
        width = max(1, self.track.winfo_width()-6)
        self.track.create_line(3, 3, width+3, 3, width=5, fill="#303C46", capstyle="round")
        if progress:
            self.track.create_line(3, 3, 3+width*progress, 3, width=5, capstyle="round",
                                   fill=GREEN if self.timer.phase == "focus" else AMBER)

    def settle(self):
        finished = self.timer.poll(self.auto_rest.get())
        if finished is not None:
            self.status_text.set(("这一轮完成了，起身休息一下。" if self.auto_rest.get() else
                                  "这一轮完成了，准备好后开始休息。") if finished == "focus" else
                                 "休息结束，准备好再开始下一轮。")
            if self.sound.get():
                try:
                    import winsound
                    winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                except (ImportError, RuntimeError):
                    pass
        return finished

    def tick(self):
        if self.closed:
            return
        self.settle()
        self.render()
        self.job = self.root.after(200, self.tick)

    def toggle(self):
        if self.settle() is not None:
            self.render()
            return
        if self.timer.running:
            self.timer.pause()
            self.status_text.set("已暂停，准备好后继续。")
        else:
            self.timer.start()
            self.status_text.set("一次只做一件事，慢慢来。" if self.timer.phase == "focus" else
                                 "看看远处，伸展一下身体。")
        self.render()

    def confirm_reset(self):
        return self.timer.seconds() >= self.timer.durations[self.timer.phase] or messagebox.askyesno(
            "重新计时", "当前这一轮尚未完成，确定重新计时吗？", parent=self.root)

    def reset(self):
        self.settle()
        if self.confirm_reset():
            self.timer.reset()
            self.status_text.set("已重置，随时可以开始。")
            self.render()

    def change_phase(self, phase):
        self.settle()
        if phase != self.timer.phase and self.confirm_reset():
            self.timer.reset(phase)
            self.status_text.set("准备好了，就开始吧。")
            self.render()

    def toggle_compact(self):
        self.compact = not self.compact
        if self.compact:
            self.details.pack_forget()
        else:
            self.details.pack(fill="x")
        self.mini_btn.style(text="展开" if self.compact else "迷你")
        self.clock_label.configure(font=("Consolas", 42 if self.compact else 54, "bold"))
        self.status_label.configure(wraplength=250 if self.compact else 310)
        self.resize()

    def toggle_settings(self):
        self.hide_duration()
        self.expanded = not self.expanded
        if self.expanded:
            self.settings_box.pack(fill="x", pady=(12, 0))
        else:
            self.settings_box.pack_forget()
        self.settings_btn.style(text="收起设置" if self.expanded else "设置")
        self.resize()

    def set_topmost(self):
        self.root.attributes("-topmost", self.pinned.get())
        self.save_settings()

    def apply_settings(self):
        total = self.total_minutes()
        if not self.editing_time or not total:
            return
        focus, rest = split_minutes(total, self.ratio)
        durations = {"focus": focus * 60, "rest": rest * 60}
        if durations == self.timer.durations:
            self.hide_duration()
            return
        self.settle()
        if not self.confirm_reset():
            return
        self.timer.durations = durations
        self.timer.reset()
        self.hide_duration()
        self.status_text.set(f"已设置专注 {focus} 分钟，休息 {rest} 分钟。")
        self.save_settings()
        self.render()

    def save_settings(self):
        cfg = dict(focus=self.timer.durations["focus"] // 60, rest=self.timer.durations["rest"] // 60,
                   sound=self.sound.get(), topmost=self.pinned.get(), auto_rest=self.auto_rest.get())
        try:
            temp = self.config_path.with_suffix(".tmp")
            temp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp, self.config_path)
        except OSError:
            self.status_text.set("设置暂时无法保存，本次仍可正常使用。")

    def close(self):
        if self.timer.running and not messagebox.askyesno("退出小番茄", "计时正在进行。退出会结束本轮，确定退出吗？", parent=self.root):
            return
        self.timer.pause()
        self.daily.save(force=True)
        self.closed = True
        if self.job:
            self.root.after_cancel(self.job)
        self.save_settings()
        self.root.destroy()


def main():
    if os.name == "nt":
        import ctypes
        # Give this window its own taskbar identity instead of Python's.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Liaowen.LittleFocus.Desktop"
        )
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    app = App(root)
    app.toggle_compact()
    if os.name == "nt":
        from windows_identity import configure
        configure(root, BASE)
    root.mainloop()


if __name__ == "__main__":
    main()
