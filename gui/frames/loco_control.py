"""
Locomotion Control - Circular virtual joystick + rotation slider.
"""

import math
import threading

from PyQt5.QtCore import Qt, QTimer, QPointF, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QRadialGradient
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QWidget

from ..g1_service import G1Service
from .qt_common import (
    Card, FloatSlider, ACCENT, BORDER, BORDER_SOFT, FG_MUTED, BG_INPUT,
)

_DOT_R = 9


class Joystick(QWidget):
    """Circular drag pad. Emits normalized (-1..1) x/y."""

    moved = pyqtSignal(float, float)
    released = pyqtSignal()

    def __init__(self, size=200, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self._size = size
        self._dx = 0.0
        self._dy = 0.0
        self._dragging = False

    @property
    def _radius(self):
        return self._size / 2 - _DOT_R - 2

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        mid = self._size / 2
        r = self._size / 2 - 2
        center = QPointF(mid, mid)

        # pad
        grad = QRadialGradient(center, r)
        grad.setColorAt(0.0, QColor("#16233c"))
        grad.setColorAt(1.0, QColor(BG_INPUT))
        p.setPen(QPen(QColor(BORDER), 1.5))
        p.setBrush(grad)
        p.drawEllipse(center, r, r)

        # inner guide ring
        p.setPen(QPen(QColor(BORDER_SOFT), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(center, r * 0.55, r * 0.55)

        # crosshair, clipped to the pad
        p.drawLine(QPointF(mid, mid - r), QPointF(mid, mid + r))
        p.drawLine(QPointF(mid - r, mid), QPointF(mid + r, mid))

        # knob
        cx = mid + self._dx * self._radius
        cy = mid + self._dy * self._radius
        knob = QPointF(cx, cy)
        halo = QColor(ACCENT)
        halo.setAlpha(50)
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(knob, _DOT_R * 2.0, _DOT_R * 2.0)
        p.setBrush(QColor(ACCENT))
        p.drawEllipse(knob, _DOT_R, _DOT_R)

    def mousePressEvent(self, event):
        self._dragging = True
        self._update_pos(event.x(), event.y())

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._update_pos(event.x(), event.y())

    def mouseReleaseEvent(self, _event):
        self._dragging = False
        self._dx = 0.0
        self._dy = 0.0
        self.update()
        self.released.emit()

    def _update_pos(self, x, y):
        mid = self._size / 2
        dx = (x - mid) / self._radius
        dy = (y - mid) / self._radius
        # clamp inside the circle, not the bounding square
        mag = math.hypot(dx, dy)
        if mag > 1.0:
            dx /= mag
            dy /= mag
        self._dx, self._dy = dx, dy
        self.update()
        self.moved.emit(dx, dy)


class LocoControl(Card):
    # A dragged joystick fires a mouse-move event per pixel (~65/s measured).
    # Sending one Move() RPC per event floods the loco client, so the latest
    # vector is cached and pushed at a fixed rate instead.
    _SEND_HZ = 20

    def __init__(self, parent=None):
        super().__init__("조이스틱 (드래그)", parent)
        self._svc = G1Service()
        self._vx = self._vy = self._vz = 0.0   # components, composed on send
        self._sent = None                      # last vector actually sent
        self._build_ui()

        self._send_timer = QTimer(self)
        self._send_timer.timeout.connect(self._flush)
        self._send_timer.start(1000 // self._SEND_HZ)

    def _build_ui(self):
        joy_row = QHBoxLayout()
        joy_row.addStretch(1)
        self._joy = Joystick()
        self._joy.moved.connect(self._joy_moved)
        self._joy.released.connect(self._joy_released)
        joy_row.addWidget(self._joy)
        joy_row.addStretch(1)
        self.addLayout(joy_row, 1)

        rot_row = QHBoxLayout()
        rot_row.setSpacing(10)
        caption = QLabel("회전 (vz)")
        caption.setStyleSheet(f"color: {FG_MUTED};")
        rot_row.addWidget(caption)

        self._vz_slider = FloatSlider(-1.0, 1.0, 0.0, step=0.01)
        self._vz_slider.floatValueChanged.connect(self._vz_changed)
        self._vz_slider.sliderReleased.connect(self._vz_release)
        rot_row.addWidget(self._vz_slider, 1)

        self._vz_label = QLabel("0.00")
        self._vz_label.setFixedWidth(44)
        self._vz_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        rot_row.addWidget(self._vz_label)
        self.addLayout(rot_row)

    # ── command rate limiting ────────────────────────────────

    def _flush(self):
        """Send the pending vector, at most once per timer tick."""
        cmd = (self._vx, self._vy, self._vz)
        if cmd == self._sent:
            return
        self._sent = cmd
        threading.Thread(target=self._svc.move, args=cmd, daemon=True).start()

    # ── joystick (translation) ───────────────────────────────

    def _joy_moved(self, dx, dy):
        self._vx = -dy * 0.5   # forward: up on the pad
        self._vy = -dx * 0.3   # left: left on the pad

    def _joy_released(self):
        self._vx = self._vy = 0.0
        self._flush()          # stop commands skip the rate limit

    # ── rotation slider ──────────────────────────────────────

    def _vz_changed(self, raw):
        """Track the slider while it is being dragged; _flush sends at 20Hz."""
        self._vz = raw * 0.5
        self._vz_label.setText(f"{self._vz:.2f}")

    def _vz_release(self):
        # Spring back to centre so the robot does not keep turning.
        self._vz_slider.setFloatValue(0.0)
        self._vz = 0.0
        self._vz_label.setText("0.00")
        self._flush()
