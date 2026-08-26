"""
Left navigation rail + robot status card (battery, temperature, joint heat map).
"""

from PyQt5.QtCore import Qt, QTimer, QPointF, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QButtonGroup, QGridLayout,
)

from ..g1_service import G1Service
from .qt_common import (
    BG_CARD, BORDER, FG, FG_DIM, FG_MUTED, ACCENT, GREEN, RED, YELLOW, Dot, Bar,
)

NAV_ITEMS = [
    ("🎮", "제어"),
    ("🦾", "관절 제어"),
    ("📊", "모니터링"),
    ("⚙", "설정"),
]

# Motor index driving each drawn joint dot.
_JOINT_DOTS = {
    "l_shoulder": 15, "r_shoulder": 22,
    "l_elbow": 18,    "r_elbow": 25,
    "l_wrist": 19,    "r_wrist": 26,
    "waist": 12,
    "l_hip": 0,       "r_hip": 6,
    "l_knee": 3,      "r_knee": 9,
    "l_ankle": 4,     "r_ankle": 10,
}

# Figure geometry in a 0..1 unit box (x right, y down).
_POINTS = {
    "head":       (0.50, 0.09),
    "neck":       (0.50, 0.19),
    "waist":      (0.50, 0.42),
    "l_shoulder": (0.30, 0.23), "r_shoulder": (0.70, 0.23),
    "l_elbow":    (0.22, 0.38), "r_elbow":    (0.78, 0.38),
    "l_wrist":    (0.19, 0.53), "r_wrist":    (0.81, 0.53),
    "l_hip":      (0.38, 0.50), "r_hip":      (0.62, 0.50),
    "l_knee":     (0.36, 0.70), "r_knee":     (0.64, 0.70),
    "l_ankle":    (0.35, 0.89), "r_ankle":    (0.65, 0.89),
}

_BONES = [
    ("neck", "waist"),
    ("l_shoulder", "r_shoulder"),
    ("neck", "l_shoulder"), ("neck", "r_shoulder"),
    ("l_shoulder", "l_elbow"), ("l_elbow", "l_wrist"),
    ("r_shoulder", "r_elbow"), ("r_elbow", "r_wrist"),
    ("waist", "l_hip"), ("waist", "r_hip"),
    ("l_hip", "l_knee"), ("l_knee", "l_ankle"),
    ("r_hip", "r_knee"), ("r_knee", "r_ankle"),
]

_TEMP_WARN = 60.0    # °C — dot turns amber
_TEMP_HOT = 75.0     # °C — dot turns red


class NavButton(QPushButton):
    def __init__(self, icon: str, text: str, parent=None):
        super().__init__(f"  {icon}   {text}", parent)
        self.setObjectName("navButton")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(46)


class NavSidebar(QWidget):
    """Vertical nav rail. Emits the index of the selected page."""

    pageChanged = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(200)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 16, 12, 12)
        root.setSpacing(6)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for i, (icon, text) in enumerate(NAV_ITEMS):
            btn = NavButton(icon, text)
            self._group.addButton(btn, i)
            root.addWidget(btn)
        self._group.button(0).setChecked(True)
        self._group.idClicked.connect(self.pageChanged.emit)

        root.addStretch(1)
        self.status_card = RobotStatusCard()
        root.addWidget(self.status_card)

    def setPage(self, index: int):
        btn = self._group.button(index)
        if btn:
            btn.setChecked(True)


