"""
Mode Panel - AI / Debug mode switching and status display.
"""

import threading
import tkinter as tk
from tkinter import ttk, messagebox

from ..g1_service import G1Service


class ModePanel(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text="모드 제어", padding=10)
        self._svc = G1Service()
        self._build_ui()
        self._poll_mode()

    def _build_ui(self):
        self._mode_label = ttk.Label(self, text="현재 모드: ---", font=("", 11, "bold"))
        self._mode_label.pack(anchor="w", pady=(0, 5))

        # LED indicator
        led_frame = ttk.Frame(self)
        led_frame.pack(anchor="w", pady=(0, 10))
        ttk.Label(led_frame, text="LED:").pack(side="left")
        self._led_canvas = tk.Canvas(led_frame, width=20, height=20, highlightthickness=0, bg="#1e1e2e")
        self._led_canvas.pack(side="left", padx=5)
        self._led_rect = self._led_canvas.create_rectangle(2, 2, 18, 18, fill="gray")

        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x")

        self._ai_btn = ttk.Button(btn_frame, text="AI 모드", command=self._set_ai)
        self._ai_btn.pack(side="left", padx=(0, 5))

        self._debug_btn = ttk.Button(btn_frame, text="디버그 모드", command=self._set_debug)
        self._debug_btn.pack(side="left")

    def _set_ai(self):
        self._ai_btn.config(state="disabled")
        threading.Thread(target=self._do_set_ai, daemon=True).start()

    def _do_set_ai(self):
        self._svc.set_mode_ai()
        self.after(500, lambda: self._ai_btn.config(state="normal"))

    def _set_debug(self):
        ok = messagebox.askyesno(
            "디버그 모드 전환",
            "디버그 모드에서는 로봇이 균형을 잡지 못합니다.\n"
            "크레인이 체결되어 있는지 확인하세요.\n\n전환하시겠습니까?"
        )
        if not ok:
            return
        self._debug_btn.config(state="disabled")
        threading.Thread(target=self._do_set_debug, daemon=True).start()

    def _do_set_debug(self):
        self._svc.set_mode_debug()
        self.after(500, lambda: self._debug_btn.config(state="normal"))

    def _poll_mode(self):
        try:
            mode = self._svc.check_mode()
            if mode:
                self._mode_label.config(text=f"현재 모드: {mode}")
                color = {"ai": "#3366ff"}.get(mode, "gray")
            else:
                self._mode_label.config(text="현재 모드: 디버그")
                color = "#cccc00"
            self._led_canvas.itemconfig(self._led_rect, fill=color)
        except Exception:
            pass
        self.after(1000, self._poll_mode)
