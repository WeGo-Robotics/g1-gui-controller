"""
Joint Control Panel - Real-time joint monitoring + individual joint control.
Debug mode only. Uses rt/lowstate (read) and rt/lowcmd (write).
"""

import math
import threading

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QComboBox, QTabWidget, QWidget, QMessageBox, QScrollArea,
)

from ..g1_service import G1Service, JOINT_NAMES, JOINT_GROUPS, G1_NUM_MOTOR
from .. import logutil
from .qt_common import Card, FloatSlider, FG_DIM, FG_MUTED

# Per-joint slider range (degrees). Keeps it safe.
_JOINT_RANGE = {
    # legs
    0: (-60, 120), 1: (-45, 45), 2: (-45, 45),   # L hip p/r/y
    3: (0, 150),                                    # L knee
    4: (-45, 45), 5: (-30, 30),                     # L ankle
    6: (-60, 120), 7: (-45, 45), 8: (-45, 45),   # R hip p/r/y
    9: (0, 150),                                    # R knee
    10: (-45, 45), 11: (-30, 30),                   # R ankle
    # waist
    12: (-90, 90), 13: (-30, 30), 14: (-30, 30),
    # arms
    15: (-180, 90), 16: (-30, 180), 17: (-90, 90), 18: (0, 150), 19: (-90, 90), 20: (-90, 90), 21: (-90, 90),
    22: (-90, 180), 23: (-180, 30), 24: (-90, 90), 25: (0, 150), 26: (-90, 90), 27: (-90, 90), 28: (-90, 90),
}
_DEFAULT_RANGE = (-90, 90)

_MONO = QFont("Monospace", 9)


