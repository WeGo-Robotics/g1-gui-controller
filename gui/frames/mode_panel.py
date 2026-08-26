"""
Mode Panel - AI / Debug mode switching and status display.
"""

import threading

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPushButton, QMessageBox

from ..g1_service import G1Service
from .. import logutil
from .qt_common import Card, Dot, FG, FG_DIM, FG_MUTED, ACCENT, GREEN, YELLOW


class ModePanel(Card):
    _taskDone = pyqtSignal(object)   # emits the button to re-enable

    def __init__(self, parent=None):
        super().__init__("모드 제어", parent)
        self._svc = G1Service()
        self._build_ui()

        self._taskDone.connect(self._on_task_done)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll_mode)
        self._timer.start(1000)
        self._poll_mode()

    def _build_ui(self):
        self._mode_label = QLabel("현재 모드: ---")
        self._mode_label.setStyleSheet(f"color: {FG_MUTED};")
        self.addWidget(self._mode_label)

        led_row = QHBoxLayout()
        led_row.setSpacing(6)
        caption = QLabel("LED:")
        caption.setStyleSheet(f"color: {FG_MUTED};")
        led_row.addWidget(caption)
        self._led = Dot(10, FG_DIM)
        led_row.addWidget(self._led)
        led_row.addStretch(1)
        self.addLayout(led_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        self._zero_btn = QPushButton("Zero Torque")
        self._zero_btn.clicked.connect(self._set_zero)
        btn_row.addWidget(self._zero_btn)

        self._damp_btn = QPushButton("댐핑")
        self._damp_btn.clicked.connect(self._set_damp)
        btn_row.addWidget(self._damp_btn)

        self._ready_btn = QPushButton("레디")
        self._ready_btn.clicked.connect(self._set_ready)
        btn_row.addWidget(self._ready_btn)

        self._walk_btn = QPushButton("보행 제어")
        self._walk_btn.clicked.connect(self._set_walk)
        btn_row.addWidget(self._walk_btn)

        self._debug_btn = QPushButton("디버그 모드")
        self._debug_btn.setProperty("cls", "accent")
        self._debug_btn.clicked.connect(self._set_debug)
        btn_row.addWidget(self._debug_btn)

        self.addLayout(btn_row)

    # ── background task helper ───────────────────────────────

    def _run_bg(self, btn, func):
        logutil.log("ui", f"mode button '{btn.text()}' -> {func.__name__}")
        btn.setEnabled(False)

        def worker():
            try:
                logutil.guard("mode", func)
            finally:
                self._taskDone.emit(btn)

        threading.Thread(target=worker, daemon=True).start()

    def _on_task_done(self, btn):
        QTimer.singleShot(500, lambda: btn.setEnabled(True))

    # ── actions ──────────────────────────────────────────────

    def _set_ready(self):
        self._run_bg(self._ready_btn, self._svc.set_mode_normal)

    def _set_walk(self):
        self._run_bg(self._walk_btn, self._svc.set_mode_walk)

    def _set_zero(self):
        self._run_bg(self._zero_btn, self._zero_torque_from_any_mode)

    def _set_damp(self):
        self._run_bg(self._damp_btn, self._damp_from_any_mode)

    # Both commands go through the loco client, which only responds in AI
    # mode — leave debug mode first when the robot is in it.
    def _zero_torque_from_any_mode(self):
        self._svc.ensure_ai_mode()
        self._svc.zero_torque()

    def _damp_from_any_mode(self):
        self._svc.ensure_ai_mode()
        self._svc.damp()

    def _set_debug(self):
        ok = QMessageBox.question(
            self, "디버그 모드 전환",
            "디버그 모드에서는 로봇이 균형을 잡지 못합니다.\n"
            "크레인이 체결되어 있는지 확인하세요.\n\n전환하시겠습니까?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ok != QMessageBox.Yes:
            return
        self._run_bg(self._debug_btn, self._svc.set_mode_debug)

    # ── poll ─────────────────────────────────────────────────

    def _poll_mode(self):
        try:
            mode = self._svc.check_mode()
        except Exception:
            return
        if mode:
            self._mode_label.setText(f"현재 모드: {mode}")
            self._led.setColor(ACCENT if mode == "ai" else FG_DIM)
        else:
            self._mode_label.setText("현재 모드: 디버그")
            self._led.setColor(GREEN)
