"""
Sensor Monitor - IMU display + Camera viewer (ROS2 topic).
"""

import math
import tkinter as tk
from tkinter import ttk

from ..g1_service import G1Service

# Try to import camera subscriber (ROS2)
_cam_available = False
try:
    import cv2
    import numpy as np
    from PIL import Image, ImageTk
    _cam_available = True
except ImportError:
    pass

_ros_available = False
try:
    import rclpy
    _ros_available = True
except ImportError:
    pass


class SensorMonitor(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text="센서 모니터링", padding=10)
        self._svc = G1Service()
        self._cam_sub = None
        self._build_ui()
        self._poll_imu()
        if _cam_available and _ros_available:
            self._init_camera()
            self._poll_camera()
        else:
            self._cam_status.config(text="카메라: 라이브러리 없음 (cv2/rclpy/PIL)")

    def _build_ui(self):
        # -- IMU --
        imu_frame = ttk.LabelFrame(self, text="IMU", padding=5)
        imu_frame.pack(fill="x", pady=(0, 10))

        self._imu_labels = {}
        for i, name in enumerate(["Roll", "Pitch", "Yaw"]):
            ttk.Label(imu_frame, text=f"{name}:").grid(row=0, column=i * 2, padx=(5, 2))
            lbl = ttk.Label(imu_frame, text="---", width=8, anchor="e")
            lbl.grid(row=0, column=i * 2 + 1, padx=(0, 10))
            self._imu_labels[name] = lbl

        # -- Camera --
        cam_frame = ttk.LabelFrame(self, text="카메라", padding=5)
        cam_frame.pack(fill="both", expand=True)

        self._cam_status = ttk.Label(cam_frame, text="카메라 토픽 대기중...", foreground="gray")
        self._cam_status.pack()

        self._cam_canvas = tk.Canvas(cam_frame, width=640, height=480, bg="#1e1e2e", highlightthickness=0)
        self._cam_canvas.pack(pady=5)
        self._cam_image = None  # prevent GC

    def _poll_imu(self):
        ls = self._svc.low_state
        if ls is not None:
            rpy = ls.imu_state.rpy
            for i, name in enumerate(["Roll", "Pitch", "Yaw"]):
                deg = math.degrees(rpy[i])
                self._imu_labels[name].config(text=f"{deg:+.1f}\u00b0")
        self.after(200, self._poll_imu)

    def _init_camera(self):
        import sys, os
        # Add scripts path for cam_sub import
        scripts_path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts")
        scripts_path = os.path.abspath(scripts_path)
        if scripts_path not in sys.path:
            sys.path.insert(0, scripts_path)
        try:
            from cam_sub import CameraSubscriber
            self._cam_sub = CameraSubscriber()
        except Exception as e:
            self._cam_status.config(text=f"카메라 초기화 실패: {e}")

    def _poll_camera(self):
        if self._cam_sub is None:
            self.after(1000, self._poll_camera)
            return

        color = self._cam_sub.get_color()
        if color is not None:
            self._cam_status.config(text="카메라: 수신 중", foreground="green")
            rgb = cv2.cvtColor(color, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            self._cam_image = ImageTk.PhotoImage(img)
            self._cam_canvas.delete("all")
            self._cam_canvas.create_image(320, 240, image=self._cam_image)
        else:
            self._cam_status.config(text="카메라 토픽 없음", foreground="red")

        self.after(33, self._poll_camera)  # ~30fps
