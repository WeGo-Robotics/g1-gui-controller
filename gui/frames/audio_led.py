"""
Audio / LED Control Panel - Volume, TTS, LED color.
"""

import threading
import tkinter as tk
from tkinter import ttk, colorchooser

from ..g1_service import G1Service


class AudioLedPanel(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text="오디오 / LED", padding=10)
        self._svc = G1Service()
        self._build_ui()

    def _build_ui(self):
        # -- Volume --
        vol_frame = ttk.Frame(self)
        vol_frame.pack(fill="x", pady=(0, 8))
        ttk.Label(vol_frame, text="볼륨:").pack(side="left")
        self._vol_var = tk.IntVar(value=50)
        self._vol_scale = ttk.Scale(
            vol_frame, from_=0, to=100, variable=self._vol_var, orient="horizontal"
        )
        self._vol_scale.pack(side="left", fill="x", expand=True, padx=5)
        self._vol_label = ttk.Label(vol_frame, text="50", width=4)
        self._vol_label.pack(side="left")
        ttk.Button(vol_frame, text="적용", width=4, command=self._set_volume).pack(side="left", padx=(5, 0))

        self._vol_scale.bind("<Motion>", self._vol_moved)

        # -- TTS --
        tts_frame = ttk.Frame(self)
        tts_frame.pack(fill="x", pady=(0, 8))
        ttk.Label(tts_frame, text="TTS:").pack(side="left")
        self._tts_entry = ttk.Entry(tts_frame)
        self._tts_entry.pack(side="left", fill="x", expand=True, padx=5)
        ttk.Button(tts_frame, text="발화", width=4, command=self._do_tts).pack(side="left")

        # -- LED --
        led_frame = ttk.Frame(self)
        led_frame.pack(fill="x")
        ttk.Label(led_frame, text="LED:").pack(side="left")
        self._led_preview = tk.Canvas(led_frame, width=24, height=24, highlightthickness=1, bg="#1e1e2e")
        self._led_preview.pack(side="left", padx=5)
        self._led_rect = self._led_preview.create_rectangle(0, 0, 24, 24, fill="#000000")
        self._led_color = (0, 0, 0)
        ttk.Button(led_frame, text="색상 선택", command=self._pick_color).pack(side="left")
        ttk.Button(led_frame, text="적용", width=4, command=self._set_led).pack(side="left", padx=(5, 0))

    def _vol_moved(self, _event=None):
        self._vol_label.config(text=str(self._vol_var.get()))

    def _set_volume(self):
        val = self._vol_var.get()
        threading.Thread(target=self._svc.set_volume, args=(val,), daemon=True).start()

    def _do_tts(self):
        text = self._tts_entry.get().strip()
        if text:
            threading.Thread(target=self._svc.tts, args=(text,), daemon=True).start()

    def _pick_color(self):
        color = colorchooser.askcolor(title="LED 색상 선택")
        if color and color[0]:
            r, g, b = [int(c) for c in color[0]]
            self._led_color = (r, g, b)
            self._led_preview.itemconfig(self._led_rect, fill=color[1])

    def _set_led(self):
        r, g, b = self._led_color
        threading.Thread(target=self._svc.led_control, args=(r, g, b), daemon=True).start()
