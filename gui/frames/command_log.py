"""
Command Log Panel - Timestamped log of all commands sent to G1.
"""

import tkinter as tk
from tkinter import ttk
from datetime import datetime

from ..g1_service import G1Service


class CommandLog(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text="명령 로그", padding=5)
        self._svc = G1Service()
        self._build_ui()
        self._svc.on_log = self.append

    def _build_ui(self):
        self._text = tk.Text(self, height=8, width=40, font=("Consolas", 9), state="disabled",
                             bg="#2a2a3d", fg="#cdd6f4", insertbackground="#cdd6f4",
                             selectbackground="#89b4fa", selectforeground="#1e1e2e",
                             highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self._text.yview)
        self._text.configure(yscrollcommand=scrollbar.set)

        self._text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        btn_frame = ttk.Frame(self)
        btn_frame.pack(side="bottom", fill="x")
        ttk.Button(btn_frame, text="지우기", command=self._clear).pack(side="right")

    def append(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}\n"
        self._text.config(state="normal")
        self._text.insert("end", line)
        self._text.see("end")
        self._text.config(state="disabled")

    def _clear(self):
        self._text.config(state="normal")
        self._text.delete("1.0", "end")
        self._text.config(state="disabled")
