"""Phoebe's window: avatar, Talk / Type / Stop, chat, live steps, history and settings."""
import datetime
import logging
import math
import queue
import random
import threading
import time
import tkinter as tk

import customtkinter as ctk

import startup
from brain import Brain, part_of_day
from config import Config
from memory import Memory
from voice import Listener, Speaker

log = logging.getLogger("phoebe")

PINK, PLUM, CREAM, INK = "#F4D9E3", "#7B4B94", "#FFF8F3", "#3B2A4A"
STATE_COLORS = {"idle": "#5CB85C", "listening": "#3D8BFD", "thinking": "#B07CD8", "muted": "#9AA0A6", "speaking": "#F28DB2"}


class Avatar(tk.Canvas):
    def __init__(self, master, size=260):
        super().__init__(master, width=size, height=size, bg=CREAM, highlightthickness=0)
        self.size, self.state, self.speaking = size, "idle", False
        self.t, self.blink = 0.0, 0
        self.tick()

    def set_state(self, s):
        self.state = s

    def tick(self):
        self.t += 0.12
        if self.blink > 0:
            self.blink -= 1
        elif random.random() < 0.02:
            self.blink = 3
        self.draw()
        self.after(50, self.tick)

    def draw(self):
        self.delete("all")
        s = self.size
        c = s / 2
        ring = STATE_COLORS["speaking"] if self.speaking else STATE_COLORS.get(self.state, STATE_COLORS["idle"])
        pulse = 4 + (4 * math.sin(self.t * 1.5) if self.state != "muted" else 0)
        self.create_oval(10 - pulse, 10 - pulse, s - 10 + pulse, s - 10 + pulse, outline=ring, width=4)
        self.create_oval(22, 22, s - 22, s - 22, fill=PINK, outline="")
        # hair back
        self.create_oval(c - 78, c - 92, c + 78, c + 70, fill="#4A2E3F", outline="")
        self.create_rectangle(c - 78, c - 10, c + 78, c + 78, fill="#4A2E3F", outline="")
        # face
        self.create_oval(c - 62, c - 78, c + 62, c + 64, fill="#F6D2B8", outline="")
        # fringe
        self.create_arc(c - 66, c - 90, c + 66, c + 10, start=15, extent=150, fill="#4A2E3F", outline="")
        # eyes
        ey = c - 14
        for dx in (-26, 26):
            if self.blink:
                self.create_line(c + dx - 9, ey, c + dx + 9, ey, fill=INK, width=3)
            else:
                self.create_oval(c + dx - 8, ey - 10, c + dx + 8, ey + 10, fill="white", outline=INK, width=1)
                self.create_oval(c + dx - 4, ey - 5, c + dx + 4, ey + 5, fill=INK, outline="")
        # cheeks
        for dx in (-38, 38):
            self.create_oval(c + dx - 11, c + 8, c + dx + 11, c + 22, fill="#F4A9B8", outline="")
        # mouth
        my = c + 34
        if self.speaking:
            h = 3 + abs(math.sin(self.t * 3)) * 9
            self.create_oval(c - 11, my - h / 2, c + 11, my + h, fill="#B23A5A", outline=INK)
        else:
            self.create_arc(c - 16, my - 14, c + 16, my + 8, start=200, extent=140, style="arc", outline="#B23A5A", width=3)


