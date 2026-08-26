"""
Monitoring page - per-motor temperature / torque table.
"""

import math

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from PyQt5.QtGui import QColor

from ..g1_service import G1Service, JOINT_NAMES, G1_NUM_MOTOR
from .qt_common import Card, FG, FG_DIM, ACCENT, YELLOW, RED

_TEMP_WARN = 60.0
_TEMP_HOT = 75.0

_COLUMNS = ["#", "관절", "각도 (°)", "속도 (°/s)", "토크 (Nm)", "온도 (°C)", "전압 (V)"]


class MotorTable(Card):
    def __init__(self, parent=None):
        super().__init__("모터 상태 (29 DOF)", parent)
        self._svc = G1Service()
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(500)
        self._refresh()

    def _build_ui(self):
        self._table = QTableWidget(G1_NUM_MOTOR, len(_COLUMNS))
        self._table.setHorizontalHeaderLabels(_COLUMNS)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._table.setSelectionMode(QAbstractItemView.NoSelection)
        self._table.setShowGrid(False)
        self._table.setAlternatingRowColors(True)

        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        for c in range(2, len(_COLUMNS)):
            header.setSectionResizeMode(c, QHeaderView.ResizeToContents)

        for row in range(G1_NUM_MOTOR):
            for col in range(len(_COLUMNS)):
                item = QTableWidgetItem("--")
                align = Qt.AlignLeft if col == 1 else Qt.AlignRight
                item.setTextAlignment(align | Qt.AlignVCenter)
                self._table.setItem(row, col, item)
            self._table.item(row, 0).setText(str(row))
            self._table.item(row, 1).setText(JOINT_NAMES[row])
            self._table.setRowHeight(row, 24)

        self.addWidget(self._table, 1)

    def _refresh(self):
        ls = self._svc.low_state
        if ls is None:
            return
        for i in range(G1_NUM_MOTOR):
            ms = ls.motor_state[i]
            temp = ms.temperature
            temp = max(temp) if hasattr(temp, "__len__") else temp

            self._table.item(i, 2).setText(f"{math.degrees(ms.q):+.1f}")
            self._table.item(i, 3).setText(f"{math.degrees(ms.dq):+.1f}")
            self._table.item(i, 4).setText(f"{ms.tau_est:+.2f}")

            temp_item = self._table.item(i, 5)
            temp_item.setText(f"{temp:.0f}")
            temp_item.setForeground(QColor(
                RED if temp >= _TEMP_HOT else
                YELLOW if temp >= _TEMP_WARN else FG
            ))

            self._table.item(i, 6).setText(f"{ms.vol:.1f}")
