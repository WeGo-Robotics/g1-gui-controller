#!/usr/bin/env python3
"""
G1 Controller GUI - Main entry point (PyQt5).
Usage: python3 -m g1.gui.main
   or: python3 src/g1/gui/main.py
"""

import sys
import os

# Allow running as script or module
if __name__ == "__main__":
    _here = os.path.dirname(os.path.abspath(__file__))
    _src = os.path.join(_here, "..")
    if _src not in sys.path:
        sys.path.insert(0, os.path.abspath(_src))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QMessageBox,
)

from gui import logutil
from gui.g1_service import G1Service
from gui.frames.connection import ConnectionFrame
from gui.frames.sidebar import NavSidebar
from gui.frames.topbar import TopBar
from gui.frames.statusbar import StatusBar
from gui.frames.mode_panel import ModePanel
from gui.frames.loco_control import LocoControl
from gui.frames.arm_actions import ArmActionsPanel
from gui.frames.audio_led import AudioLedPanel
from gui.frames.sensor_monitor import ImuPanel, CameraPanel
from gui.frames.joint_control import JointControlPanel
from gui.frames.robot_viewer import RobotViewer
from gui.frames.command_log import CommandLog
from gui.frames.telemetry import TelemetryPanel
from gui.frames.monitoring import MotorTable
from gui.frames.settings import CameraSettings, SessionInfo
from gui.frames.qt_common import (
    BG, BG_SIDEBAR, BG_CARD, BG_INPUT, BORDER, BORDER_SOFT,
    FG, FG_DIM, FG_MUTED, ACCENT, ACCENT_HOVER, ACCENT_SOFT,
)

STYLESHEET = f"""
QWidget {{
    background-color: {BG};
    color: {FG};
    font-family: "Noto Sans CJK KR", "Noto Sans KR", "DejaVu Sans", sans-serif;
    font-size: 10pt;
}}

QFrame#card, QFrame#statusCard {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#card > QWidget, QFrame#statusCard > QWidget {{
    background-color: transparent;
}}
QLabel#cardTitle {{
    font-size: 12pt;
    font-weight: bold;
    color: {FG};
}}
QLabel#telemetryValue, QLabel#gaugeValue {{
    font-size: 11pt;
    font-weight: bold;
    color: {FG};
}}
QLabel#videoSurface {{
    background-color: #060a14;
    border: 1px solid {BORDER_SOFT};
    border-radius: 8px;
}}

QWidget#sidebar {{ background-color: {BG_SIDEBAR}; }}
QWidget#topBar   {{ background-color: {BG_SIDEBAR}; }}
QWidget#statusBar {{
    background-color: {BG_SIDEBAR};
    border-top: 1px solid {BORDER_SOFT};
}}
QLabel#appTitle {{ font-size: 17pt; font-weight: bold; color: {FG}; }}

QPushButton#navButton {{
    background-color: transparent;
    color: {FG_MUTED};
    border: none;
    border-radius: 8px;
    padding: 0 10px;
    text-align: left;
    font-size: 10.5pt;
}}
QPushButton#navButton:hover   {{ background-color: {BORDER_SOFT}; color: {FG}; }}
QPushButton#navButton:checked {{
    background-color: {ACCENT_SOFT};
    color: {FG};
    font-weight: bold;
}}

QPushButton {{
    background-color: {BG_INPUT};
    color: {FG};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 12px;
}}
QPushButton:hover    {{ background-color: {BORDER_SOFT}; border-color: {ACCENT}; }}
QPushButton:pressed  {{ background-color: {ACCENT_SOFT}; }}
QPushButton:disabled {{ color: {FG_DIM}; border-color: {BORDER_SOFT}; }}
QPushButton#actionButton {{ text-align: left; }}
QPushButton[cls="accent"] {{
    background-color: {ACCENT};
    border-color: {ACCENT};
    color: #ffffff;
    font-weight: bold;
}}
QPushButton[cls="accent"]:hover {{ background-color: {ACCENT_HOVER}; }}

QLineEdit, QSpinBox, QComboBox, QTextEdit {{
    background-color: {BG_INPUT};
    color: {FG};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 5px 8px;
    selection-background-color: {ACCENT};
    selection-color: #ffffff;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{
    background-color: {BG_CARD};
    color: {FG};
    border: 1px solid {BORDER};
    selection-background-color: {ACCENT};
    selection-color: #ffffff;
}}

QGroupBox {{
    background-color: {BG_INPUT};
    border: 1px solid {BORDER_SOFT};
    border-radius: 8px;
    margin-top: 12px;
    padding: 8px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 4px;
    color: {FG_MUTED};
}}

QTabWidget::pane {{
    border: 1px solid {BORDER_SOFT};
    border-radius: 8px;
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {FG_MUTED};
    padding: 6px 14px;
    margin-right: 4px;
    border-radius: 6px;
}}
QTabBar::tab:selected {{ background: {ACCENT_SOFT}; color: {FG}; font-weight: bold; }}

QSlider::groove:horizontal {{
    height: 4px;
    background: {BG_INPUT};
    border: 1px solid {BORDER_SOFT};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: #ffffff;
    width: 13px;
    margin: -6px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:disabled {{ background: {FG_DIM}; }}
QSlider::sub-page:horizontal:disabled {{ background: {BORDER}; }}

QTableWidget {{
    background-color: {BG_INPUT};
    alternate-background-color: #101a2c;
    border: 1px solid {BORDER_SOFT};
    border-radius: 8px;
    gridline-color: transparent;
}}
QHeaderView::section {{
    background-color: {BG_CARD};
    color: {FG_MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 6px;
}}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{
    background: {BORDER};
    border-radius: 5px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{ background: {ACCENT_SOFT}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{
    background: {BORDER};
    border-radius: 5px;
    min-width: 24px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QLabel[cls="dim"]   {{ color: {FG_DIM}; }}
QLabel[cls="title"] {{ font-size: 16pt; font-weight: bold; }}

QMessageBox {{ background-color: {BG_CARD}; }}
"""


