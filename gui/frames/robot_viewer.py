"""
Robot Viewer — real-time MuJoCo offscreen rendering of G1 joint state.
"""

import json
import os
import queue
import threading

import numpy as np

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QApplication

from ..g1_service import G1Service
from .qt_common import Card, FloatSlider, FG_DIM, GREEN, RED, YELLOW, ORANGE

_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")
_DEFAULT_XML_PATH = "/home/wego/GMR/assets/unitree_g1/g1_mocap_29dof.xml"


def _load_xml_path() -> str:
    """MuJoCo model lives outside this repo; the path is machine-specific.

    Resolution order: config.json -> G1_MUJOCO_XML env var -> built-in default.
    """
    try:
        with open(_CONFIG_PATH) as f:
            cfg = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        cfg = {}
    return cfg.get("mujoco_xml_path") or os.environ.get("G1_MUJOCO_XML") or _DEFAULT_XML_PATH


_XML_PATH = _load_xml_path()
_RENDER_W = 640
_RENDER_H = 480
_FPS = 15
_G1_NUM_MOTOR = 29
_QPOS_OFFSET = 7   # qpos[0:7] = pelvis free joint; qpos[7:36] = 29 motors
_STAND_Z = 0.79    # default pelvis height (metres)


class _ViewCanvas(QLabel):
    """Image surface that reports drag (orbit) and wheel (zoom)."""

    pressed = pyqtSignal()
    orbit = pyqtSignal(int, int)   # dx, dy in pixels since press
    zoom = pyqtSignal(int)         # +1 / -1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setObjectName("videoSurface")
        self.setMinimumSize(240, 180)
        self._press = None

    def mousePressEvent(self, event):
        self._press = (event.x(), event.y())
        self.pressed.emit()

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        x0, y0 = self._press
        self.orbit.emit(event.x() - x0, event.y() - y0)

    def mouseReleaseEvent(self, _event):
        self._press = None

    def wheelEvent(self, event):
        self.zoom.emit(-1 if event.angleDelta().y() > 0 else 1)


