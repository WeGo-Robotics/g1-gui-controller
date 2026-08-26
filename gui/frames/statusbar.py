"""
Bottom status bar - transport, IP, mode, control-loop rate, clock.
"""

from datetime import datetime

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QWidget, QHBoxLayout, QLabel, QFrame

from ..g1_service import G1Service
from .. import logutil
from .qt_common import FG_MUTED, FG_DIM, GREEN, RED, Dot


def _interface_ip(name: str) -> str:
    if not name:
        return "--"
    try:
        import psutil
        for addr in psutil.net_if_addrs().get(name, []):
            if addr.family.name == "AF_INET":
                return addr.address
    except Exception:
        pass
    return "--"


class StatusBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("statusBar")
        self.setFixedHeight(34)
        self._svc = G1Service()

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 4, 20, 4)
        root.setSpacing(10)

        self._conn_label = QLabel("연결: --")
        self._conn_label.setStyleSheet(f"color: {FG_MUTED};")
        root.addWidget(self._conn_label)
        self._conn_dot = Dot(8, FG_DIM)
        root.addWidget(self._conn_dot)

        root.addWidget(self._sep())

        self._ip_label = QLabel("IP: --")
        self._ip_label.setStyleSheet(f"color: {FG_MUTED};")
        root.addWidget(self._ip_label)

        root.addWidget(self._sep())

        self._mode_label = QLabel("모드: --")
        self._mode_label.setStyleSheet(f"color: {FG_MUTED};")
        root.addWidget(self._mode_label)

        root.addWidget(self._sep())

        self._loop_label = QLabel("LOOP: -- Hz")
        self._loop_label.setStyleSheet(f"color: {FG_MUTED};")
        root.addWidget(self._loop_label)

        root.addStretch(1)

        self._clock = QLabel("--:--:--")
        self._clock.setStyleSheet(f"color: {FG_MUTED};")
        root.addWidget(self._clock)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(1000)
        self._refresh()

    def _sep(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setFixedHeight(14)
        line.setStyleSheet(f"color: {FG_DIM};")
        return line

    def _refresh(self):
        self._clock.setText(datetime.now().strftime("%H:%M:%S"))
        logutil.log("state", self._svc.diag_snapshot())
        if self._svc._damping:
            logutil.log("motors", self._svc.diag_motors())

        if self._svc.connected:
            self._conn_label.setText("연결: DDS")
            live = self._svc.low_state is not None
            self._conn_dot.setColor(GREEN if live else RED)
        else:
            self._conn_label.setText("연결: 없음")
            self._conn_dot.setColor(FG_DIM)

        self._ip_label.setText(f"IP: {_interface_ip(self._svc.interface)}")

        try:
            mode = self._svc.check_mode() if self._svc.connected else ""
        except Exception:
            mode = ""
        self._mode_label.setText(f"모드: {mode or '디버그'}")

        hz = self._svc.loop_hz
        self._loop_label.setText(
            f"LOOP: {hz:.0f} Hz" if hz else "LOOP: -- Hz"
        )