class JointControlPanel(Card):
    _controlStarted = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__("관절 제어 (디버그 모드 전용)", parent)
        self._svc = G1Service()
        self._joint_widgets = {}   # {idx: {q_lbl, slider, val_lbl, go_btn}}
        self._control_active = False
        self._widgets_enabled = None
        self._build_ui()

        self._controlStarted.connect(self._on_control_started)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll_state)
        self._timer.start(200)
        self._poll_state()

    # ── UI ───────────────────────────────────────────────────

    def _build_ui(self):
        root = self.body()

        # ── toolbar (two rows: it does not fit on one at this width) ──
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self._ctrl_btn = QPushButton("▶  제어 시작")
        self._ctrl_btn.setMinimumWidth(130)
        self._ctrl_btn.clicked.connect(self._toggle_control)
        toolbar.addWidget(self._ctrl_btn)

        dur_caption = QLabel("이동 시간:")
        dur_caption.setStyleSheet(f"color: {FG_MUTED};")
        toolbar.addWidget(dur_caption)

        self._duration = FloatSlider(0.5, 10.0, 3.0, step=0.1)
        self._duration.setMinimumWidth(90)
        self._duration.floatValueChanged.connect(
            lambda v: self._dur_lbl.setText(f"{v:.1f} s")
        )
        toolbar.addWidget(self._duration, 1)

        self._dur_lbl = QLabel("3.0 s")
        self._dur_lbl.setFixedWidth(48)
        self._dur_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        toolbar.addWidget(self._dur_lbl)

        root.addLayout(toolbar)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        for text, slot in (("초기 위치", self._zero_all),
                           ("전체 적용", self._apply_all),
                           ("현재값 복사", self._copy_current)):
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            actions.addWidget(btn)
        actions.addStretch(1)
        root.addLayout(actions)

        # ── usage hint ───────────────────────────────────────
        hint = QLabel(
            "사용법:  ① 제어 탭에서 '디버그 모드' 전환  →  ② '제어 시작'  →  "
            "③ 슬라이더로 관절 조작  →  [Go] 또는 '전체 적용'"
        )
        hint.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt;")
        hint.setWordWrap(True)
        root.addWidget(hint)

        # ── sin motion bar ───────────────────────────────────
        sin_box = QGroupBox("진자 운동")
        sin_grid = QGridLayout(sin_box)
        sin_grid.setContentsMargins(8, 6, 8, 6)
        sin_grid.setHorizontalSpacing(8)
        sin_grid.setVerticalSpacing(6)

        joint_caption = QLabel("관절:")
        joint_caption.setStyleSheet(f"color: {FG_MUTED};")
        sin_grid.addWidget(joint_caption, 0, 0)

        self._sin_joint = QComboBox()
        self._sin_joint.addItems(
            [f"{i}: {JOINT_NAMES[i]}" for i in range(G1_NUM_MOTOR)]
        )
        sin_grid.addWidget(self._sin_joint, 0, 1, 1, 5)

        amp_caption = QLabel("진폭(°):")
        amp_caption.setStyleSheet(f"color: {FG_MUTED};")
        sin_grid.addWidget(amp_caption, 1, 0)

        self._sin_amp = FloatSlider(1, 45, 10.0, step=1.0)
        self._sin_amp.setMinimumWidth(70)
        self._sin_amp.floatValueChanged.connect(
            lambda v: self._sin_amp_lbl.setText(f"{v:.0f}°")
        )
        sin_grid.addWidget(self._sin_amp, 1, 1)

        self._sin_amp_lbl = QLabel("10°")
        self._sin_amp_lbl.setFixedWidth(36)
        self._sin_amp_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        sin_grid.addWidget(self._sin_amp_lbl, 1, 2)

        freq_caption = QLabel("Hz:")
        freq_caption.setStyleSheet(f"color: {FG_MUTED};")
        sin_grid.addWidget(freq_caption, 1, 3)

        self._sin_freq = FloatSlider(0.1, 3.0, 0.5, step=0.1)
        self._sin_freq.setMinimumWidth(70)
        self._sin_freq.floatValueChanged.connect(
            lambda v: self._sin_freq_lbl.setText(f"{v:.1f}")
        )
        sin_grid.addWidget(self._sin_freq, 1, 4)

        self._sin_freq_lbl = QLabel("0.5")
        self._sin_freq_lbl.setFixedWidth(30)
        self._sin_freq_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        sin_grid.addWidget(self._sin_freq_lbl, 1, 5)

        sin_btns = QHBoxLayout()
        sin_btns.setSpacing(6)
        for text, slot in (("시작", self._start_sin),
                           ("정지", self._stop_sin),
                           ("전체 정지", self._stop_all_sin)):
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            sin_btns.addWidget(btn)
        sin_btns.addStretch(1)
        sin_grid.addLayout(sin_btns, 2, 0, 1, 6)

        sin_grid.setColumnStretch(1, 1)
        sin_grid.setColumnStretch(4, 1)

        root.addWidget(sin_box)

        # ── body-part tab notebook ───────────────────────────
        self._group_tabs = QTabWidget()
        group_order = [
            ("왼팔",     JOINT_GROUPS["왼팔"]),
            ("오른팔",   JOINT_GROUPS["오른팔"]),
            ("허리",     JOINT_GROUPS["허리"]),
            ("왼다리",   JOINT_GROUPS["왼다리"]),
            ("오른다리", JOINT_GROUPS["오른다리"]),
        ]
        for tab_name, indices in group_order:
            self._group_tabs.addTab(self._build_group(indices), f"  {tab_name}  ")
        root.addWidget(self._group_tabs, 1)

    def _build_group(self, indices) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)

        # header row
        hdr = QHBoxLayout()
        for text, w, align in [
            ("관절명",       150, Qt.AlignLeft),
            ("현재(°)",       70, Qt.AlignRight),
            ("목표 슬라이더", 150, Qt.AlignCenter),
            ("목표(°)",       70, Qt.AlignRight),
            ("",              50, Qt.AlignLeft),
        ]:
            lbl = QLabel(text)
            lbl.setFixedWidth(w)
            lbl.setAlignment(align | Qt.AlignVCenter)
            lbl.setStyleSheet("font-size: 8pt; font-weight: bold;")
            hdr.addWidget(lbl)
        hdr.addStretch(1)
        layout.addLayout(hdr)

        for idx in indices:
            lo, hi = _JOINT_RANGE.get(idx, _DEFAULT_RANGE)
            row = QHBoxLayout()

            name_lbl = QLabel(JOINT_NAMES[idx])
            name_lbl.setFixedWidth(150)
            row.addWidget(name_lbl)

            q_lbl = QLabel("---")
            q_lbl.setFixedWidth(70)
            q_lbl.setFont(_MONO)
            q_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(q_lbl)

            slider = FloatSlider(lo, hi, 0.0, step=0.5)
            slider.setFixedWidth(150)
            row.addWidget(slider)

            val_lbl = QLabel("+0.0°")
            val_lbl.setFixedWidth(70)
            val_lbl.setFont(_MONO)
            val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(val_lbl)

            slider.floatValueChanged.connect(
                lambda v, i=idx, l=val_lbl: self._on_target_changed(i, v, l)
            )

            go_btn = QPushButton("Go")
            go_btn.setFixedWidth(50)
            go_btn.clicked.connect(lambda _c, i=idx: self._move_single(i))
            row.addWidget(go_btn)

            row.addStretch(1)
            layout.addLayout(row)

            self._joint_widgets[idx] = {
                "q_lbl": q_lbl,
                "slider": slider,
                "val_lbl": val_lbl,
                "go_btn": go_btn,
            }

        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        scroll.setFrameShape(QScrollArea.NoFrame)
        return scroll

    def _on_target_changed(self, idx, deg, val_lbl):
        val_lbl.setText(f"{deg:+.1f}°")
        if self._svc.preview_joints is None:
            self._svc.preview_joints = {}
        self._svc.preview_joints[idx] = math.radians(deg)

    # ── poll ─────────────────────────────────────────────────

    def _poll_state(self):
        ls = self._svc.low_state
        if ls is not None:
            for idx, w in self._joint_widgets.items():
                deg = math.degrees(ls.motor_state[idx].q)
                w["q_lbl"].setText(f"{deg:+.1f}°")

        # The loop may still be running after an E-STOP, but as a pure damper —
        # that is not position control, so show it as stopped.
        if self._control_active and (self._svc._control_thread is None
                                     or self._svc._damping):
            self._control_active = False
            self._svc.preview_joints = None
            self._ctrl_btn.setText("▶  제어 시작")

        if self._widgets_enabled != self._control_active:
            self._widgets_enabled = self._control_active
            for w in self._joint_widgets.values():
                w["slider"].setEnabled(self._control_active)
                w["go_btn"].setEnabled(self._control_active)

    # ── control toggle ───────────────────────────────────────

    def _toggle_control(self):
        if not self._control_active:
            mode = self._svc.check_mode()
            if mode:
                QMessageBox.warning(
                    self, "모드 확인",
                    f"현재 '{mode}' 모드입니다.\n"
                    "관절 제어는 디버그 모드에서만 가능합니다.\n"
                    "제어 탭 → '디버그 모드' 버튼을 먼저 누르세요.",
                )
                return
            ok = QMessageBox.question(
                self, "관절 제어 시작",
                "저수준 관절 제어를 시작합니다.\n"
                "⚠ 크레인/안전장치가 체결되어 있는지 확인하세요.\n\n계속할까요?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ok != QMessageBox.Yes:
                return
            self._ctrl_btn.setEnabled(False)
            self._ctrl_btn.setText("시작 중...")
            threading.Thread(target=self._do_start_control, daemon=True).start()
        else:
            logutil.log("ui", "joint control: stop requested")
            self._svc.stop_joint_control()
            self._svc.preview_joints = None
            self._control_active = False
            self._ctrl_btn.setText("▶  제어 시작")

    def _do_start_control(self):
        logutil.log("ui", "joint control: start requested")
        logutil.guard("joint", self._svc.start_joint_control)
        self._controlStarted.emit(self._svc._control_thread is not None)

    def _on_control_started(self, success):
        self._ctrl_btn.setEnabled(True)
        if success:
            self._control_active = True
            self._ctrl_btn.setText("■  제어 중지")
            self._fill_initial_targets()
        else:
            self._ctrl_btn.setText("▶  제어 시작")

    def _fill_initial_targets(self):
        initial = getattr(self._svc, "_joint_initial", None)
        if initial is None:
            return
        for idx, w in self._joint_widgets.items():
            deg = math.degrees(initial[idx])
            lo, hi = _JOINT_RANGE.get(idx, _DEFAULT_RANGE)
            w["slider"].setFloatValue(max(lo, min(hi, deg)))

    # ── actions ──────────────────────────────────────────────

    def _target_deg(self, idx) -> float:
        return self._joint_widgets[idx]["slider"].floatValue()

    def _move_single(self, joint_idx):
        self._svc.set_joint_target(joint_idx, self._target_deg(joint_idx),
                                   self._duration.floatValue())
        preview = self._svc.preview_joints
        if preview and joint_idx in preview:
            del preview[joint_idx]
        if preview is not None and len(preview) == 0:
            self._svc.preview_joints = None

    def _apply_all(self):
        if not self._control_active:
            QMessageBox.information(self, "알림", "먼저 '제어 시작'을 누르세요.")
            return
        duration = self._duration.floatValue()
        targets = {i: self._target_deg(i) for i in self._joint_widgets}
        self._svc.set_all_joint_targets(targets, duration)
        self._svc.preview_joints = None

    def _copy_current(self):
        ls = self._svc.low_state
        if ls is None:
            return
        for idx, w in self._joint_widgets.items():
            deg = math.degrees(ls.motor_state[idx].q)
            lo, hi = _JOINT_RANGE.get(idx, _DEFAULT_RANGE)
            w["slider"].setFloatValue(max(lo, min(hi, deg)))

    def _zero_all(self):
        if not self._control_active:
            QMessageBox.information(self, "알림", "먼저 '제어 시작'을 누르세요.")
            return
        initial = getattr(self._svc, "_joint_initial", None)
        if initial is None:
            return
        ok = QMessageBox.question(
            self, "초기 위치",
            "모든 관절을 초기 위치로 이동합니다.\n계속할까요?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ok != QMessageBox.Yes:
            return
        duration = self._duration.floatValue()
        targets = {}
        for i in range(G1_NUM_MOTOR):
            deg = math.degrees(initial[i])
            lo, hi = _JOINT_RANGE.get(i, _DEFAULT_RANGE)
            deg = max(lo, min(hi, deg))
            targets[i] = deg
            if i in self._joint_widgets:
                self._joint_widgets[i]["slider"].setFloatValue(deg)
        self._svc.set_all_joint_targets(targets, duration)

    # ── sin motion ───────────────────────────────────────────

    def _get_sin_idx(self) -> int:
        text = self._sin_joint.currentText()
        return int(text.split(":")[0]) if text else 0

    def _start_sin(self):
        if not self._control_active:
            QMessageBox.information(self, "알림", "먼저 '제어 시작'을 누르세요.")
            return
        self._svc.start_sin_motion(self._get_sin_idx(),
                                   self._sin_amp.floatValue(),
                                   self._sin_freq.floatValue())

    def _stop_sin(self):
        self._svc.stop_sin_motion(self._get_sin_idx())

    def _stop_all_sin(self):
        self._svc.stop_all_sin_motion()
