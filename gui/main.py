#!/usr/bin/env python3
"""
G1 Controller GUI - Main entry point.
Usage: python3 -m g1.gui.main
   or: python3 src/g1/gui/main.py
"""

import sys
import os
import threading
import tkinter as tk
from tkinter import ttk

# Allow running as script or module
if __name__ == "__main__":
    _here = os.path.dirname(os.path.abspath(__file__))
    _src = os.path.join(_here, "..")
    if _src not in sys.path:
        sys.path.insert(0, os.path.abspath(_src))

from gui.g1_service import G1Service
from gui.frames.connection import ConnectionFrame
from gui.frames.mode_panel import ModePanel
from gui.frames.loco_control import LocoControl
from gui.frames.arm_actions import ArmActionsPanel
from gui.frames.audio_led import AudioLedPanel
from gui.frames.sensor_monitor import SensorMonitor
from gui.frames.joint_control import JointControlPanel
from gui.frames.command_log import CommandLog
from gui.frames.estop import EStopButton

# ── Color palette ────────────────────────────────────────────
BG = "#1e1e2e"
BG_SURFACE = "#2a2a3d"
BG_CARD = "#313145"
FG = "#cdd6f4"
FG_DIM = "#7f849c"
ACCENT = "#89b4fa"
RED = "#f38ba8"
GREEN = "#a6e3a1"
YELLOW = "#f9e2af"


def _apply_theme(root: tk.Tk):
    """Apply a dark theme using ttk style + clam base."""
    root.configure(bg=BG)

    style = ttk.Style(root)
    style.theme_use("clam")

    # General
    style.configure(".", background=BG, foreground=FG, borderwidth=0,
                     font=("Segoe UI", 10))
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=FG)
    style.configure("TLabelframe", background=BG, foreground=ACCENT,
                     bordercolor=BG_CARD, relief="flat")
    style.configure("TLabelframe.Label", background=BG, foreground=ACCENT,
                     font=("Segoe UI", 10, "bold"))
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", background=BG_CARD, foreground=FG,
                     padding=(14, 6), font=("Segoe UI", 10))
    style.map("TNotebook.Tab",
              background=[("selected", ACCENT)],
              foreground=[("selected", BG)])
    style.configure("TButton", background=BG_CARD, foreground=FG,
                     padding=(10, 5), relief="flat", font=("Segoe UI", 10))
    style.map("TButton",
              background=[("active", BG_SURFACE), ("disabled", BG)],
              foreground=[("disabled", FG_DIM)])
    style.configure("Accent.TButton", background=ACCENT, foreground=BG,
                     font=("Segoe UI", 10, "bold"))
    style.map("Accent.TButton", background=[("active", "#74a8e8")])
    style.configure("TEntry", fieldbackground=BG_SURFACE, foreground=FG,
                     insertcolor=FG, bordercolor=BG_CARD, padding=4)
    style.configure("TCombobox", fieldbackground=BG_SURFACE, foreground=FG,
                     arrowcolor=FG, bordercolor=BG_CARD)
    style.map("TCombobox", fieldbackground=[("readonly", BG_SURFACE)])
    style.configure("TScale", background=BG, troughcolor=BG_CARD)
    style.configure("TSpinbox", fieldbackground=BG_SURFACE, foreground=FG,
                     arrowcolor=FG, bordercolor=BG_CARD)
    style.configure("TSeparator", background=BG_CARD)
    style.configure("TScrollbar", background=BG_CARD, troughcolor=BG,
                     arrowcolor=FG_DIM, bordercolor=BG)
    style.configure("Horizontal.TScale", background=BG, troughcolor=BG_CARD)

    # Dim label
    style.configure("Dim.TLabel", foreground=FG_DIM)

    # Status colors
    style.configure("Green.TLabel", foreground=GREEN)
    style.configure("Red.TLabel", foreground=RED)
    style.configure("Yellow.TLabel", foreground=YELLOW)

    # Card-like frame
    style.configure("Card.TFrame", background=BG_CARD)
    style.configure("Card.TLabel", background=BG_CARD, foreground=FG)
    style.configure("Card.TLabelframe", background=BG_CARD,
                     bordercolor="#3b3b55")
    style.configure("Card.TLabelframe.Label", background=BG_CARD,
                     foreground=ACCENT)

    # Title
    style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"),
                     foreground=FG)
    style.configure("Subtitle.TLabel", font=("Segoe UI", 11, "bold"),
                     foreground=ACCENT)

    # Top bar
    style.configure("TopBar.TFrame", background=BG_SURFACE)
    style.configure("TopBar.TLabel", background=BG_SURFACE, foreground=FG)
    style.configure("TopBarDim.TLabel", background=BG_SURFACE,
                     foreground=FG_DIM)


class G1App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("G1 Controller")
        self.root.geometry("1200x800")
        self.root.minsize(900, 600)

        _apply_theme(self.root)

        self._svc = G1Service()
        self._show_connection()

    def _show_connection(self):
        """Show the connection/setup screen."""
        self._clear_root()
        self._conn_frame = ConnectionFrame(
            self.root, on_connect=self._on_connect, on_skip=self._show_main,
        )
        self._conn_frame.pack(expand=True)

    def _on_connect(self, interface: str, domain_id: int):
        """Called from ConnectionFrame after user clicks connect."""
        try:
            self._svc.connect(interface, domain_id)
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("연결 실패", str(e))
            self._conn_frame._connect_btn.config(state="normal", text="연결")
            return
        self._show_main()

    def _show_main(self):
        """Show the main control panel."""
        self._clear_root()

        # -- Top bar --
        top_bar = ttk.Frame(self.root, style="TopBar.TFrame", padding=(12, 8))
        top_bar.pack(fill="x")

        ttk.Label(
            top_bar, text="G1 Control Panel",
            style="TopBar.TLabel", font=("Segoe UI", 15, "bold"),
        ).pack(side="left")

        ttk.Label(
            top_bar,
            text=f"IF: {self._svc.interface}  |  DOMAIN_ID: {self._svc.domain_id}",
            style="TopBarDim.TLabel",
        ).pack(side="left", padx=20)

        EStopButton(top_bar).pack(side="right")

        # -- Notebook (tabs) for main content --
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=8, pady=(4, 8))

        # Tab 1: Control
        control_tab = ttk.Frame(notebook, padding=8)
        notebook.add(control_tab, text="  제어  ")

        # Left column
        left = ttk.Frame(control_tab)
        left.pack(side="left", fill="y", padx=(0, 6))

        ModePanel(left).pack(fill="x", pady=(0, 6))
        ArmActionsPanel(left).pack(fill="x", pady=(0, 6))
        AudioLedPanel(left).pack(fill="x")

        # Center column
        center = ttk.Frame(control_tab)
        center.pack(side="left", fill="both", expand=True, padx=6)

        LocoControl(center).pack(fill="x", pady=(0, 6))
        CommandLog(center).pack(fill="both", expand=True)

        # Right column
        right = ttk.Frame(control_tab)
        right.pack(side="left", fill="both", expand=True, padx=(6, 0))

        SensorMonitor(right).pack(fill="both", expand=True)

        # Tab 2: Joint Control
        joint_tab = ttk.Frame(notebook, padding=8)
        notebook.add(joint_tab, text="  관절 제어  ")

        JointControlPanel(joint_tab).pack(fill="both", expand=True)

    def _clear_root(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def run(self):
        self.root.mainloop()


def main():
    app = G1App()
    app.run()


if __name__ == "__main__":
    main()
