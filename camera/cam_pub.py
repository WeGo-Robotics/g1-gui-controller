"""
RealSense D435i → ROS2 토픽 Publisher
로봇(192.168.123.164)에서 실행

토픽:
  /camera/color_frame   (sensor_msgs/Image, bgr8, 640x480, 30Hz)
  /camera/depth_frame   (sensor_msgs/Image, 16UC1, 640x480, 30Hz)
  /camera/camera_info   (sensor_msgs/CameraInfo)

사용법 (로봇에서):
  python3 cam_pub.py
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, CameraInfo
import pyrealsense2 as rs
import numpy as np


class RealSensePub(Node):
    def __init__(self):
        super().__init__("realsense_pub")

        # Publishers
        self.color_pub = self.create_publisher(Image, "/camera/color_frame", 10)
        self.depth_pub = self.create_publisher(Image, "/camera/depth_frame", 10)
        self.info_pub = self.create_publisher(CameraInfo, "/camera/camera_info", 10)

        # RealSense
        self.pipeline = rs.pipeline()
        cfg = rs.config()
        cfg.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
        cfg.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
        self.profile = self.pipeline.start(cfg)
        self.align = rs.align(rs.stream.color)

        # Intrinsics → CameraInfo
        color_stream = self.profile.get_stream(rs.stream.color).as_video_stream_profile()
        intr = color_stream.get_intrinsics()
        self.camera_info_msg = CameraInfo()
        self.camera_info_msg.width = intr.width
        self.camera_info_msg.height = intr.height
        self.camera_info_msg.k = [
            intr.fx, 0.0, intr.ppx,
            0.0, intr.fy, intr.ppy,
            0.0, 0.0, 1.0,
        ]
        self.camera_info_msg.d = list(intr.coeffs)
        self.camera_info_msg.distortion_model = "plumb_bob"

        self.get_logger().info(f"RealSense started: {intr.width}x{intr.height} fx={intr.fx:.1f} fy={intr.fy:.1f}")

        # 30Hz timer
        self.timer = self.create_timer(1.0 / 30.0, self.publish_frames)

    def publish_frames(self):
        frames = self.pipeline.wait_for_frames()
        aligned = self.align.process(frames)
        color_frame = aligned.get_color_frame()
        depth_frame = aligned.get_depth_frame()

        if not color_frame or not depth_frame:
            return

        now = self.get_clock().now().to_msg()

        # Color → sensor_msgs/Image (bgr8)
        color_data = np.asanyarray(color_frame.get_data())
        color_msg = Image()
        color_msg.header.stamp = now
        color_msg.header.frame_id = "camera_color"
        color_msg.height = color_data.shape[0]
        color_msg.width = color_data.shape[1]
        color_msg.encoding = "bgr8"
        color_msg.step = color_data.shape[1] * 3
        color_msg.data = color_data.tobytes()
        self.color_pub.publish(color_msg)

        # Depth → sensor_msgs/Image (16UC1, mm 단위)
        depth_data = np.asanyarray(depth_frame.get_data())
        depth_msg = Image()
        depth_msg.header.stamp = now
        depth_msg.header.frame_id = "camera_depth"
        depth_msg.height = depth_data.shape[0]
        depth_msg.width = depth_data.shape[1]
        depth_msg.encoding = "16UC1"
        depth_msg.step = depth_data.shape[1] * 2
        depth_msg.data = depth_data.tobytes()
        self.depth_pub.publish(depth_msg)

        # CameraInfo
        self.camera_info_msg.header.stamp = now
        self.info_pub.publish(self.camera_info_msg)

    def destroy_node(self):
        self.pipeline.stop()
        super().destroy_node()


def main():
    rclpy.init()
    node = RealSensePub()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
