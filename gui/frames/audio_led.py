"""
Audio / LED Control Panel - Volume, TTS, LED color.
"""

import threading

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QSlider, QPushButton, QLineEdit,
    QColorDialog,
)

from ..g1_service import G1Service
from .qt_common import Card, LedIndicator, FG_MUTED


class AudioLedPanel(Card):
    def __init__(self, parent=None):
        super().__init__("오디오 / LED", parent)
        self._svc = G1Service()
        self._led_color = (0, 0, 0)
        self._build_ui()

    def _build_ui(self):
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        # -- Volume --
        grid.addWidget(self._caption("🔊", "볼륨"), 0, 0)
        self._vol_slider = QSlider(Qt.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(50)
        self._vol_slider.valueChanged.connect(
            lambda v: self._vol_label.setText(str(v))
        )
        grid.addWidget(self._vol_slider, 0, 1)
        self._vol_label = QLabel("50")
        self._vol_label.setFixedWidth(30)
        self._vol_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        grid.addWidget(self._vol_label, 0, 2)
        vol_apply = QPushButton("적용")
        vol_apply.clicked.connect(self._set_volume)
        grid.addWidget(vol_apply, 0, 3)

        # -- TTS --
        grid.addWidget(self._caption("💬", "TTS"), 1, 0)
        self._tts_entry = QLineEdit()
        self._tts_entry.setPlaceholderText("텍스트 입력...")
        self._tts_entry.returnPressed.connect(self._do_tts)
        grid.addWidget(self._tts_entry, 1, 1, 1, 2)
        tts_btn = QPushButton("발화")
        tts_btn.clicked.connect(self._do_tts)
        grid.addWidget(tts_btn, 1, 3)

        # -- LED --
        grid.addWidget(self._caption("💡", "LED 색상"), 2, 0)
        led_row = QHBoxLayout()
        led_row.setSpacing(8)
        self._led_preview = LedIndicator(26, "#000000")
        led_row.addWidget(self._led_preview)
        pick_btn = QPushButton("색상 선택")
        pick_btn.clicked.connect(self._pick_color)
        led_row.addWidget(pick_btn)
        led_row.addStretch(1)
        grid.addLayout(led_row, 2, 1, 1, 2)
        led_apply = QPushButton("적용")
        led_apply.clicked.connect(self._set_led)
        grid.addWidget(led_apply, 2, 3)

        grid.setColumnStretch(1, 1)
        self.addLayout(grid)

    def _caption(self, icon: str, text: str) -> QLabel:
        lbl = QLabel(f"{icon}  {text}")
        lbl.setStyleSheet(f"color: {FG_MUTED};")
        return lbl

    def _set_volume(self):
        val = self._vol_slider.value()
        threading.Thread(target=self._svc.set_volume, args=(val,), daemon=True).start()

    def _do_tts(self):
        text = self._tts_entry.text().strip()
        if text:
            threading.Thread(target=self._svc.tts, args=(text,), daemon=True).start()

    def _pick_color(self):
        color = QColorDialog.getColor(parent=self, title="LED 색상 선택")
        if color.isValid():
            self._led_color = (color.red(), color.green(), color.blue())
            self._led_preview.setColor(color)

    def _set_led(self):
        r, g, b = self._led_color
        threading.Thread(target=self._svc.led_control, args=(r, g, b), daemon=True).start()