class App(ctk.CTk):
    def __init__(self, minimized=False):
        super().__init__()
        self.title("Phoebe")
        self.geometry("1040x680")
        self.minsize(900, 600)
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
        self.configure(fg_color=CREAM)
        try:
            self.iconbitmap(self._asset("phoebe.ico"))
        except Exception:
            pass

        self.cfg, self.mem = Config(), Memory()
        self.q = queue.Queue()
        self.speaker = Speaker(self.cfg, on_state=lambda s: self.q.put(("speaking", s)))
        self.brain = Brain(self.cfg, self.mem, step=lambda t: self.q.put(("step", t)))
        self.listener = Listener(self.cfg, self.speaker, self.process_voice, lambda s: self.q.put(("status", s)))
        self.busy = threading.Lock()
        self.tray = None

        self._build()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(50, self.pump)
        self.after(3000, self.check_reminders)
        self.listener.start()
        threading.Thread(target=self.speaker.warm_up, daemon=True).start()
        self.after(600, self.welcome)
        if minimized:
            self.after(200, self.on_close)

    # ------------------------------------------------------------ layout
    @staticmethod
    def _asset(name):
        import os
        import sys
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(base, "assets", name)

    def _build(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        left = ctk.CTkFrame(self, fg_color=CREAM, width=300)
        left.grid(row=0, column=0, sticky="ns", padx=(14, 6), pady=14)
        self.avatar = Avatar(left)
        self.avatar.pack(pady=(8, 4))
        ctk.CTkLabel(left, text="Phoebe", font=("Segoe UI Semibold", 26), text_color=PLUM).pack()
        self.status = ctk.CTkLabel(left, text="Say \"Phoebe\" any time", font=("Segoe UI", 13), text_color=INK, wraplength=260)
        self.status.pack(pady=(0, 8))

        btn = dict(height=42, corner_radius=21, font=("Segoe UI Semibold", 15))
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(pady=4)
        ctk.CTkButton(row, text="Talk", width=82, fg_color=PLUM, hover_color="#5E3875", command=self.talk, **btn).grid(row=0, column=0, padx=3)
        ctk.CTkButton(row, text="Type", width=82, fg_color="#E58AB0", hover_color="#CF7096", command=lambda: self.entry.focus_set(), **btn).grid(row=0, column=1, padx=3)
        ctk.CTkButton(row, text="Stop", width=82, fg_color="#8E8E93", hover_color="#6E6E73", command=self.stop, **btn).grid(row=0, column=2, padx=3)

        self.sw_listen = ctk.CTkSwitch(left, text="Always listening for \"Phoebe\"", command=self.toggle_listen, progress_color="#5CB85C")
        self.sw_listen.pack(pady=(14, 2), anchor="w", padx=18)
        self.sw_privacy = ctk.CTkSwitch(left, text="Privacy mode (microphone off)", command=self.toggle_privacy, progress_color="#E5484D")
        self.sw_privacy.pack(pady=2, anchor="w", padx=18)
        self.sw_voice = ctk.CTkSwitch(left, text="Phoebe speaks out loud", command=self.toggle_voice, progress_color=PLUM)
        self.sw_voice.pack(pady=2, anchor="w", padx=18)
        if self.cfg.get("wake_enabled"):
            self.sw_listen.select()
        if self.cfg.get("voice_enabled"):
            self.sw_voice.select()

        tabs = ctk.CTkTabview(self, fg_color="white", segmented_button_selected_color=PLUM,
                              segmented_button_selected_hover_color="#5E3875")
        tabs.grid(row=0, column=1, sticky="nsew", padx=(6, 14), pady=14)
        self.tabs = tabs
        chat, steps, hist, sett = (tabs.add(n) for n in ("Chat", "What I'm doing", "History", "Settings"))

        chat.grid_rowconfigure(0, weight=1)
        chat.grid_columnconfigure(0, weight=1)
        self.log = ctk.CTkTextbox(chat, wrap="word", font=("Segoe UI", 15), fg_color="#FFFDFB", state="disabled")
        self.log.grid(row=0, column=0, columnspan=2, sticky="nsew", pady=(0, 8))
        self.log.tag_config("me", foreground="#2F5DA8")
        self.log.tag_config("her", foreground=PLUM)
        self.entry = ctk.CTkEntry(chat, height=42, corner_radius=21, placeholder_text="Type here and press Enter...", font=("Segoe UI", 15))
        self.entry.grid(row=1, column=0, sticky="ew")
        self.entry.bind("<Return>", lambda e: self.send())
        ctk.CTkButton(chat, text="Send", width=90, height=42, corner_radius=21, fg_color=PLUM, command=self.send).grid(row=1, column=1, padx=(8, 0))

        steps.grid_rowconfigure(0, weight=1)
        steps.grid_columnconfigure(0, weight=1)
        self.steps = ctk.CTkTextbox(steps, wrap="word", font=("Consolas", 13), state="disabled")
        self.steps.grid(row=0, column=0, sticky="nsew")

        hist.grid_rowconfigure(0, weight=1)
        hist.grid_columnconfigure(0, weight=1)
        self.hist = ctk.CTkTextbox(hist, wrap="word", font=("Segoe UI", 13), state="disabled")
        self.hist.grid(row=0, column=0, columnspan=2, sticky="nsew")
        ctk.CTkButton(hist, text="Refresh", width=100, command=self.load_history, fg_color=PLUM).grid(row=1, column=0, sticky="w", pady=6)
        ctk.CTkButton(hist, text="Clear history", width=120, command=self.clear_history, fg_color="#8E8E93").grid(row=1, column=1, sticky="e", pady=6)

        self._settings(sett)
        self.tabs.configure(command=lambda: self.load_history() if self.tabs.get() == "History" else None)

    def _settings(self, f):
        f.grid_columnconfigure(1, weight=1)
        self.vars = {}

        def row(r, label, key, show=None, hint=""):
            ctk.CTkLabel(f, text=label, anchor="w").grid(row=r, column=0, sticky="w", padx=6, pady=6)
            e = ctk.CTkEntry(f, show=show, width=380)
            e.insert(0, str(self.cfg.get(key) or ""))
            e.grid(row=r, column=1, sticky="ew", padx=6)
            if hint:
                ctk.CTkLabel(f, text=hint, text_color="#777", font=("Segoe UI", 11)).grid(row=r + 1, column=1, sticky="w", padx=8)
            self.vars[key] = e

        row(0, "Your name", "user_name")
        row(2, "Your city (for weather)", "city")
        row(4, "Thinking key (Anthropic API key)", "api_key", show="*",
            hint="Needed for smart answers, writing letters/essays, translating and summaries. Get one at console.anthropic.com")
        row(6, "Listening language", "stt_lang", hint="en-US, en-GB, en-KE (Kenya English), sw-KE (Swahili)")
        row(8, "Voice (internet)", "edge_voice", hint="en-US-JennyNeural, en-GB-LibbyNeural, en-KE-AsiliaNeural")
        self.sw_offline = ctk.CTkSwitch(f, text="Offline mode: never use the internet")
        self.sw_offline.grid(row=10, column=0, columnspan=2, sticky="w", padx=6, pady=(10, 2))
        self.sw_auto = ctk.CTkSwitch(f, text="Start Phoebe when Windows starts")
        self.sw_auto.grid(row=11, column=0, columnspan=2, sticky="w", padx=6, pady=2)
        if self.cfg.get("offline"):
            self.sw_offline.select()
        if self.cfg.get("autostart"):
            self.sw_auto.select()
        ctk.CTkButton(f, text="Save settings", fg_color=PLUM, command=self.save_settings, height=40, corner_radius=20).grid(row=12, column=0, columnspan=2, pady=16)
        ctk.CTkLabel(f, text="Privacy: your files, notes and memory stay on this laptop. Only your question text (and a file's text, after you say yes) "
                             "goes to the thinking service. Nothing else leaves your laptop.", wraplength=620, text_color="#555").grid(row=13, column=0, columnspan=2, padx=6)

    # ------------------------------------------------------------ actions
    def welcome(self):
        name = self.cfg.get("user_name")
        who = f", {name}" if name else ""
        if self.cfg.get("first_run"):
            msg = (f"{part_of_day()}{who}! I am Phoebe, your helper. Say \"Phoebe\" any time, or type to me. "
                   "Tell me your name by saying: my name is... To unlock smart answers and writing, open Settings and add your thinking key.")
            self.cfg.set("first_run", False)
        else:
            msg = f"{part_of_day()}{who}. How can I help you today?"
        self.add_chat("Phoebe", msg)
        self.speaker.say(msg)

    def talk(self):
        self.speaker.stop()
        self.listener.talk_now()
        self.set_status("Listening...", "listening")

    def stop(self):
        self.speaker.stop()
        self.set_status("Stopped. I am here when you need me.", "idle")

    def send(self):
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            threading.Thread(target=self.process, args=(text, True), daemon=True).start()

    def process_voice(self, text):
        self.process(text, True)

    def process(self, text, speak=True):
        with self.busy:
            self.q.put(("chat", "You", text))
            self.q.put(("status", "thinking"))
            t0 = time.time()
            reply = self.brain.handle(text)
            log.info("answered in %.2fs", time.time() - t0)
            self.q.put(("chat", "Phoebe", reply))
            if speak:
                spoken = reply if len(reply) < 700 else reply[:600].rsplit(" ", 1)[0] + ". I have put the rest on the screen."
                self.speaker.say(spoken)
            self.q.put(("status", "idle"))

    def toggle_listen(self):
        on = bool(self.sw_listen.get())
        self.cfg.set("wake_enabled", on)
        if on:
            self.sw_privacy.deselect()
        self.listener.mute(not on)
        self.set_status("Listening for \"Phoebe\"" if on else "Not listening. Use Talk or Type.", "idle" if on else "muted")

    def toggle_privacy(self):
        on = bool(self.sw_privacy.get())
        if on:
            self.sw_listen.deselect()
            self.listener.mute(True)
            self.set_status("Privacy mode: my microphone is OFF.", "muted")
        else:
            self.sw_listen.select()
            self.cfg.set("wake_enabled", True)
            self.listener.mute(False)
            self.set_status("Listening for \"Phoebe\"", "idle")

    def toggle_voice(self):
        self.cfg.set("voice_enabled", bool(self.sw_voice.get()))
        if not self.sw_voice.get():
            self.speaker.stop()

    def save_settings(self):
        values = {k: v.get().strip() for k, v in self.vars.items()}
        values["offline"] = bool(self.sw_offline.get())
        values["autostart"] = bool(self.sw_auto.get())
        self.cfg.update(values)
        try:
            startup.set_autostart(values["autostart"])
        except Exception as e:
            self.add_chat("Phoebe", f"I could not change the start-with-Windows setting: {e}")
        self.add_chat("Phoebe", "Saved your settings.")
        self.speaker.say("Saved your settings.")

    def load_history(self):
        self._fill(self.hist, "".join(
            f"{datetime.datetime.fromtimestamp(ts):%d %b %H:%M}  {'You' if role == 'user' else 'Phoebe'}: {text}\n\n"
            for ts, role, text in self.mem.history(300)) or "Nothing here yet.")

    def clear_history(self):
        self.mem.clear_history()
        self.load_history()

    def check_reminders(self):
        try:
            for text in self.mem.due_reminders():
                self.add_chat("Phoebe", text)
                self.speaker.say(text)
                self.deiconify()
                self.bell()
        except Exception:
            pass
        self.after(3000, self.check_reminders)

    # ------------------------------------------------------------ ui plumbing
    def set_status(self, text, state=None):
        self.status.configure(text=text)
        if state:
            self.avatar.set_state(state)

    def _fill(self, box, text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("end", text)
        box.configure(state="disabled")

    def add_chat(self, who, text):
        self.log.configure(state="normal")
        self.log.insert("end", f"{who}: ", "me" if who == "You" else "her")
        self.log.insert("end", text + "\n\n")
        self.log.configure(state="disabled")
        self.log.see("end")

    def add_step(self, text):
        self.steps.configure(state="normal")
        self.steps.insert("end", f"{datetime.datetime.now():%H:%M:%S}  {text}\n")
        self.steps.configure(state="disabled")
        self.steps.see("end")

    def pump(self):
        try:
            while True:
                kind, *a = self.q.get_nowait()
                if kind == "chat":
                    self.add_chat(*a)
                elif kind == "step":
                    self.add_step(a[0])
                elif kind == "speaking":
                    self.avatar.speaking = a[0]
                elif kind == "status":
                    s = a[0]
                    if s in STATE_COLORS:
                        txt = {"idle": "Say \"Phoebe\" any time" if not self.listener.muted else "Microphone is off. Use Talk or Type.",
                               "listening": "I'm listening...", "thinking": "Thinking..."}[s] if s in ("idle", "listening", "thinking") else s
                        self.set_status(txt, "muted" if (s == "idle" and self.listener.muted) else s)
                    else:
                        self.set_status(s)
        except queue.Empty:
            pass
        self.after(50, self.pump)

    # ------------------------------------------------------------ tray (keeps listening when the window is closed)
    def on_close(self):
        try:
            import pystray
            from PIL import Image
            if self.tray is None:
                img = Image.open(self._asset("phoebe.ico")) if True else None
                menu = pystray.Menu(pystray.MenuItem("Open Phoebe", lambda: self.after(0, self.show), default=True),
                                    pystray.MenuItem("Quit Phoebe", lambda: self.after(0, self.quit_app)))
                self.tray = pystray.Icon("Phoebe", img, "Phoebe is listening", menu)
                self.tray.run_detached()
            self.withdraw()
        except Exception:
            self.quit_app()

    def show(self):
        self.deiconify()
        self.lift()

    def quit_app(self):
        self.listener.quit = True
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        self.destroy()
