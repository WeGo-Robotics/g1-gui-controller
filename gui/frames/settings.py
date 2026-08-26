"""
Settings page - camera stream endpoint and session info.
"""

import json
import os

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFormLayout, QLineEdit, QSpinBox, QPushButton, QHBoxLayout, QLabel,
)

from ..g1_service import G1Service
from .qt_common import Card, FG_DIM, FG_MUTED, GREEN

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")


def _save(data: dict):
    try:
        with open(_CONFIG_PATH) as f:
            cfg = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        cfg = {}
    cfg.update(data)
    with open(_CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


class CameraSettings(Card):
    """teleimager ZMQ endpoint. Takes effect on the next app start."""

    def __init__(self, parent=None):
        super().__init__("카메라 스트림 (ZMQ)", parent)

        from .sensor_monitor import load_cam_config
        cfg = load_cam_config()

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self._host = QLineEdit(cfg["host"])
        form.addRow(self._label("호스트:"), self._host)

        self._port = QSpinBox()
        self._port.setRange(1, 65535)
        self._port.setValue(cfg["request_port"])
        form.addRow(self._label("설정 요청 포트:"), self._port)

        self._path = QLineEdit(cfg["teleimager_path"])
        form.addRow(self._label("teleimager 경로:"), self._path)

        self.addLayout(form)

        row = QHBoxLayout()
        row.addStretch(1)
        self._saved = QLabel("")
        self._saved.setStyleSheet(f"color: {GREEN};")
        row.addWidget(self._saved)
        save_btn = QPushButton("저장")
        save_btn.setProperty("cls", "accent")
        save_btn.clicked.connect(self._do_save)
        row.addWidget(save_btn)
        self.addLayout(row)

        note = QLabel(
            "프레임은 teleimager ZMQ PUB에서 직접 받습니다. 설정 요청 포트로 "
            "카메라 구성을 받아 각 스트림 포트를 구독합니다. "
            "변경한 값은 앱을 다시 시작할 때 적용됩니다."
        )
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt;")
        self.addWidget(note)

    def _label(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(f"color: {FG_MUTED};")
        return lbl

    def _do_save(self):
        _save({
            "cam_zmq_host": self._host.text().strip(),
            "cam_request_port": self._port.value(),
            "teleimager_path": self._path.text().strip(),
        })
        self._saved.setText("저장됨")


class SessionInfo(Card):
    """Current DDS session and a way back to the connection screen."""

    reconnectRequested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__("세션", parent)
        self._svc = G1Service()

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        for label, value in [
            ("인터페이스:", self._svc.interface or "--"),
            ("ROS_DOMAIN_ID:", str(self._svc.domain_id)),
            ("연결 상태:", "연결됨" if self._svc.connected else "미연결"),
        ]:
            caption = QLabel(label)
            caption.setStyleSheet(f"color: {FG_MUTED};")
            val = QLabel(value)
            form.addRow(caption, val)

        self.addLayout(form)

        row = QHBoxLayout()
        row.addStretch(1)
        btn = QPushButton("연결 화면으로")
        btn.clicked.connect(self.reconnectRequested.emit)
        row.addWidget(btn)
        self.addLayout(row)
