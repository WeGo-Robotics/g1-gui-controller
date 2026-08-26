"""
Arm Actions Panel - Grid of preset arm action buttons.
"""

import threading

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QGridLayout, QPushButton

from ..g1_service import G1Service
from .qt_common import Card

# (icon, label, sdk action key, auto_release)
ARM_ACTIONS = [
    ("🔓", "팔 해제", "release arm", False),
    ("🤝", "악수", "shake hand", True),
    ("🙌", "하이파이브", "high five", True),
    ("🫂", "포옹", "hug", True),
    ("👋", "높이 손흔들기", "high wave", False),
    ("👏", "박수", "clap", False),
    ("🖐", "얼굴앞 손흔들기", "face wave", False),
    ("😘", "왼쪽 키스", "left kiss", False),
    # ("💗", "하트", "heart", True),
    # ("💖", "오른쪽 하트", "right heart", True),
    ("☢", "X-ray", "x-ray", True),
    ("🙆", "양손 올리기", "hands up", True),
    ("✋", "오른손 올리기", "right hand up", True),
    ("🙅", "거절", "reject", True),
    ("💋", "오른쪽 키스", "right kiss", False),
    ("😙", "양손 키스", "two-hand kiss", False),
]


class ArmActionsPanel(Card):
    def __init__(self, parent=None):
        super().__init__("통합 제어 (스탠딩 모드)", parent)
        self._svc = G1Service()
        self._build_ui()

    def _build_ui(self):
        cols = 3
        grid = QGridLayout()
        grid.setSpacing(8)

        for i, (icon, label, action_key, auto_release) in enumerate(ARM_ACTIONS):
            btn = QPushButton(f"  {icon}   {label}")
            btn.setObjectName("actionButton")
            btn.setMinimumHeight(38)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(
                lambda _c, k=action_key, ar=auto_release: self._run(k, ar)
            )
            grid.addWidget(btn, i // cols, i % cols)

        for c in range(cols):
            grid.setColumnStretch(c, 1)
        self.addLayout(grid)

    def _run(self, action_key, auto_release):
        threading.Thread(
            target=self._svc.arm_action, args=(action_key, auto_release), daemon=True
        ).start()