class RobotViewer(Card):
    def __init__(self, parent=None, title="", show_controls=False):
        super().__init__(title, parent)
        self._show_controls = show_controls
        self._svc = G1Service()
        self._queue = queue.Queue(maxsize=2)
        self._running = False
        self._cam_azimuth = 180.0
        self._cam_elevation = -15.0
        self._cam_distance = 2.5
        self._orbit_base = None
        self._model = None

        self._build_ui()
        self._init_mujoco()

        if self._model is not None:
            self._running = True
            self._thread = threading.Thread(target=self._render_loop, daemon=True)
            self._thread.start()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll_frame)
        self._timer.start(1000 // _FPS)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.stop)

    # ── UI ───────────────────────────────────────────────────

    def _build_ui(self):
        # Camera sliders always exist (the orbit/zoom handlers drive them);
        # they are only shown when the panel asks for visible controls.
        specs = [
            ("방위각", "_az",   0.0,  360.0, 180.0, 1.0,  160),
            ("고도",   "_el",  -90.0,   0.0, -15.0, 1.0,  120),
            ("거리",   "_dist", 0.5,    5.0,   2.5, 0.1,  100),
        ]
        ctrl = QHBoxLayout()
        for label, attr, lo, hi, default, step, width in specs:
            caption = QLabel(f"{label}:")
            caption.setStyleSheet(f"color: {FG_DIM};")
            s = FloatSlider(lo, hi, default, step=step)
            s.setFixedWidth(width)
            s.floatValueChanged.connect(self._on_slider)
            setattr(self, attr, s)
            if self._show_controls:
                ctrl.addWidget(caption)
                ctrl.addWidget(s)
            else:
                caption.hide()
                s.hide()
        if self._show_controls:
            ctrl.addStretch(1)
            hint = QLabel("드래그:회전  스크롤:줌")
            hint.setStyleSheet(f"color: {FG_DIM};")
            ctrl.addWidget(hint)
            self.addLayout(ctrl)

        self._canvas = _ViewCanvas()
        self._canvas.pressed.connect(self._on_orbit_start)
        self._canvas.orbit.connect(self._on_orbit)
        self._canvas.zoom.connect(self._on_zoom)
        self.addWidget(self._canvas, 1)

        self._status = QLabel("초기화 중...")
        self._status.setWordWrap(True)
        self._status.setStyleSheet(f"color: {FG_DIM}; font-size: 8pt;")
        self.addWidget(self._status)

    def _init_mujoco(self):
        try:
            import os as _os
            _os.environ["MUJOCO_GL"] = "egl"
            import mujoco as mj
            self._mj = mj
            self._model = mj.MjModel.from_xml_path(_XML_PATH)
            self._data = mj.MjData(self._model)
            self._data.qpos[2] = _STAND_Z
            self._data.qpos[3] = 1.0          # quaternion w=1
            mj.mj_forward(self._model, self._data)
            self._set_status("MuJoCo 로드 완료", GREEN)
        except Exception as e:
            self._set_status(f"MuJoCo 로드 실패: {e}", RED)

    def _set_status(self, text, color):
        self._status.setText(text)
        self._status.setStyleSheet(f"color: {color};")

    # ── render thread ────────────────────────────────────────────────────────

    def _render_loop(self):
        import time
        import os as _os
        _os.environ["MUJOCO_GL"] = "egl"
        mj = self._mj
        # Create renderer in this thread so EGL context stays here
        renderer = mj.Renderer(self._model, height=_RENDER_H, width=_RENDER_W)
        cam = mj.MjvCamera()
        interval = 1.0 / _FPS

        while self._running:
            t0 = time.time()
            try:
                ls = self._svc.low_state
                preview = self._svc.preview_joints
                if ls is not None or preview is not None:
                    # joint angles — preview overrides live per joint
                    for i in range(_G1_NUM_MOTOR):
                        if preview is not None and i in preview:
                            self._data.qpos[_QPOS_OFFSET + i] = preview[i]
                        elif ls is not None:
                            self._data.qpos[_QPOS_OFFSET + i] = ls.motor_state[i].q
                    # IMU → pelvis quaternion
                    try:
                        from scipy.spatial.transform import Rotation as R
                        rpy = ls.imu_state.rpy
                        quat = R.from_euler("xyz", rpy).as_quat()  # [x,y,z,w]
                        self._data.qpos[3] = quat[3]   # w
                        self._data.qpos[4] = quat[0]   # x
                        self._data.qpos[5] = quat[1]   # y
                        self._data.qpos[6] = quat[2]   # z
                    except Exception:
                        pass
                    # Odometry → pelvis position
                    ss = self._svc.sport_state
                    if ss is not None:
                        self._data.qpos[0] = ss.position[0]   # x
                        self._data.qpos[1] = ss.position[1]   # y
                        self._data.qpos[2] = ss.position[2]   # z (body height)

                mj.mj_forward(self._model, self._data)

                cam.type = mj.mjtCamera.mjCAMERA_FREE
                cam.azimuth = self._cam_azimuth
                cam.elevation = self._cam_elevation
                cam.distance = self._cam_distance
                ss = self._svc.sport_state
                if ss is not None:
                    cam.lookat[:] = [ss.position[0], ss.position[1], 0.6]
                else:
                    cam.lookat[:] = [0.0, 0.0, 0.6]

                renderer.update_scene(self._data, camera=cam)
                img = renderer.render()          # (H, W, 3) uint8 RGB

                try:
                    self._queue.put_nowait(img.copy())
                except queue.Full:
                    pass

            except Exception:
                pass

            elapsed = time.time() - t0
            rem = interval - elapsed
            if rem > 0:
                time.sleep(rem)
        try:
            renderer.close()
        except Exception:
            pass   # EGL context may already be torn down at shutdown

    # ── Qt poll ──────────────────────────────────────────────────────────────

    def _poll_frame(self):
        if not self._running:
            return
        try:
            img = self._queue.get_nowait()
        except queue.Empty:
            return

        img = np.ascontiguousarray(img)
        h, w = img.shape[:2]
        qimg = QImage(img.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        pix = QPixmap.fromImage(qimg).scaled(
            self._canvas.size(), Qt.KeepAspectRatio, Qt.FastTransformation
        )
        self._canvas.setPixmap(pix)

        ls = self._svc.low_state
        ss = self._svc.sport_state
        preview = self._svc.preview_joints
        if preview is not None:
            self._set_status(
                f"[미리보기 {len(preview)}개 관절] — 실제 전송 전 확인 중", ORANGE)
        elif ls and ss is not None:
            pos = ss.position
            self._set_status(
                f"렌더링 중 ({_FPS}fps) — "
                f"x={pos[0]:.2f} y={pos[1]:.2f} z={pos[2]:.2f}m", GREEN)
        elif ls:
            self._set_status(f"렌더링 중 ({_FPS}fps) — 오돔 없음", YELLOW)
        else:
            self._set_status(f"렌더링 중 ({_FPS}fps) — 로봇 미연결", FG_DIM)

    # ── camera controls ──────────────────────────────────────────────────────

    def _on_slider(self, _v=None):
        self._cam_azimuth = self._az.floatValue()
        self._cam_elevation = self._el.floatValue()
        self._cam_distance = self._dist.floatValue()

    def _sync_sliders(self):
        """Push camera state to the sliders without re-entering _on_slider."""
        for slider, value in ((self._az, self._cam_azimuth),
                              (self._el, self._cam_elevation),
                              (self._dist, self._cam_distance)):
            blocked = slider.blockSignals(True)
            slider.setFloatValue(value)
            slider.blockSignals(blocked)

    def _on_orbit_start(self):
        self._orbit_base = (self._cam_azimuth, self._cam_elevation)

    def _on_orbit(self, dx, dy):
        # dx/dy are deltas from the press point; apply to the angles at press
        if self._orbit_base is None:
            self._orbit_base = (self._cam_azimuth, self._cam_elevation)
        az0, el0 = self._orbit_base
        self._cam_azimuth = (az0 + dx * 0.5) % 360
        self._cam_elevation = max(-90.0, min(0.0, el0 + dy * 0.3))
        self._sync_sliders()

    def _on_zoom(self, delta):
        self._cam_distance = max(0.5, min(5.0, self._cam_distance + delta * 0.2))
        self._sync_sliders()

    # ── teardown ─────────────────────────────────────────────────────────────

    def stop(self):
        """Stop rendering and let the render thread free its EGL context.

        The context belongs to that thread; if the process exits while the
        daemon thread is still alive, the renderer is finalised from another
        thread at interpreter shutdown and EGL aborts the process. So join.
        """
        if not self._running and getattr(self, "_thread", None) is None:
            return
        self._running = False
        self._timer.stop()
        thread = getattr(self, "_thread", None)
        if thread is not None:
            thread.join(timeout=2.0)
            self._thread = None

    def closeEvent(self, event):
        self.stop()
        super().closeEvent(event)