class G1App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("G1 Controller")
        self.resize(1500, 920)
        self.setMinimumSize(1200, 760)

        self._svc = G1Service()
        self._show_connection()

    # ── screens ──────────────────────────────────────────────

    def _set_central(self, widget: QWidget):
        old = self.takeCentralWidget()
        if old is not None:
            old.deleteLater()
        self.setCentralWidget(widget)

    def _show_connection(self):
        """Show the connection/setup screen."""
        self._conn_frame = ConnectionFrame(
            on_connect=self._on_connect, on_skip=self._show_main,
        )
        self._set_central(self._conn_frame)

    def _on_connect(self, interface: str, domain_id: int):
        """Called from ConnectionFrame after user clicks connect."""
        try:
            self._svc.connect(interface, domain_id)
        except Exception as e:
            QMessageBox.critical(self, "연결 실패", str(e))
            self._conn_frame.reset_connect_button()
            return
        self._show_main()

    # ── main shell ───────────────────────────────────────────

    def _show_main(self):
        central = QWidget()
        shell = QHBoxLayout(central)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        sidebar = NavSidebar()
        shell.addWidget(sidebar)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        right_layout.addWidget(TopBar())

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_control_page())
        self._pages.addWidget(self._build_joint_page())
        self._pages.addWidget(self._build_monitoring_page())
        self._pages.addWidget(self._build_settings_page())
        right_layout.addWidget(self._pages, 1)

        right_layout.addWidget(StatusBar())
        shell.addWidget(right, 1)

        sidebar.pageChanged.connect(self._pages.setCurrentIndex)
        self._set_central(central)

    def _page(self) -> tuple:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(14)
        return page, layout

    def _column(self, layout, stretch=1) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(14)
        layout.addLayout(col, stretch)
        return col

    def _build_control_page(self) -> QWidget:
        page, layout = self._page()

        left = self._column(layout, 4)
        left.addWidget(ModePanel())
        left.addWidget(ArmActionsPanel())
        left.addWidget(AudioLedPanel())
        left.addStretch(1)

        center = self._column(layout, 3)
        center.addWidget(LocoControl())
        center.addWidget(ImuPanel())
        center.addWidget(CameraPanel(), 1)

        right = self._column(layout, 4)
        right.addWidget(CommandLog(), 1)
        right.addWidget(TelemetryPanel())
        right.addWidget(RobotViewer(), 2)

        return page

    def _build_joint_page(self) -> QWidget:
        page, layout = self._page()
        layout.addWidget(JointControlPanel(), 3)
        layout.addWidget(
            RobotViewer(title="로봇 뷰어 (실시간)", show_controls=True), 2)
        return page

    def _build_monitoring_page(self) -> QWidget:
        page, layout = self._page()

        left = self._column(layout, 3)
        left.addWidget(MotorTable(), 1)

        right = self._column(layout, 2)
        right.addWidget(TelemetryPanel())
        right.addWidget(ImuPanel())
        right.addStretch(1)

        return page

    def _build_settings_page(self) -> QWidget:
        page, layout = self._page()

        left = self._column(layout, 1)
        left.addWidget(CameraSettings())
        left.addStretch(1)

        right = self._column(layout, 1)
        session = SessionInfo()
        session.reconnectRequested.connect(self._show_connection)
        right.addWidget(session)
        right.addStretch(1)

        return page

    # ── teardown ─────────────────────────────────────────────

    def closeEvent(self, event):
        # Child widgets get no closeEvent of their own, so stop the viewers
        # here - each holds an EGL context that must be freed on its own
        # render thread before the interpreter shuts down.
        for viewer in self.findChildren(RobotViewer):
            try:
                viewer.stop()
            except Exception:
                pass
        try:
            self._svc.stop_joint_control()
        except Exception:
            pass
        super().closeEvent(event)


def main():
    # opencv-python ships its own Qt5 plugins and points
    # QT_QPA_PLATFORM_PLUGIN_PATH at them on import, which clashes with the
    # system PyQt5 build. Drop it so Qt finds its own platform plugins.
    os.environ.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)

    logutil.init()
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)

    win = G1App()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
