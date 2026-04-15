"""
G1 Service - unitree_sdk2py wrapper (singleton)
All SDK clients are initialized here and shared across GUI frames.
"""

import os
import subprocess
import time
import math
import threading
import numpy as np

from unitree_sdk2py.core.channel import (
    ChannelFactoryInitialize,
    ChannelPublisher,
    ChannelSubscriber,
)
from unitree_sdk2py.comm.motion_switcher.motion_switcher_client import MotionSwitcherClient
from unitree_sdk2py.g1.loco.g1_loco_client import LocoClient
from unitree_sdk2py.g1.arm.g1_arm_action_client import G1ArmActionClient, action_map
from unitree_sdk2py.g1.audio.g1_audio_client import AudioClient
from unitree_sdk2py.idl.default import unitree_hg_msg_dds__LowCmd_
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowCmd_, LowState_
from unitree_sdk2py.utils.crc import CRC
from unitree_sdk2py.utils.thread import RecurrentThread


G1_NUM_MOTOR = 29

KP = [
    60, 60, 60, 100, 40, 40,
    60, 60, 60, 100, 40, 40,
    60, 40, 40,
    40, 40, 40, 40, 40, 40, 40,
    40, 40, 40, 40, 40, 40, 40,
]

KD = [
    1, 1, 1, 2, 1, 1,
    1, 1, 1, 2, 1, 1,
    1, 1, 1,
    1, 1, 1, 1, 1, 1, 1,
    1, 1, 1, 1, 1, 1, 1,
]

JOINT_NAMES = [
    "LeftHipPitch", "LeftHipRoll", "LeftHipYaw",
    "LeftKnee", "LeftAnklePitch", "LeftAnkleRoll",
    "RightHipPitch", "RightHipRoll", "RightHipYaw",
    "RightKnee", "RightAnklePitch", "RightAnkleRoll",
    "WaistYaw", "WaistRoll", "WaistPitch",
    "LeftShoulderPitch", "LeftShoulderRoll", "LeftShoulderYaw",
    "LeftElbow", "LeftWristRoll", "LeftWristPitch", "LeftWristYaw",
    "RightShoulderPitch", "RightShoulderRoll", "RightShoulderYaw",
    "RightElbow", "RightWristRoll", "RightWristPitch", "RightWristYaw",
]

JOINT_GROUPS = {
    "왼다리": list(range(0, 6)),
    "오른다리": list(range(6, 12)),
    "허리": list(range(12, 15)),
    "왼팔": list(range(15, 22)),
    "오른팔": list(range(22, 29)),
}


