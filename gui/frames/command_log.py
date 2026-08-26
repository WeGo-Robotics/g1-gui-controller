"""
Command Log Panel - Timestamped log of all commands sent to G1.
"""

from datetime import datetime

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QHBoxLayout, QPushButton, QTextEdit

from ..g1_service import G1Service
from .qt_common import Card


class CommandLog(Card):
    # G1Service logs from worker threads — route through a signal so the
    # QTextEdit is only ever touched on the GUI thread.
    _logged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__("명령 로그", parent)
        self._svc = G1Service()
        self._build_ui()
        self._logged.connect(self._append_gui)
        self._svc.on_log = self.append

    def _build_ui(self):
        self._text = QTextEdit()
        self._text.setReadOnly(True)
        self._text.setFont(QFont("Monospace", 9))
        self._text.setMinimumHeight(150)
        self.addWidget(self._text, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        clear_btn = QPushButton("지우기")
        clear_btn.clicked.connect(self._text.clear)
        btn_row.addWidget(clear_btn)
        self.addLayout(btn_row)

    def append(self, msg: str):
        """Thread-safe: callable from any thread."""
        self._logged.emit(msg)

    def _append_gui(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self._text.append(f"[{ts}] {msg}")
        sb = self._text.verticalScrollBar()
        sb.setValue(sb.maximum())
