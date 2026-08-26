"""
Shared PyQt5 helpers: palette, card frame, float slider, indicators.
"""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QSlider, QWidget, QFrame, QVBoxLayout, QLabel

# ── Color palette ────────────────────────────────────────────
BG = "#0a0e1a"          # window background
BG_SIDEBAR = "#0d1220"  # nav rail
BG_CARD = "#111a2e"     # card surface
BG_INPUT = "#0d1526"    # inputs / sunken areas
BORDER = "#1e2d4a"      # card + input border
BORDER_SOFT = "#16233c"

FG = "#e2e8f0"
FG_DIM = "#64748b"
FG_MUTED = "#94a3b8"

ACCENT = "#2d7ff9"
ACCENT_HOVER = "#4a92fa"
ACCENT_SOFT = "#1b3a63"

GREEN = "#22c55e"
RED = "#ef4444"
YELLOW = "#eab308"
ORANGE = "#f59e0b"


class Card(QFrame):
    """Titled surface used for every panel in the main layout."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 14, 16, 14)
        self._layout.setSpacing(10)

        self.title_label = None
        if title:
            self.title_label = QLabel(title)
            self.title_label.setObjectName("cardTitle")
            self._layout.addWidget(self.title_label)

    def body(self) -> QVBoxLayout:
        return self._layout

    def addWidget(self, w, stretch=0):
        self._layout.addWidget(w, stretch)

    def addLayout(self, l, stretch=0):
        self._layout.addLayout(l, stretch)


class FloatSlider(QSlider):
    """QSlider with a float value range (QSlider itself is int-only)."""

    floatValueChanged = pyqtSignal(float)

    def __init__(self, minimum, maximum, value=0.0, step=0.01,
                 orientation=Qt.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self._fmin = float(minimum)
        self._fmax = float(maximum)
        self._fstep = float(step)
        self.setMinimum(0)
        self.setMaximum(int(round((self._fmax - self._fmin) / self._fstep)))
        self.setFloatValue(value)
        self.valueChanged.connect(
            lambda _i: self.floatValueChanged.emit(self.floatValue())
        )

    def floatValue(self) -> float:
        return self._fmin + self.value() * self._fstep

    def setFloatValue(self, v: float):
        v = max(self._fmin, min(self._fmax, float(v)))
        self.setValue(int(round((v - self._fmin) / self._fstep)))


class Dot(QWidget):
    """Small round status indicator."""

    def __init__(self, size=10, color=FG_DIM, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def setColor(self, color):
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(self.rect())


class LedIndicator(QWidget):
    """Square color swatch (LED colour preview)."""

    def __init__(self, size=20, color="#000000", parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def setColor(self, color):
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(BORDER))
        p.setBrush(self._color)
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 3, 3)


class Bar(QWidget):
    """Thin horizontal progress/level bar."""

    def __init__(self, color=GREEN, height=5, parent=None):
        super().__init__(parent)
        self._ratio = 0.0
        self._color = QColor(color)
        self.setFixedHeight(height)
        self.setMinimumWidth(60)

    def setRatio(self, ratio: float):
        self._ratio = max(0.0, min(1.0, float(ratio)))
        self.update()

    def setColor(self, color):
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = self.rect()
        radius = r.height() / 2
        p.setBrush(QColor(BG_INPUT))
        p.drawRoundedRect(r, radius, radius)
        if self._ratio > 0:
            fill = r.adjusted(0, 0, -int(r.width() * (1 - self._ratio)), 0)
            p.setBrush(self._color)
            p.drawRoundedRect(fill, radius, radius)
