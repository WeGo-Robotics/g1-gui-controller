"""
Top bar - title, connection summary, E-STOP.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QWidget, QHBoxLayout, QLabel

from ..g1_service import G1Service
from .qt_common import ACCENT, FG_MUTED, GREEN, FG_DIM, Dot
from .estop import EStopButton


class TopBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("topBar")
        self.setFixedHeight(64)
        self._svc = G1Service()

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 10, 20, 10)
        root.setSpacing(10)

        accent_bar = QWidget()
        accent_bar.setFixedWidth(4)
        accent_bar.setStyleSheet(
            f"background-color: {ACCENT}; border-radius: 2px;"
        )
        root.addWidget(accent_bar)

        title = QLabel("G1 Control Panel")
        title.setObjectName("appTitle")
        root.addWidget(title)

        root.addSpacing(14)
        root.addWidget(Dot(8, GREEN if self._svc.connected else FG_DIM))

        info = QLabel(f"DOMAIN_ID: {self._svc.domain_id}")
        info.setStyleSheet(f"color: {FG_MUTED};")
        root.addWidget(info)

        root.addStretch(1)
        root.addWidget(EStopButton())
