"""
E-Stop Button - Always visible emergency stop.
Works in any mode: stops joint control loop, sin motions, and damps all motors.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import QPushButton

from ..g1_service import G1Service
from .. import logutil

_STYLE = """
QPushButton {
    background-color: #cc0000;
    color: white;
    font-size: 14pt;
    font-weight: bold;
    border: none;
    border-radius: 4px;
    padding: 6px 18px;
}
QPushButton:hover  { background-color: #ff0000; }
QPushButton:pressed{ background-color: #990000; }
"""


class EStopButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__("E-STOP", parent)
        self._svc = G1Service()
        self.setStyleSheet(_STYLE)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.clicked.connect(self._estop)

    def _estop(self):
        logutil.log("ui", "E-STOP button clicked")
        logutil.run_guarded("estop", self._svc.emergency_stop)
