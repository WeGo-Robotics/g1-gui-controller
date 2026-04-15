"""
Locomotion Control - Move sliders, posture buttons, virtual joystick.
"""

import threading
import tkinter as tk
from tkinter import ttk

from ..g1_service import G1Service


class LocoControl(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text="보행 제어 (AI 모드)", padding=10)
        self._svc = G1Service()
        self._build_ui()

    def _build_ui(self):
        # -- Joystick (Canvas) --
        joy_frame = ttk.Frame(self)
        joy_frame.pack(pady=(0, 10))

        ttk.Label(joy_frame, text="조이스틱 (드래그)").pack()

        self._joy_size = 150
        self._joy_canvas = tk.Canvas(
            joy_frame, width=self._joy_size, height=self._joy_size,
            bg="#2a2a3d", highlightthickness=0, relief="flat",
        )
        self._joy_canvas.pack()
        mid = self._joy_size // 2
        # crosshair
        self._joy_canvas.create_line(mid, 0, mid, self._joy_size, fill="#3b3b55")
        self._joy_canvas.create_line(0, mid, self._joy_size, mid, fill="#3b3b55")
        self._joy_dot = self._joy_canvas.create_oval(
            mid - 8, mid - 8, mid + 8, mid + 8, fill="#89b4fa", outline="#74a8e8"
        )
        self._joy_dragging = False
        self._joy_canvas.bind("<ButtonPress-1>", self._joy_press)
        self._joy_canvas.bind("<B1-Motion>", self._joy_drag)
        self._joy_canvas.bind("<ButtonRelease-1>", self._joy_release)

        # Rotation slider
        rot_frame = ttk.Frame(self)
        rot_frame.pack(fill="x", pady=(0, 10))
        ttk.Label(rot_frame, text="회전 (vz):").pack(side="left")
        self._vz_var = tk.DoubleVar(value=0.0)
        self._vz_scale = ttk.Scale(rot_frame, from_=-1.0, to=1.0, variable=self._vz_var, orient="horizontal")
        self._vz_scale.pack(side="left", fill="x", expand=True, padx=5)
        self._vz_label = ttk.Label(rot_frame, text="0.00", width=5)
        self._vz_label.pack(side="left")
        self._vz_scale.bind("<ButtonRelease-1>", self._vz_release)

        # -- Posture buttons --
        ttk.Separator(self, orient="horizontal").pack(fill="x", pady=5)

        posture_frame = ttk.Frame(self)
        posture_frame.pack(fill="x")

        buttons = [
            # ("일어서기", self._svc.squat2standup),
            # ("앉기", self._svc.standup2squat),
            # ("높은 자세", self._svc.high_stand),
            # ("낮은 자세", self._svc.low_stand),
            # ("댐핑", self._svc.damp),
            # ("제로 토크", self._svc.zero_torque),
            # ("누워서 일어서기", self._svc.lie2standup),
        ]

        for i, (text, cmd) in enumerate(buttons):
            btn = ttk.Button(posture_frame, text=text, command=lambda c=cmd: self._run_bg(c))
            btn.grid(row=i // 3, column=i % 3, padx=2, pady=2, sticky="ew")

        for c in range(3):
            posture_frame.columnconfigure(c, weight=1)

    def _run_bg(self, func):
        threading.Thread(target=func, daemon=True).start()

    # -- Joystick logic --

    def _joy_press(self, event):
        self._joy_dragging = True
        self._joy_update(event.x, event.y)

    def _joy_drag(self, event):
        if self._joy_dragging:
            self._joy_update(event.x, event.y)

    def _joy_release(self, _event):
        self._joy_dragging = False
        mid = self._joy_size // 2
        self._joy_canvas.coords(self._joy_dot, mid - 8, mid - 8, mid + 8, mid + 8)
        self._svc.move(0, 0, 0)

    def _send_move(self, vx=None, vy=None, vz=None):
        if vx is None:
            vx = 0.0
        if vy is None:
            vy = 0.0
        if vz is None:
            vz = self._vz_var.get() * 0.5
        self._vz_label.config(text=f"{vz:.2f}")
        threading.Thread(target=self._svc.move, args=(vx, vy, vz), daemon=True).start()

    def _joy_update(self, x, y):
        mid = self._joy_size // 2
        radius = mid - 10
        dx = max(-radius, min(x - mid, radius))
        dy = max(-radius, min(y - mid, radius))
        self._joy_canvas.coords(
            self._joy_dot, mid + dx - 8, mid + dy - 8, mid + dx + 8, mid + dy + 8
        )
        vx = -dy / radius * 0.5   # forward: up on canvas
        vy = -dx / radius * 0.3   # left: left on canvas
        self._send_move(vx, vy)

    def _vz_release(self, _event):
        vz = self._vz_var.get() * 0.5
        self._send_move(0.0, 0.0, vz)
        self.after(500, self._vz_stop)

    def _vz_stop(self):
        self._vz_var.set(0.0)
        self._vz_label.config(text="0.00")
        threading.Thread(target=self._svc.move, args=(0, 0, 0), daemon=True).start()
