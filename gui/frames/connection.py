"""
Connection Frame - Network interface selection + ROS_DOMAIN_ID setting.
Shown at app startup before the main control panel.
"""

import os
import json

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSpinBox,
    QPushButton, QGroupBox, QMessageBox, QApplication,
)

import psutil

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")


def _load_config() -> dict:
    try:
        with open(CONFIG_PATH, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_config(data: dict):
    try:
        existing = _load_config()
        existing.update(data)
        with open(CONFIG_PATH, "w") as f:
            json.dump(existing, f, indent=2)
    except OSError:
        pass


def _get_interfaces() -> dict:
    """Return {interface_name: ip_address} for all network interfaces."""
    result = {}
    for name, addrs in psutil.net_if_addrs().items():
        for addr in addrs:
            if addr.family.name == "AF_INET":
                result[name] = addr.address
                break
        else:
            result[name] = "N/A"
    return result


class ConnectionFrame(QWidget):
    def __init__(self, parent=None, on_connect=None, on_skip=None):
        """
        Args:
            on_connect: callback(interface: str, domain_id: int) called on connect
            on_skip: callback() called when user skips connection (debug mode)
        """
        super().__init__(parent)
        self._on_connect = on_connect
        self._on_skip = on_skip
        self._interfaces = _get_interfaces()
        self._config = _load_config()

        self._build_ui()

    def _build_ui(self):
        # Outer layout only centres the card; the card itself keeps a fixed
        # width so the widgets do not stretch across the whole window.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.addStretch(1)

        card_row = QHBoxLayout()
        card_row.addStretch(1)

        card = QWidget()
        card.setFixedWidth(460)
        card_row.addWidget(card)

        card_row.addStretch(1)
        outer.addLayout(card_row)
        outer.addStretch(1)

        root = QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        title = QLabel("G1 Controller - 연결 설정")
        title.setProperty("cls", "title")
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)
        root.addSpacing(10)

        # -- Network interface --
        if_box = QGroupBox("네트워크 인터페이스")
        if_layout = QHBoxLayout(if_box)

        self._if_combo = QComboBox()
        self._if_combo.setEditable(True)
        self._if_combo.setMinimumWidth(170)
        if_names = list(self._interfaces.keys())
        self._if_combo.addItems(if_names)

        saved_if = self._config.get("interface", "")
        if saved_if and saved_if in if_names:
            self._if_combo.setCurrentText(saved_if)
        elif if_names:
            self._if_combo.setCurrentIndex(0)

        self._if_combo.currentTextChanged.connect(self._update_ip_display)
        if_layout.addWidget(self._if_combo)

        self._ip_label = QLabel("")
        self._ip_label.setProperty("cls", "dim")
        if_layout.addWidget(self._ip_label)
        if_layout.addStretch(1)

        root.addWidget(if_box)
        self._update_ip_display()

        # -- ROS_DOMAIN_ID --
        domain_box = QGroupBox("ROS_DOMAIN_ID")
        domain_layout = QHBoxLayout(domain_box)

        current_domain = os.environ.get("ROS_DOMAIN_ID", "0")
        saved_domain = self._config.get("domain_id", current_domain)

        self._domain_spin = QSpinBox()
        self._domain_spin.setRange(0, 232)
        self._domain_spin.setValue(int(saved_domain))
        self._domain_spin.setFixedWidth(80)
        domain_layout.addWidget(self._domain_spin)

        info = QLabel(f"(현재 환경변수: {current_domain})")
        info.setProperty("cls", "dim")
        domain_layout.addWidget(info)
        domain_layout.addStretch(1)

        root.addWidget(domain_box)

        # -- Connect buttons --
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)

        self._connect_btn = QPushButton("연결")
        self._connect_btn.setProperty("cls", "accent")
        self._connect_btn.clicked.connect(self._do_connect)
        btn_row.addWidget(self._connect_btn)

        self._skip_btn = QPushButton("연결 건너뛰기")
        self._skip_btn.clicked.connect(self._do_skip)
        btn_row.addWidget(self._skip_btn)

        btn_row.addStretch(1)
        root.addSpacing(10)
        root.addLayout(btn_row)

    def _update_ip_display(self, *_):
        name = self._if_combo.currentText()
        ip = self._interfaces.get(name, "")
        self._ip_label.setText(f"IP: {ip}" if ip else "")

    def reset_connect_button(self):
        self._connect_btn.setEnabled(True)
        self._connect_btn.setText("연결")

    def _do_connect(self):
        interface = self._if_combo.currentText().strip()
        if not interface:
            QMessageBox.warning(self, "경고", "네트워크 인터페이스를 선택하세요.")
            return

        domain_id = self._domain_spin.value()
        _save_config({"interface": interface, "domain_id": domain_id})

        self._connect_btn.setEnabled(False)
        self._connect_btn.setText("연결 중...")
        QApplication.processEvents()

        try:
            if self._on_connect:
                self._on_connect(interface, domain_id)
        except Exception as e:
            QMessageBox.critical(self, "연결 실패", str(e))
            self.reset_connect_button()

    def _do_skip(self):
        if self._on_skip:
            self._on_skip()
