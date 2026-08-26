"""
Sensor panels - IMU readout and camera viewer (ZMQ teleimager stream).
"""

import json
import math
import os
import sys
import threading

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QComboBox, QPushButton, QApplication,
)

from ..g1_service import G1Service
from .qt_common import Card, FG_DIM, FG_MUTED, GREEN, RED, YELLOW

try:
    import cv2
    import numpy as np
    _cv_available = True
except ImportError:
    _cv_available = False

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")

# teleimager lives outside this repo; the path is overridable via config.json.
DEFAULT_TELEIMAGER_PATH = "/home/wego/teleop/xr_teleoperate/teleop/teleimager/src"
DEFAULT_CAM_HOST = "192.168.123.164"
DEFAULT_REQUEST_PORT = 60000

# (config key in the server cam_config, label, ImageClient getter name)
CAMERA_SOURCES = [
    ("head_camera", "머리", "get_head_frame"),
    ("left_wrist_camera", "왼손목", "get_left_wrist_frame"),
    ("right_wrist_camera", "오른손목", "get_right_wrist_frame"),
]


def load_cam_config() -> dict:
    try:
        with open(_CONFIG_PATH) as f:
            cfg = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        cfg = {}
    return {
        "host": cfg.get("cam_zmq_host", DEFAULT_CAM_HOST),
        "request_port": int(cfg.get("cam_request_port", DEFAULT_REQUEST_PORT)),
        "teleimager_path": cfg.get("teleimager_path", DEFAULT_TELEIMAGER_PATH),
    }


class ImuPanel(Card):
    """Roll / Pitch / Yaw for the body IMU (rt/lowstate) and the pelvis IMU."""

    def __init__(self, parent=None):
        super().__init__("IMU", parent)
        self._svc = G1Service()
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(200)

    def _build_ui(self):
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)

        for col, name in enumerate(("Roll", "Pitch", "Yaw"), start=1):
            caption = QLabel(name)
            caption.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt;")
            caption.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(caption, 0, col)

        self._rows = {}
        for row, (key, label) in enumerate(
            (("body", "바디"), ("pelvis", "골반")), start=1
        ):
            caption = QLabel(label)
            caption.setStyleSheet(f"color: {FG_MUTED};")
            grid.addWidget(caption, row, 0)

            values = {}
            for col, name in enumerate(("Roll", "Pitch", "Yaw"), start=1):
                value = QLabel("---")
                value.setObjectName("telemetryValue")
                value.setMinimumWidth(70)
                value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                grid.addWidget(value, row, col)
                values[name] = value
            self._rows[key] = values

        grid.setColumnStretch(4, 1)
        self.addLayout(grid)

        self._note = QLabel(
            f"골반 IMU 토픽: {self._svc.imu_secondary_topic} (수신 없음)")
        self._note.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt;")
        self.addWidget(self._note)

    def _set_row(self, key, rpy):
        for i, name in enumerate(("Roll", "Pitch", "Yaw")):
            text = "---" if rpy is None else f"{math.degrees(rpy[i]):+.1f}°"
            self._rows[key][name].setText(text)

    def _poll(self):
        ls = self._svc.low_state
        self._set_row("body", ls.imu_state.rpy if ls is not None else None)

        pelvis = self._svc.imu_secondary
        self._set_row("pelvis", pelvis.rpy if pelvis is not None else None)
        self._note.setText(
            f"골반 IMU 토픽: {self._svc.imu_secondary_topic}"
            + ("" if pelvis is not None else " (수신 없음)")
        )


