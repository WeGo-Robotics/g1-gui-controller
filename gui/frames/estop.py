"""
E-Stop Button - Always visible emergency stop.
Works in any mode: stops joint control loop, sin motions, and damps all motors.
"""

import threading
import tkinter as tk

from ..g1_service import G1Service


class EStopButton(tk.Button):
    def __init__(self, parent):
        super().__init__(
            parent,
            text="E-STOP",
            bg="#cc0000",
            fg="white",
            activebackground="#ff0000",
            activeforeground="white",
            font=("Segoe UI", 14, "bold"),
            relief="flat",
            bd=0,
            padx=18,
            pady=6,
            cursor="hand2",
            command=self._estop,
        )
        self._svc = G1Service()

    def _estop(self):
        threading.Thread(target=self._svc.emergency_stop, daemon=True).start()