class G1Service:
    """Singleton wrapper around all unitree_sdk2py clients."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True

        self.connected = False
        self.interface = ""
        self.domain_id = 0

        # SDK clients (initialized on connect)
        self.msc: MotionSwitcherClient | None = None
        self.loco: LocoClient | None = None
        self.arm: G1ArmActionClient | None = None
        self.audio: AudioClient | None = None

        # Low-level state
        self.low_state: LowState_ | None = None
        self._low_state_sub = None

        # Low-level command (joint control)
        self._low_cmd = None
        self._low_cmd_pub = None
        self._control_thread: RecurrentThread | None = None
        self._crc = CRC()
        self._joint_targets = None  # dict {joint_idx: (q_start, q_target, duration, start_time)}
        self._joint_hold = None     # list of 29 floats — positions to hold
        self._mode_machine = 0
        self._sin_motion = {}  # {joint_idx: (center_rad, amplitude_rad, frequency_hz, start_time)}
        self._lock = threading.Lock()

        # Command log callback
        self.on_log = None

    def _log(self, msg: str):
        if self.on_log:
            self.on_log(msg)

    # ── Connection ──────────────────────────────────────────────

    def connect(self, interface: str, domain_id: int = 0):
        os.environ["ROS_DOMAIN_ID"] = str(domain_id)
        self.interface = interface
        self.domain_id = domain_id

        ChannelFactoryInitialize(0, interface)

        self.msc = MotionSwitcherClient()
        self.msc.SetTimeout(5.0)
        self.msc.Init()

        self.loco = LocoClient()
        self.loco.SetTimeout(10.0)
        self.loco.Init()

        self.arm = G1ArmActionClient()
        self.arm.SetTimeout(10.0)
        self.arm.Init()

        self.audio = AudioClient()
        self.audio.SetTimeout(10.0)
        self.audio.Init()

        # Low-state subscriber
        self._low_state_sub = ChannelSubscriber("rt/lowstate", LowState_)
        self._low_state_sub.Init(self._low_state_handler, 10)

        self.connected = True
        self._log(f"Connected via {interface} (DOMAIN_ID={domain_id})")

    def _low_state_handler(self, msg: LowState_):
        self.low_state = msg

    # ── Mode ────────────────────────────────────────────────────

    def check_mode(self) -> str:
        if not self.msc:
            return ""
        code, result = self.msc.CheckMode()
        if code == 0 and result:
            return result.get("name", "")
        return ""

    def set_mode_ai(self):
        # Must stop joint control loop BEFORE switching to AI mode,
        # otherwise both the GUI loop and AI controller publish to rt/lowcmd
        # simultaneously, causing motor oscillation.
        self.stop_joint_control()
        if self.msc:
            code, _ = self.msc.SelectMode("ai")
            self._log(f"SelectMode('ai') -> code={code}")

    def set_mode_debug(self):
        if not self.msc:
            return
        code, result = self.msc.CheckMode()
        name = result.get("name", "") if result else ""
        while name:
            self.msc.ReleaseMode()
            code, result = self.msc.CheckMode()
            name = result.get("name", "") if result else ""
        self._log("ReleaseMode() -> debug mode")

    # ── Locomotion ──────────────────────────────────────────────

    def move(self, vx: float, vy: float, vz: float):
        if self.loco:
            self.loco.Move(vx, vy, vz)
            self._log(f"Move({vx:.2f}, {vy:.2f}, {vz:.2f})")

    def emergency_stop(self):
        """Emergency stop — works in any mode.
        1) Stop low-level joint control loop + sin motions
        2) Damp all motors
        """
        self.stop_joint_control()
        if self.loco:
            self.loco.Damp()
        self._log("E-STOP: Damp()")

    def damp(self):
        if self.loco:
            self.loco.Damp()
            self._log("Damp()")

    def zero_torque(self):
        if self.loco:
            self.loco.ZeroTorque()
            self._log("ZeroTorque()")

    def squat2standup(self):
        if self.loco:
            # self.loco.Damp()
            # time.sleep(0.5)
            self.loco.Squat2StandUp()
            self._log("Squat2StandUp()")

    def standup2squat(self):
        if self.loco:
            self.loco.StandUp2Squat()
            self._log("StandUp2Squat()")

    def high_stand(self):
        if self.loco:
            self.loco.HighStand()
            self._log("HighStand()")

    def low_stand(self):
        if self.loco:
            self.loco.LowStand()
            self._log("LowStand()")

    def lie2standup(self):
        if self.loco:
            self.loco.Damp()
            time.sleep(0.5)
            self.loco.Lie2StandUp()
            self._log("Lie2StandUp()")

    def wave_hand(self, turn=False):
        if self.loco:
            self.loco.WaveHand(turn)
            self._log(f"WaveHand(turn={turn})")

    def shake_hand(self):
        if self.loco:
            self.loco.ShakeHand()
            self._log("ShakeHand()")

    # ── Arm Actions ─────────────────────────────────────────────

    def arm_action(self, action_name: str, auto_release: bool = True):
        if not self.arm:
            return
        action = action_map.get(action_name)
        if action is None:
            self._log(f"Unknown arm action: {action_name}")
            return
        self.arm.ExecuteAction(action)
        self._log(f"ArmAction({action_name})")
        if auto_release and action_name != "release arm":
            time.sleep(2)
            release = action_map.get("release arm")
            if release:
                self.arm.ExecuteAction(release)
                self._log("ArmAction(release arm)")

    # ── Audio / LED ─────────────────────────────────────────────

    def get_volume(self) -> int:
        if self.audio:
            ret = self.audio.GetVolume()
            return ret if isinstance(ret, int) else 0
        return 0

    def set_volume(self, val: int):
        if self.audio:
            self.audio.SetVolume(val)
            self._log(f"SetVolume({val})")

    def tts(self, text: str):
        """gTTS 한국어 → PCM → PlayStream → G1 스피커"""
        if not self.audio:
            return
        self._log(f"TTS: {text[:30]}...")
        mp3_path = f'/tmp/g1_tts_{int(time.time()*10000)}.mp3'
        pcm_path = mp3_path.replace('.mp3', '.pcm')
        try:
            from gtts import gTTS as _gTTS
            tts = _gTTS(text=text, lang='ko')
            tts.save(mp3_path)

            subprocess.run(
                ['ffmpeg', '-y', '-i', mp3_path,
                 '-ar', '16000', '-ac', '1', '-f', 's16le', pcm_path],
                capture_output=True, check=True
            )

            with open(pcm_path, 'rb') as f:
                pcm_data = f.read()

            chunk_size = 96000  # 3초 분량 (16kHz * 2bytes * 3s)
            stream_id = str(int(time.time() * 1000))
            total_sec = len(pcm_data) / (16000 * 2)
            offset = 0
            while offset < len(pcm_data):
                chunk = pcm_data[offset:offset + chunk_size]
                self.audio.PlayStream('tts', stream_id, chunk)
                offset += chunk_size
                if offset < len(pcm_data):
                    time.sleep(1)

            time.sleep(total_sec + 0.5)
            self.audio.PlayStop('tts')
            self._log("TTS 재생 완료")
        except Exception as e:
            self._log(f"TTS 오류: {e}")
        finally:
            for p in (mp3_path, pcm_path):
                if os.path.exists(p):
                    os.unlink(p)

    def led_control(self, r: int, g: int, b: int):
        if self.audio:
            self.audio.LedControl(r, g, b)
            self._log(f"LED({r},{g},{b})")

    # ── Joint Control (low-level) ───────────────────────────────

    def start_joint_control(self):
        """Start the 500Hz low-level control loop. Must be in debug mode."""
        if self._control_thread is not None:
            return

        if self.low_state is None:
            self._log("Joint control: waiting for low_state...")
            for _ in range(50):
                if self.low_state is not None:
                    break
                time.sleep(0.1)
            if self.low_state is None:
                self._log("Joint control: no low_state received")
                return

        self._mode_machine = self.low_state.mode_machine
        self._joint_hold = [self.low_state.motor_state[i].q for i in range(G1_NUM_MOTOR)]
        self._joint_initial = list(self._joint_hold)  # snapshot of initial pose
        self._joint_targets = {}

        self._low_cmd = unitree_hg_msg_dds__LowCmd_()
        self._low_cmd_pub = ChannelPublisher("rt/lowcmd", LowCmd_)
        self._low_cmd_pub.Init()

        self._control_thread = RecurrentThread(
            interval=0.002, target=self._joint_control_loop, name="joint_ctrl"
        )
        self._control_thread.Start()
        self._log("Joint control started (500Hz)")

    def stop_joint_control(self):
        if self._control_thread is not None:
            self._control_thread.Wait(timeout=2.0)
            self._control_thread = None
            self._sin_motion.clear()
            self._log("Joint control stopped")

    def set_joint_target(self, joint_idx: int, target_deg: float, duration: float = 3.0):
        """Command a single joint to move to target_deg over duration seconds."""
        if self.low_state is None or self._joint_hold is None:
            return
        target_rad = math.radians(target_deg)
        current_rad = self.low_state.motor_state[joint_idx].q
        with self._lock:
            self._joint_targets[joint_idx] = (current_rad, target_rad, duration, time.time())
        self._log(f"Joint[{joint_idx}] {JOINT_NAMES[joint_idx]}: -> {target_deg:.1f} deg ({duration:.1f}s)")

    def set_all_joint_targets(self, targets: dict, duration: float = 3.0):
        """targets: {joint_idx: target_deg}"""
        for idx, deg in targets.items():
            self.set_joint_target(idx, deg, duration)

    def copy_current_to_hold(self):
        if self.low_state is None:
            return
        with self._lock:
            self._joint_hold = [self.low_state.motor_state[i].q for i in range(G1_NUM_MOTOR)]
            self._joint_targets.clear()

    def start_sin_motion(self, joint_idx: int, amplitude_deg: float, frequency_hz: float):
        """Start sinusoidal motion on a joint around its current hold position."""
        if self._joint_hold is None:
            return
        center_rad = self._joint_hold[joint_idx]
        amplitude_rad = math.radians(amplitude_deg)
        with self._lock:
            self._joint_targets.pop(joint_idx, None)
            self._sin_motion[joint_idx] = (center_rad, amplitude_rad, frequency_hz, time.time())
        self._log(f"Sin[{joint_idx}] {JOINT_NAMES[joint_idx]}: amp={amplitude_deg:.1f}° freq={frequency_hz:.2f}Hz")

    def stop_sin_motion(self, joint_idx: int):
        """Stop sinusoidal motion on a joint, holding at current position."""
        with self._lock:
            if joint_idx in self._sin_motion:
                center, amp, freq, t0 = self._sin_motion[joint_idx]
                now = time.time()
                self._joint_hold[joint_idx] = center + amp * math.sin(2 * math.pi * freq * (now - t0))
                del self._sin_motion[joint_idx]
                self._log(f"Sin[{joint_idx}] {JOINT_NAMES[joint_idx]}: stopped")

    def stop_all_sin_motion(self):
        """Stop all sinusoidal motions."""
        with self._lock:
            now = time.time()
            for idx, (center, amp, freq, t0) in self._sin_motion.items():
                self._joint_hold[idx] = center + amp * math.sin(2 * math.pi * freq * (now - t0))
            self._sin_motion.clear()
            self._log("All sin motions stopped")

    def _joint_control_loop(self):
        if self.low_state is None or self._low_cmd is None:
            return

        now = time.time()

        with self._lock:
            # Update hold positions for completed interpolations
            completed = []
            for idx, (q_start, q_target, dur, t0) in self._joint_targets.items():
                elapsed = now - t0
                if elapsed >= dur:
                    self._joint_hold[idx] = q_target
                    completed.append(idx)
            for idx in completed:
                del self._joint_targets[idx]

            for i in range(G1_NUM_MOTOR):
                self._low_cmd.mode_pr = 0
                self._low_cmd.mode_machine = self._mode_machine
                self._low_cmd.motor_cmd[i].mode = 1
                self._low_cmd.motor_cmd[i].tau = 0.0
                self._low_cmd.motor_cmd[i].dq = 0.0
                self._low_cmd.motor_cmd[i].kp = KP[i]
                self._low_cmd.motor_cmd[i].kd = KD[i]

                if i in self._sin_motion:
                    center, amp, freq, t0 = self._sin_motion[i]
                    self._low_cmd.motor_cmd[i].q = center + amp * math.sin(2 * math.pi * freq * (now - t0))
                elif i in self._joint_targets:
                    q_start, q_target, dur, t0 = self._joint_targets[i]
                    ratio = min((now - t0) / dur, 1.0)
                    self._low_cmd.motor_cmd[i].q = q_start + ratio * (q_target - q_start)
                else:
                    self._low_cmd.motor_cmd[i].q = self._joint_hold[i]

        self._low_cmd.crc = self._crc.Crc(self._low_cmd)
        self._low_cmd_pub.Write(self._low_cmd)