class CameraPanel(Card):
    """Live frames from the robot's teleimager ZMQ publisher."""

    _clientReady = pyqtSignal(object, object)   # client, error

    def __init__(self, parent=None):
        super().__init__("카메라", parent)
        self._client = None
        self._sources = []
        self._cfg = load_cam_config()
        self._build_ui()

        self._clientReady.connect(self._on_client_ready)

        # Created before connecting: reconnect() and _on_client_ready touch it.
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(33)

        if _cv_available:
            self._start_connect()
        else:
            self._status.setText("카메라: cv2 없음")
            self._refresh_btn.setEnabled(False)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.stop)

    def _build_ui(self):
        top = QHBoxLayout()
        top.setSpacing(8)

        self._status = QLabel("카메라 연결 중...")
        self._status.setWordWrap(True)
        self._status.setStyleSheet(f"color: {FG_DIM};")
        top.addWidget(self._status, 1)

        self._source_combo = QComboBox()
        self._source_combo.setEnabled(False)
        self._source_combo.setMinimumWidth(100)
        top.addWidget(self._source_combo)

        self._refresh_btn = QPushButton("⟳")
        self._refresh_btn.setToolTip("카메라 다시 연결")
        self._refresh_btn.setFixedWidth(34)
        self._refresh_btn.setCursor(Qt.PointingHandCursor)
        self._refresh_btn.clicked.connect(self.reconnect)
        top.addWidget(self._refresh_btn)

        self.addLayout(top)

        self._view = QLabel()
        self._view.setAlignment(Qt.AlignCenter)
        self._view.setObjectName("videoSurface")
        self._view.setMinimumHeight(140)
        self.addWidget(self._view, 1)

    # ── connection (off the GUI thread: the config request blocks) ──

    def _start_connect(self):
        self._refresh_btn.setEnabled(False)
        self._status.setText("카메라 연결 중...")
        self._status.setStyleSheet(f"color: {FG_DIM};")
        threading.Thread(target=self._connect, daemon=True).start()

    def reconnect(self):
        """Tear the client down and dial the camera server again."""
        self._timer.stop()
        self.stop()
        self._sources = []
        self._source_combo.clear()
        self._source_combo.setEnabled(False)
        self._view.clear()
        self._cfg = load_cam_config()      # pick up edits made in 설정
        self._start_connect()

    def _connect(self):
        try:
            path = self._cfg["teleimager_path"]
            if path and path not in sys.path:
                sys.path.insert(0, path)
            from teleimager.image_client import ImageClient

            client = ImageClient(
                host=self._cfg["host"], request_port=self._cfg["request_port"]
            )
            self._clientReady.emit(client, None)
        except Exception as e:
            self._clientReady.emit(None, e)

    def _on_client_ready(self, client, error):
        self._refresh_btn.setEnabled(True)
        if client is None:
            self._status.setText(f"카메라 초기화 실패: {error}")
            self._status.setStyleSheet(f"color: {RED};")
            return

        self._client = client
        cam_config = client.get_cam_config() or {}
        for key, label, getter in CAMERA_SOURCES:
            if key in cam_config:
                self._sources.append((label, getter))
                self._source_combo.addItem(label)

        if not self._sources:
            self._status.setText("카메라: 사용 가능한 스트림 없음")
            self._status.setStyleSheet(f"color: {RED};")
            return

        self._source_combo.setEnabled(len(self._sources) > 1)
        host = self._cfg["host"]
        self._status.setText(f"카메라: {host} 연결됨")
        self._status.setStyleSheet(f"color: {YELLOW};")
        self._timer.start(33)

    # ── frame polling ────────────────────────────────────────

    def _poll(self):
        if self._client is None or not self._sources:
            return

        _label, getter = self._sources[max(0, self._source_combo.currentIndex())]
        try:
            frame, fps = getattr(self._client, getter)()
        except Exception as e:
            self._status.setText(f"카메라 수신 오류: {e}")
            self._status.setStyleSheet(f"color: {RED};")
            return

        if frame is None:
            self._status.setText("카메라 프레임 없음")
            self._status.setStyleSheet(f"color: {RED};")
            return

        self._status.setText(f"카메라: 수신 중 ({fps:.0f} fps)")
        self._status.setStyleSheet(f"color: {GREEN};")

        rgb = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        h, w = rgb.shape[:2]
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        self._view.setPixmap(QPixmap.fromImage(img).scaled(
            self._view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        ))

    # ── teardown ─────────────────────────────────────────────

    def stop(self):
        if self._client is None:
            return
        try:
            self._client.close()
        except Exception:
            pass
        self._client = None
        # ZMQ_SubscriberManager keeps its state on the class, and close() latches
        # it shut — without this reset a later reconnect raises
        # "SubscriberManager is closed."
        try:
            from teleimager.image_client import ZMQ_SubscriberManager
            ZMQ_SubscriberManager._instance = None
            ZMQ_SubscriberManager._subscriber_threads = {}
            ZMQ_SubscriberManager._running = True
        except Exception:
            pass

    def closeEvent(self, event):
        self.stop()
        super().closeEvent(event)
