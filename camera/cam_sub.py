"""
ROS2 카메라 토픽 Subscriber 래퍼
PC에서 import하여 사용

사용법:
    from cam_sub import CameraSubscriber

    cam = CameraSubscriber()        # ROS2 노드 시작 + 토픽 구독
    color, depth, info = cam.get()  # numpy array 반환 (blocking)
    cam.shutdown()

color_frame: np.ndarray (480, 640, 3) bgr8
depth_frame: np.ndarray (480, 640) uint16 (mm 단위)
camera_info: dict {"fx", "fy", "cx", "cy", "width", "height"}
"""

import threading
import numpy as np

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, CameraInfo


class _CamNode(Node):
    def __init__(self):
        super().__init__("camera_sub")

        self.color_img = None
        self.depth_img = None
        self.cam_info = None
        self.lock = threading.Lock()

        self.create_subscription(Image, "/camera/color_frame", self._color_cb, 10)
        self.create_subscription(Image, "/camera/depth_frame", self._depth_cb, 10)
        self.create_subscription(CameraInfo, "/camera/camera_info", self._info_cb, 10)

        self.get_logger().info("Subscribed to /camera/color_frame, /camera/depth_frame, /camera/camera_info")

    def _color_cb(self, msg: Image):
        arr = np.frombuffer(msg.data, dtype=np.uint8).reshape(msg.height, msg.width, 3)
        with self.lock:
            self.color_img = arr

    def _depth_cb(self, msg: Image):
        arr = np.frombuffer(msg.data, dtype=np.uint16).reshape(msg.height, msg.width)
        with self.lock:
            self.depth_img = arr

    def _info_cb(self, msg: CameraInfo):
        with self.lock:
            self.cam_info = {
                "fx": msg.k[0],
                "fy": msg.k[4],
                "cx": msg.k[2],
                "cy": msg.k[5],
                "width": msg.width,
                "height": msg.height,
            }


class CameraSubscriber:
    """ROS2 카메라 토픽을 구독하여 color/depth 프레임을 numpy로 제공"""

    def __init__(self):
        if not rclpy.ok():
            rclpy.init()

        self.node = _CamNode()
        self._spin_thread = threading.Thread(target=self._spin, daemon=True)
        self._spin_thread.start()

    def _spin(self):
        rclpy.spin(self.node)

    def get(self, timeout=5.0):
        """
        최신 color, depth, camera_info를 반환.
        데이터가 아직 없으면 timeout까지 대기.
        Returns: (color_img, depth_img, cam_info) or (None, None, None)
        """
        import time
        t0 = time.time()
        while time.time() - t0 < timeout:
            with self.node.lock:
                if self.node.color_img is not None and self.node.depth_img is not None:
                    return (
                        self.node.color_img.copy(),
                        self.node.depth_img.copy(),
                        self.node.cam_info,
                    )
            time.sleep(0.01)
        return None, None, None

    def get_color(self):
        with self.node.lock:
            return self.node.color_img.copy() if self.node.color_img is not None else None

    def get_depth(self):
        with self.node.lock:
            return self.node.depth_img.copy() if self.node.depth_img is not None else None

    def get_camera_info(self):
        with self.node.lock:
            return self.node.cam_info

    def shutdown(self):
        self.node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


# 단독 실행 시 수신 테스트
if __name__ == "__main__":
    import cv2
    import time

    cam = CameraSubscriber()
    print("토픽 수신 대기중...")

    try:
        while True:
            color, depth, info = cam.get(timeout=2.0)
            if color is None:
                print("No frames yet...")
                continue

            # depth 시각화 (0~3m → 0~255)
            depth_vis = np.clip(depth / 3000.0 * 255, 0, 255).astype(np.uint8)
            depth_color = cv2.applyColorMap(depth_vis, cv2.COLORMAP_JET)

            cv2.imshow("Color", color)
            cv2.imshow("Depth", depth_color)

            if info:
                print(f"  {info['width']}x{info['height']}  fx={info['fx']:.1f}  fy={info['fy']:.1f}", end="\r")

            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    except KeyboardInterrupt:
        pass
    finally:
        cam.shutdown()
        cv2.destroyAllWindows()
