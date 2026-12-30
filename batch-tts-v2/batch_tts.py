"""Batch Text-to-Speech Generator V2. Local UI, online Microsoft Edge speech."""
import asyncio
import csv
import io
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import webbrowser
import edge_tts

ORIGINAL = "https://gemini.google.com/share/9133a63666c3"
MAX_CHARS, MAX_CLIPS = 100000, 500

def split_text(text, mode):
    text = text.strip()
    if not text:
        return []
    if len(text) > MAX_CHARS:
        raise ValueError(f"Limit: {MAX_CHARS:,} characters per batch.")
    if mode == "Full text":
        pieces = [text]
    elif mode == "New lines":
        pieces = text.splitlines()
    elif mode == "Commas":
        pieces = text.split(",")
    else:
        # Keep terminal punctuation attached; Greek question mark may be ';' or U+037E.
        # Avoid splitting decimal numbers and one-letter initials when not followed by space.
        pieces = re.split(r"(?<=[.!?;;…])\s+|\n+", text)
    result = [p.strip() for p in pieces if p.strip()]
    if len(result) > MAX_CLIPS:
        raise ValueError(f"Limit: {MAX_CLIPS} clips. Split the input into smaller batches.")
    return result

async def fetch_voices():
    return sorted(await edge_tts.list_voices(), key=lambda v: (v["Locale"], v["ShortName"]))

async def synthesise(text, voice, rate=0, pitch=0, volume=0):
    data = bytearray()
    service = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz", volume=f"{volume:+d}%", connect_timeout=15, receive_timeout=45)
    async for event in service.stream():
        if event["type"] == "audio":
            data.extend(event["data"])
    if not data:
        raise RuntimeError("The speech service returned no audio.")
    return bytes(data)

def make_archive(rows, voice, rate, pitch, volume):
    # rows contain (clip_number, input_text, mp3_bytes_or_None, status)
    mem = io.BytesIO()
    table = io.StringIO(newline="")
    writer = csv.writer(table)
    writer.writerow(["number", "filename", "voice", "rate_percent", "pitch_hz", "volume_percent", "status", "text"])
    with ZipFile(mem, "w", ZIP_DEFLATED) as z:
        for i, text, data, status in rows:
            name = f"clip_{i:04d}.mp3" if data else ""
            if data:
                z.writestr(name, data)
            # Guard spreadsheet formula injection in user-generated text.
            safe = "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text
            writer.writerow([i, name, voice, rate, pitch, volume, status, safe])
        z.writestr("index.csv", table.getvalue().encode("utf-8-sig"))
    return mem.getvalue()