class RobotFigure(QWidget):
    """Humanoid silhouette with per-joint temperature dots."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._temps = {}
        self.setMinimumSize(80, 150)

    def setTemperatures(self, temps: list):
        """temps: per-motor Celsius list (empty = unknown)."""
        if not temps:
            self._temps = {}
        else:
            self._temps = {
                name: temps[idx]
                for name, idx in _JOINT_DOTS.items()
                if idx < len(temps)
            }
        self.update()

    def _dot_color(self, name) -> QColor:
        t = self._temps.get(name)
        if t is None:
            return QColor(FG_DIM)
        if t >= _TEMP_HOT:
            return QColor(RED)
        if t >= _TEMP_WARN:
            return QColor(YELLOW)
        return QColor(ACCENT)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()

        def pt(name):
            x, y = _POINTS[name]
            return QPointF(x * w, y * h)

        # bones
        p.setPen(QPen(QColor("#334669"), 3, Qt.SolidLine, Qt.RoundCap))
        for a, b in _BONES:
            p.drawLine(pt(a), pt(b))

        # head
        p.setPen(QPen(QColor("#334669"), 2))
        p.setBrush(QColor("#2a3a58"))
        head = pt("head")
        p.drawEllipse(head, w * 0.10, w * 0.10)

        # joint dots
        p.setPen(Qt.NoPen)
        r = max(3.0, w * 0.055)
        for name in _JOINT_DOTS:
            color = self._dot_color(name)
            glow = QColor(color)
            glow.setAlpha(60)
            p.setBrush(glow)
            p.drawEllipse(pt(name), r * 1.9, r * 1.9)
            p.setBrush(color)
            p.drawEllipse(pt(name), r, r)


class RobotStatusCard(QFrame):
    """Connection state, battery, peak motor temperature, joint heat map."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("statusCard")
        self._svc = G1Service()
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(1000)
        self._refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        title = QLabel("로봇 상태")
        title.setObjectName("cardTitle")
        root.addWidget(title)

        conn_row = QHBoxLayout()
        conn_row.setSpacing(6)
        self._conn_dot = Dot(9, FG_DIM)
        conn_row.addWidget(self._conn_dot)
        self._conn_label = QLabel("미연결")
        self._conn_label.setStyleSheet(f"color: {FG_MUTED};")
        conn_row.addWidget(self._conn_label)
        conn_row.addStretch(1)
        root.addLayout(conn_row)

        body = QHBoxLayout()
        body.setSpacing(10)

        self._figure = RobotFigure()
        body.addWidget(self._figure, 1)

        gauges = QVBoxLayout()
        gauges.setSpacing(4)

        gauges.addWidget(self._gauge_caption("⚡", "배터리"))
        self._batt_value = QLabel("--")
        self._batt_value.setObjectName("gaugeValue")
        gauges.addWidget(self._batt_value)
        self._batt_bar = Bar(GREEN)
        gauges.addWidget(self._batt_bar)

        gauges.addSpacing(6)
        gauges.addWidget(self._gauge_caption("🌡", "최고 온도"))
        self._temp_value = QLabel("--")
        self._temp_value.setObjectName("gaugeValue")
        gauges.addWidget(self._temp_value)
        self._temp_bar = Bar(ACCENT)
        gauges.addWidget(self._temp_bar)

        gauges.addStretch(1)
        body.addLayout(gauges, 1)
        root.addLayout(body, 1)

        legend = QGridLayout()
        legend.setHorizontalSpacing(6)
        legend.setVerticalSpacing(2)
        for row, (color, text) in enumerate([
            (ACCENT, "관절 온도 (정상)"),
            (RED, "과열 주의"),
        ]):
            legend.addWidget(Dot(7, color), row, 0)
            lbl = QLabel(text)
            lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt;")
            legend.addWidget(lbl, row, 1)
        legend.setColumnStretch(1, 1)
        root.addLayout(legend)

    def _gauge_caption(self, icon: str, text: str) -> QLabel:
        lbl = QLabel(f"{icon} {text}")
        lbl.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt;")
        return lbl

    def _refresh(self):
        connected = self._svc.low_state is not None
        if connected:
            self._conn_dot.setColor(GREEN)
            self._conn_label.setText("연결됨")
            self._conn_label.setStyleSheet(f"color: {GREEN};")
        elif self._svc.connected:
            self._conn_dot.setColor(YELLOW)
            self._conn_label.setText("데이터 대기")
            self._conn_label.setStyleSheet(f"color: {YELLOW};")
        else:
            self._conn_dot.setColor(FG_DIM)
            self._conn_label.setText("미연결")
            self._conn_label.setStyleSheet(f"color: {FG_MUTED};")

        soc = self._svc.battery_soc()
        if soc is None:
            self._batt_value.setText("--")
            self._batt_bar.setRatio(0.0)
        else:
            self._batt_value.setText(f"{soc}%")
            self._batt_bar.setRatio(soc / 100.0)
            self._batt_bar.setColor(GREEN if soc > 30 else RED)

        temps = self._svc.motor_temperatures()
        self._figure.setTemperatures(temps)
        if temps:
            peak = max(temps)
            self._temp_value.setText(f"{peak:.0f}°C")
            self._temp_bar.setRatio(peak / 100.0)
            self._temp_bar.setColor(
                RED if peak >= _TEMP_HOT else
                YELLOW if peak >= _TEMP_WARN else ACCENT
            )
        else:
            self._temp_value.setText("--")
            self._temp_bar.setRatio(0.0)
