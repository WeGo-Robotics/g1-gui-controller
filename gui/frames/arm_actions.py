"""
Arm Actions Panel - Grid of preset arm action buttons.
"""

import threading
from tkinter import ttk

from ..g1_service import G1Service

ARM_ACTIONS = [
    ("팔 해제", "release arm", False),
    ("악수", "shake hand", True),
    ("하이파이브", "high five", True),
    ("포옹", "hug", True),
    ("높이 손흔들기", "high wave", False),
    ("박수", "clap", False),
    ("얼굴앞 손흔들기", "face wave", False),
    ("왼쪽 키스", "left kiss", False),
    # ("하트", "heart", True),
    # ("오른쪽 하트", "right heart", True),
    ("X-ray", "x-ray", True),
    ("양손 올리기", "hands up", True),
    ("오른손 올리기", "right hand up", True),
    ("거절", "reject", True),
    ("오른쪽 키스", "right kiss", False),
    ("양손 키스", "two-hand kiss", False),
]


class ArmActionsPanel(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text="팔 동작 (스탠딩 모드)", padding=10)
        self._svc = G1Service()
        self._build_ui()

    def _build_ui(self):
        cols = 3
        for i, (label, action_key, auto_release) in enumerate(ARM_ACTIONS):
            btn = ttk.Button(
                self, text=label,
                command=lambda k=action_key, ar=auto_release: self._run(k, ar),
            )
            btn.grid(row=i // cols, column=i % cols, padx=2, pady=2, sticky="ew")

        for c in range(cols):
            self.columnconfigure(c, weight=1)

    def _run(self, action_key, auto_release):
        threading.Thread(
            target=self._svc.arm_action, args=(action_key, auto_release), daemon=True
        ).start()