def desktop_open(path):
    if sys.platform == "win32":
        os.startfile(str(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Utilities Lab | Batch Text-to-Speech Generator V2")
        self.geometry("1000x780")
        self.minsize(720, 600)
        self.configure(background="#f7f8fc")
        self.style = ttk.Style(self)
        self.style.configure("Title.TLabel", font=("Segoe UI", 19, "bold"), foreground="#263b9e")
        self.style.configure("Note.TLabel", foreground="#53617b")
        self.events = queue.Queue()
        self.cancel_flag = threading.Event()
        self.busy = False
        self.voices = []
        self.rows = []
        self.settings = None
        self.tmp = tempfile.TemporaryDirectory(prefix="BatchTTS-")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._ui()
        self.after(80, self.drain)
        self.load_voices()

    def _ui(self):
        main = ttk.Frame(self, padding=16)
        main.pack(fill="both", expand=True)
        ttk.Label(main, text="Batch Text-to-Speech Generator V2", style="Title.TLabel").pack(anchor="w")
        ttk.Label(main, text="Microsoft Edge Neural · Local interface / online synthesis · No user API key", style="Note.TLabel").pack(anchor="w")
        ttk.Button(main, text="Open original Gemini edition (V1)", command=lambda: webbrowser.open(ORIGINAL)).pack(anchor="w", pady=6)
        ttk.Label(main, text="Text is sent to Microsoft for speech generation. Avoid confidential material.").pack(anchor="w", pady=(1, 8))
        inputbox = ttk.LabelFrame(main, text="Text input / Εισαγωγή κειμένου", padding=8)
        inputbox.pack(fill="both", expand=True)
        self.text = tk.Text(inputbox, wrap="word", height=7, undo=True, font=("Segoe UI", 11))
        sb = ttk.Scrollbar(inputbox, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        settings = ttk.LabelFrame(main, text="Voice & settings / Φωνή και ρυθμίσεις", padding=8)
        settings.pack(fill="x", pady=8)
        ttk.Label(settings, text="Language").grid(row=0, column=0, sticky="w")
        self.locale = ttk.Combobox(settings, state="readonly", values=["All languages", "el-GR", "en-GB", "en-US"], width=15)
        self.locale.set("en-GB")
        self.locale.grid(row=0, column=1, sticky="ew", padx=5)
        self.locale.bind("<<ComboboxSelected>>", lambda _: self.filter_voices())
        ttk.Label(settings, text="Voice").grid(row=0, column=2, sticky="w")
        self.voice = ttk.Combobox(settings, state="readonly", width=42)
        self.voice.grid(row=0, column=3, sticky="ew", padx=5)
        self.refresh = ttk.Button(settings, text="Refresh voices", command=self.load_voices)
        self.refresh.grid(row=0, column=4, sticky="e")
        settings.columnconfigure(3, weight=1)
        self.mode = ttk.Combobox(settings, state="readonly", values=["Sentences", "New lines", "Commas", "Full text"], width=15)
        self.mode.set("Sentences")
        ttk.Label(settings, text="Split by").grid(row=1, column=0, sticky="w", pady=6)
        self.mode.grid(row=1, column=1, sticky="w", padx=5)
        ttk.Label(settings, text="Rate / pitch / volume").grid(row=1, column=2, sticky="w")
        tune = ttk.Frame(settings)
        tune.grid(row=1, column=3, columnspan=2, sticky="w")
        self.rate = tk.IntVar(value=0)
        self.pitch = tk.IntVar(value=0)
        self.volume = tk.IntVar(value=0)
        for label, var, low, high in [("%", self.rate, -50, 50), ("Hz", self.pitch, -50, 50), ("%", self.volume, -50, 50)]:
            ttk.Spinbox(tune, from_=low, to=high, width=5, textvariable=var).pack(side="left", padx=(0, 3))
            ttk.Label(tune, text=label).pack(side="left", padx=(0, 7))
        ttk.Button(settings, text="Clear speech preset (-8% rate)", command=self.clear_preset).grid(row=2, column=0, columnspan=3, sticky="w")
        ttk.Label(settings, text="Preset adjusts pacing only; not phonetic verification.", style="Note.TLabel").grid(row=2, column=3, columnspan=2, sticky="w")
        controls = ttk.Frame(main)
        controls.pack(fill="x")
        self.generate = ttk.Button(controls, text="Generate batch", command=self.start_batch, state="disabled")
        self.generate.pack(side="left")
        self.full = ttk.Button(controls, text="Generate full text", command=lambda: self.start_batch("Full text"), state="disabled")
        self.full.pack(side="left", padx=8)
        self.stop = ttk.Button(controls, text="Cancel after current clip", command=self.cancel_flag.set, state="disabled")
        self.stop.pack(side="left")
        self.progress = ttk.Progressbar(main, mode="determinate")
        self.progress.pack(fill="x", pady=8)
        self.status = tk.StringVar(value="Loading voice catalogue…")
        ttk.Label(main, textvariable=self.status, wraplength=950).pack(anchor="w")
        result = ttk.Frame(main)
        result.pack(fill="both", expand=True, pady=8)
        self.tree = ttk.Treeview(result, columns=("number", "text", "status"), show="headings", selectmode="browse", height=6)
        for name, title, width in [("number", "#", 55), ("text", "Text", 540), ("status", "Status", 170)]:
            self.tree.heading(name, text=title)
            self.tree.column(name, width=width, stretch=name == "text")
        ts = ttk.Scrollbar(result, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ts.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ts.pack(side="right", fill="y")
        bottom = ttk.Frame(main)
        bottom.pack(fill="x")
        self.play = ttk.Button(bottom, text="Play selected MP3", command=self.preview, state="disabled")
        self.play.pack(side="left")
        self.save_mp3 = ttk.Button(bottom, text="Save selected MP3", command=self.export_mp3, state="disabled")
        self.save_mp3.pack(side="left", padx=8)
        self.save = ttk.Button(bottom, text="Save batch ZIP", command=self.export_zip, state="disabled")
        self.save.pack(side="right")
        ttk.Label(main, text="ZIP includes numbered MP3 files and index.csv. Failed/cancelled clips are explicitly marked.", style="Note.TLabel").pack(anchor="w", pady=(6, 0))

    def clear_preset(self):
        self.rate.set(-8)
        self.pitch.set(0)
        self.volume.set(0)

    def set_busy(self, busy, generating=False):
        self.busy = busy
        state = "disabled" if busy or not self.voices else "normal"
        self.generate.config(state=state)
        self.full.config(state=state)
        self.refresh.config(state="disabled" if busy else "normal")
        self.stop.config(state="normal" if busy and generating else "disabled")
        result_state = "normal" if not busy and any(row[2] for row in self.rows) else "disabled"
        for b in (self.play, self.save_mp3, self.save):
            b.config(state=result_state)

    def load_voices(self):
        if self.busy:
            return
        self.set_busy(True)
        self.status.set("Fetching Microsoft voice catalogue (internet required)…")
        def worker():
            try:
                self.events.put(("voices", asyncio.run(asyncio.wait_for(fetch_voices(), 30))))
            except Exception:
                self.events.put(("voice_error", "Could not retrieve voices. Check internet and click Refresh voices."))
        threading.Thread(target=worker, daemon=True).start()

    def filter_voices(self):
        loc = self.locale.get()
        values = [f'{v["ShortName"]} ({v.get("Gender", "")})' for v in self.voices if loc == "All languages" or v["Locale"] == loc]
        old = self.voice.get()
        self.voice["values"] = values
        self.voice.set(old if old in values else values[0] if values else "")

    def start_batch(self, forced=None):
        if self.busy:
            return
        try:
            pieces = split_text(self.text.get("1.0", "end-1c"), forced or self.mode.get())
            voice = self.voice.get().split(" ")[0]
            if not pieces:
                raise ValueError("Paste some text first.")
            if voice not in {v["ShortName"] for v in self.voices}:
                raise ValueError("Select an available voice first.")
            settings = (voice, self.rate.get(), self.pitch.get(), self.volume.get())
            if not all(-50 <= x <= 50 for x in settings[1:]):
                raise ValueError("Rate, pitch and volume must be between -50 and +50.")
        except (ValueError, tk.TclError) as err:
            messagebox.showerror("Check input", str(err))
            return
        if self.rows and not messagebox.askyesno("Replace batch?", "Generate a new batch and replace previous results?"):
            return
        self.cancel_flag.clear()
        self.settings = settings
        self.rows = []
        self.tree.delete(*self.tree.get_children())
        self.progress.configure(value=0, maximum=len(pieces))
        self.set_busy(True, generating=True)
        self.status.set(f"Generating {len(pieces)} clip(s)…")
        async def run():
            for i, text in enumerate(pieces, 1):
                if self.cancel_flag.is_set():
                    self.events.put(("row", (i, text, None, "Cancelled")))
                    continue
                try:
                    data = await asyncio.wait_for(synthesise(text, *settings), 240)
                    row = (i, text, data, "Ready")
                except Exception as exc:
                    row = (i, text, None, "Failed: " + type(exc).__name__)
                self.events.put(("row", row))
            self.events.put(("done", len(pieces)))
        threading.Thread(target=lambda: asyncio.run(run()), daemon=True).start()

    def drain(self):
        try:
            while True:
                event, value = self.events.get_nowait()
                if event == "voices":
                    self.voices = value
                    locales = sorted({v["Locale"] for v in value})
                    self.locale["values"] = ["All languages", *locales]
                    if self.locale.get() not in self.locale["values"]:
                        self.locale.set("All languages")
                    self.filter_voices()
                    self.status.set(f"{len(value)} voices available. Select a language and voice.")
                    self.set_busy(False)
                elif event == "voice_error":
                    self.status.set(value)
                    self.set_busy(False)
                elif event == "row":
                    self.rows.append(value)
                    num, text, _, status = value
                    self.tree.insert("", "end", iid=str(num), values=(num, text.replace("\n", " ")[:180], status))
                    self.progress.configure(value=len(self.rows))
                    self.status.set(f"Processed {len(self.rows)} clip(s)…")
                elif event == "done":
                    count = sum(bool(r[2]) for r in self.rows)
                    self.status.set(f"{count}/{value} clips generated. Save ZIP or select a clip to play/save.")
                    self.set_busy(False)
        except queue.Empty:
            pass
        self.after(80, self.drain)

    def selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select a clip", "Choose a generated row first.")
            return None
        row = next((r for r in self.rows if str(r[0]) == sel[0]), None)
        if not row or not row[2]:
            messagebox.showinfo("No audio", "This row was not generated.")
            return None
        return row

    def preview(self):
        row = self.selected()
        if row:
            try:
                p = Path(self.tmp.name) / f"clip_{row[0]:04d}.mp3"
                p.write_bytes(row[2])
                desktop_open(p)
            except OSError as err:
                messagebox.showerror("Could not open player", str(err))

    def export_mp3(self):
        row = self.selected()
        if not row:
            return
        path = filedialog.asksaveasfilename(defaultextension=".mp3", initialfile=f"clip_{row[0]:04d}.mp3", filetypes=[("MP3 Audio", "*.mp3")])
        if path:
            try:
                Path(path).write_bytes(row[2])
                self.status.set("Saved MP3.")
            except OSError as err:
                messagebox.showerror("Save failed", str(err))

    def export_zip(self):
        if self.busy or not self.settings:
            return
        path = filedialog.asksaveasfilename(defaultextension=".zip", initialfile="batch_audio.zip", filetypes=[("ZIP archive", "*.zip")])
        if path:
            try:
                Path(path).write_bytes(make_archive(self.rows, *self.settings))
                self.status.set("Saved ZIP with MP3 clips and index.csv.")
            except OSError as err:
                messagebox.showerror("Save failed", str(err))

    def close(self):
        if self.busy and not messagebox.askyesno("Close?", "An operation is running. Close and discard unsaved clips?"):
            return
        self.cancel_flag.set()
        try:
            self.tmp.cleanup()
        except OSError:
            pass
        self.destroy()

if __name__ == "__main__":
    App().mainloop()
