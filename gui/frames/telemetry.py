"""
Robot telemetry panel - odometry / pose readouts from rt/lf/sportmodestate.
"""

import math

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QGridLayout, QVBoxLayout, QLabel, QFrame

from ..g1_service import G1Service
from .qt_common import Card, FG_DIM, FG

# (key, label, unit)
_FIELDS = [
    ("body_height", "바디 높이", "m"),
    ("heading",     "로봇 방향", "°"),
    ("travel",      "누적 이동량", "m"),
    ("yaw_speed",   "요 속도", "°/s"),
    ("speed",       "속도", "m/s"),
    ("origin_dist", "원점 거리", "m"),
]


class TelemetryPanel(Card):
    def __init__(self, parent=None):
        super().__init__("로봇 뷰어 (실시간)", parent)
        self._svc = G1Service()
        self._values = {}
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(300)
        self._refresh()

    def _build_ui(self):
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        for i, (key, label, unit) in enumerate(_FIELDS):
            row, col = divmod(i, 3)
            cell = QVBoxLayout()
            cell.setSpacing(3)

            caption = QLabel(f"{label} ({unit})" if unit else label)
            caption.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt;")
            cell.addWidget(caption)

            value = QLabel("--")
            value.setObjectName("telemetryValue")
            value.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            cell.addWidget(value)
            self._values[key] = value

            grid.addLayout(cell, row, col)

        for c in range(3):
            grid.setColumnStretch(c, 1)
        self.addLayout(grid)

    def _refresh(self):
        ls = self._svc.low_state
        ss = self._svc.sport_state

        def put(key, text):
            self._values[key].setText(text)

        if ss is not None:
            put("body_height", f"{ss.body_height:.2f}")
            put("yaw_speed", f"{math.degrees(ss.yaw_speed):+.1f}")
            vx, vy = ss.velocity[0], ss.velocity[1]
            put("speed", f"{math.hypot(vx, vy):.2f}")
            put("origin_dist",
                f"{math.hypot(ss.position[0], ss.position[1]):.2f}")
        else:
            for key in ("body_height", "yaw_speed", "speed", "origin_dist"):
                put(key, "--")

        if ls is not None:
            put("heading", f"{math.degrees(ls.imu_state.rpy[2]):+.1f}")
        else:
            put("heading", "--")

        put("travel", f"{self._svc.travel_distance:.2f}"
            if self._svc.sport_state is not None else "--")
