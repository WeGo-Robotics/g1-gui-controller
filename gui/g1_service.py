"""
G1 Service - unitree_sdk2py wrapper (singleton)
All SDK clients are initialized here and shared across GUI frames.
"""

import json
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
from unitree_sdk2py.idl.default import unitree_hg_msg_dds__LowCmd_, unitree_go_msg_dds__SportModeState_
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowCmd_, LowState_, BmsState_, IMUState_
from unitree_sdk2py.idl.unitree_go.msg.dds_ import SportModeState_
from unitree_sdk2py.utils.crc import CRC
from unitree_sdk2py.utils.thread import RecurrentThread

from . import logutil


G1_NUM_MOTOR = 29

# G1 carries a second IMU besides the one embedded in rt/lowstate. It is not
# referenced anywhere in unitree_sdk2py, so the topic is subscribed by name and
# is overridable via config.json ("secondary_imu_topic").
SECONDARY_IMU_TOPIC = "rt/secondary_imu"

# Joint damping gain used by the low-level E-STOP (kp=0, kd=DAMP_KD).
# Matches the kd the official g1_userctrl_dds_example.cpp uses for damping.
DAMP_KD = 2.0

# APIs the C++ LocoClient exposes but unitree_sdk2py never registers.
# See unitree_sdk2/include/unitree/robot/g1/loco/g1_loco_api.hpp
ROBOT_API_ID_LOCO_GET_FSM_ID = 7001
ROBOT_API_ID_LOCO_SWITCH_TO_USER_CTRL = 7110
ROBOT_API_ID_LOCO_SWITCH_TO_INTERNAL_CTRL = 7111

# InternalFsmMode values accepted by SwitchToInternalCtrl.
INTERNAL_FSM_LAST = 0
INTERNAL_FSM_PASSIVE = 1
INTERNAL_FSM_WALKRUN = 2

# Topic the official user-control example publishes on (not rt/lowcmd).
USER_LOWCMD_TOPIC = "rt/user_lowcmd"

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

        # Sport/odom state (position x,y,z + velocity)
        self.sport_state: SportModeState_ | None = None
        self._sport_state_sub = None

        # Secondary IMU (separate topic; stays None when nothing publishes it)
        self.imu_secondary: IMUState_ | None = None
        self.imu_secondary_topic = SECONDARY_IMU_TOPIC
        self._imu_secondary_sub = None

        # Battery (may stay None — not every G1 publishes rt/bmsstate)
        self.bms_state: BmsState_ | None = None
        self._bms_state_sub = None

        # Cumulative travelled distance (metres), from odometry
        self.travel_distance = 0.0
        self._last_position = None

        # Low-level control loop rate (Hz), 0 when the loop is not running
        self.loop_hz = 0.0
        self._loop_ticks = 0
        self._loop_t0 = 0.0

        # Preview pose for joint viewer (dict {joint_idx: radians}, None = live)
        self.preview_joints: dict | None = None

        # Low-level command (joint control)
        self._low_cmd = None
        self._low_cmd_pub = None
        self._control_thread: RecurrentThread | None = None
        self._crc = CRC()
        self._joint_targets = None  # dict {joint_idx: (q_start, q_target, duration, start_time)}
        self._joint_hold = None     # list of 29 floats — positions to hold
        self._mode_machine = 0
        self._sin_motion = {}  # {joint_idx: (center_rad, amplitude_rad, frequency_hz, start_time)}
        self._damping = False   # True = loop streams pure damping (E-STOP)
        self._damp_kd = DAMP_KD
        self.last_mode = ""     # last value seen by check_mode(), for E-STOP
        self._last_move_log = 0.0
        self._lock = threading.Lock()

        # Command log callback
        self.on_log = None

    def _timed(self, label: str, func, *args, **kwargs):
        """Call an SDK RPC and log how long it took."""
        t0 = time.time()
        try:
            return func(*args, **kwargs)
        finally:
            logutil.log("rpc", f"{label} took {(time.time() - t0) * 1000:.0f} ms")

    def _log(self, msg: str):
        logutil.log("service", msg)
        if self.on_log:
            self.on_log(msg)

    # Joints sampled in the log while damping (index, short name).
    _DIAG_JOINTS = [(3, "LKnee"), (15, "LShldPitch"), (18, "LElbow")]

    def diag_motors(self) -> str:
        """Per-joint q / dq / tau_est / motor mode, to see if the robot reacts.

        While damping the commanded torque is -kd*dq, so a motionless joint
        produces none: move the joint by hand and tau_est should follow.
        """
        ls = self.low_state
        if ls is None:
            return "no low_state"
        parts = []
        for idx, name in self._DIAG_JOINTS:
            ms = ls.motor_state[idx]
            parts.append(
                f"{name}[q={math.degrees(ms.q):+6.1f} "
                f"dq={math.degrees(ms.dq):+7.1f} "
                f"tau={ms.tau_est:+6.2f} mode={ms.mode}]"
            )
        return " ".join(parts)

    def diag_snapshot(self) -> str:
        """One-line state dump for the log."""
        ls = self.low_state
        return (
            f"connected={self.connected} mode='{self.last_mode}' "
            f"low_state={'yes' if ls is not None else 'NO'} "
            f"mode_machine={getattr(ls, 'mode_machine', None)} "
            f"loop={'run' if self._control_thread is not None else 'stop'} "
            f"damping={self._damping} loop_hz={self.loop_hz:.0f} "
            f"pub={'yes' if self._low_cmd_pub is not None else 'no'} "
            f"loco={'yes' if self.loco is not None else 'no'}"
        )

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
        # unitree_sdk2py's Init() does not register these, so calling them
        # would fail with RPC_ERR_CLIENT_API_NOT_REG.
        self.loco._RegistApi(ROBOT_API_ID_LOCO_SWITCH_TO_USER_CTRL, 0)
        self.loco._RegistApi(ROBOT_API_ID_LOCO_SWITCH_TO_INTERNAL_CTRL, 0)

        self.arm = G1ArmActionClient()
        self.arm.SetTimeout(10.0)
        self.arm.Init()

        self.audio = AudioClient()
        self.audio.SetTimeout(10.0)
        self.audio.Init()

        # Low-state subscriber
        self._low_state_sub = ChannelSubscriber("rt/lowstate", LowState_)
        self._low_state_sub.Init(self._low_state_handler, 10)

        self._sport_state_sub = ChannelSubscriber("rt/lf/sportmodestate", SportModeState_)
        self._sport_state_sub.Init(self._sport_state_handler, 10)

        try:
            self._imu_secondary_sub = ChannelSubscriber(
                self.imu_secondary_topic, IMUState_)
            self._imu_secondary_sub.Init(self._imu_secondary_handler, 10)
        except Exception as e:
            self._log(f"Secondary IMU subscribe failed: {e}")

        try:
            self._bms_state_sub = ChannelSubscriber("rt/bmsstate", BmsState_)
            self._bms_state_sub.Init(self._bms_state_handler, 10)
        except Exception as e:
            self._log(f"BMS subscribe failed: {e}")

        self.connected = True
        self._log(f"Connected via {interface} (DOMAIN_ID={domain_id})")

    def _low_state_handler(self, msg: LowState_):
        self.low_state = msg

    def _sport_state_handler(self, msg: SportModeState_):
        self.sport_state = msg
        pos = (msg.position[0], msg.position[1])
        if self._last_position is not None:
            dx = pos[0] - self._last_position[0]
            dy = pos[1] - self._last_position[1]
            step = math.hypot(dx, dy)
            # Ignore odometry jumps (re-localisation) and sensor jitter.
            if 0.001 < step < 0.5:
                self.travel_distance += step
        self._last_position = pos

    def _imu_secondary_handler(self, msg: IMUState_):
        self.imu_secondary = msg

    def _bms_state_handler(self, msg: BmsState_):
        self.bms_state = msg

    # ── Derived telemetry ───────────────────────────────────────

    def battery_soc(self):
        """Battery percentage, or None when no BMS data is published."""
        if self.bms_state is None:
            return None
        return int(self.bms_state.soc)

    def motor_temperatures(self) -> list:
        """Per-motor temperature in Celsius (empty when disconnected)."""
        ls = self.low_state
        if ls is None:
            return []
        temps = []
        for i in range(G1_NUM_MOTOR):
            t = ls.motor_state[i].temperature
            # hg MotorState_ carries two sensors per motor
            temps.append(max(t) if hasattr(t, "__len__") else t)
        return temps

    # ── Mode ────────────────────────────────────────────────────

    def check_mode(self) -> str:
        if not self.msc:
            self.last_mode = ""
            return ""
        code, result = self.msc.CheckMode()
        name = result.get("name", "") if (code == 0 and result) else ""
        # Cached so the E-STOP can branch without paying for an RPC.
        self.last_mode = name
        return name

    def set_mode_ai(self):
        # Must stop joint control loop BEFORE switching to AI mode,
        # otherwise both the GUI loop and AI controller publish to rt/lowcmd
        # simultaneously, causing motor oscillation.
        self.stop_joint_control()
        if self.msc:
            code, _ = self.msc.SelectMode("ai")
            self._log(f"SelectMode('ai') -> code={code}")


    # ── User-control mode (7110/7111, missing from unitree_sdk2py) ──
    #
    # Not wired into the UI yet. Unlike ReleaseMode(), these keep the sport
    # service alive, so Damp() and switch_to_internal_ctrl() stay available as
    # an emergency stop while the GUI drives the joints.

    def get_fsm_id(self):
        """Current locomotion FSM id, or None if the call fails."""
        if not self.loco:
            return None
        code, data = self.loco._Call(ROBOT_API_ID_LOCO_GET_FSM_ID, "")
        if code != 0:
            self._log(f"GetFsmId failed code={code}")
            return None
        try:
            return int(json.loads(data)["data"])
        except (TypeError, ValueError, KeyError):
            self._log(f"GetFsmId: unexpected payload {data!r}")
            return None

    def switch_to_user_ctrl(self) -> int:
        """Hand joint control to rt/user_lowcmd. Requires FSM 1 (PASSIVE)."""
        if not self.loco:
            return -1
        code, _ = self.loco._Call(
            ROBOT_API_ID_LOCO_SWITCH_TO_USER_CTRL, json.dumps({"data": False})
        )
        self._log(f"SwitchToUserCtrl() -> code={code}")
        return code

    def switch_to_internal_ctrl(self, mode: int = INTERNAL_FSM_PASSIVE) -> int:
        """Give control back to the internal controller (default: PASSIVE)."""
        if not self.loco:
            return -1
        code, _ = self.loco._Call(
            ROBOT_API_ID_LOCO_SWITCH_TO_INTERNAL_CTRL, json.dumps({"data": mode})
        )
        self._log(f"SwitchToInternalCtrl({mode}) -> code={code}")
        return code

    def ensure_ai_mode(self, wait: float = 1.5) -> bool:
        """Switch to AI mode when in debug. Returns True if AI mode is active.

        The low-level joint control loop must stop first: if it keeps writing
        rt/lowcmd while the AI controller also does, the motors oscillate.
        """
        if not self.msc:
            self._log("ensure_ai_mode: not connected")
            return False

        _, result = self._timed("CheckMode", self.msc.CheckMode)
        name = result.get("name", "") if result else ""
        if name == "ai":
            return True

        self._timed("stop_joint_control", self.stop_joint_control)
        code, _ = self._timed("SelectMode(ai)", self.msc.SelectMode, "ai")
        self._log(f"debug -> ai: SelectMode('ai') code={code}")
        time.sleep(wait)

        _, result = self._timed("CheckMode(verify)", self.msc.CheckMode)
        name = result.get("name", "") if result else ""
        if name != "ai":
            self._log(f"ensure_ai_mode: still '{name or 'debug'}'")
        return name == "ai"

    def set_mode_normal(self):
        """Re-enter AI mode (works from debug/any state), then hold FSM 4 (ready)."""
        if not self.loco or not self.msc:
            self._log("Ready: not connected")
            return
        # Our 500Hz loop (joint control or E-STOP damping) must stop before the
        # AI controller takes over, or both write rt/lowcmd and motors oscillate.
        self.stop_joint_control()
        _, mode_res = self.msc.CheckMode()
        name = mode_res.get("name", "") if mode_res else ""
        if name != "ai":
            code, _ = self.msc.SelectMode("ai")
            self._log(f"Ready: SelectMode(ai) code={code}")
            time.sleep(1.5)
        self.loco.SetFsmId(4)
        self._log("SetFsmId(4) -> Ready")

    def set_mode_walk(self):
        """Walk mode — FSM 501."""
        if not self.loco:
            return
        self.stop_joint_control()
        code = self.loco.SetFsmId(501)
        self._log(f"SetFsmId(501) -> Walk code={code}")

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
        if not self.loco:
            return
        self.loco.Move(vx, vy, vz)
        # A held joystick issues these continuously; log at 2Hz plus every stop.
        now = time.time()
        stopping = vx == 0.0 and vy == 0.0 and vz == 0.0
        if stopping or now - self._last_move_log >= 0.5:
            self._last_move_log = now
            self._log(f"Move({vx:.2f}, {vy:.2f}, {vz:.2f})")

    def emergency_stop(self):
        """Emergency stop — works in any mode.

        In AI mode the motion controller owns the motors, so ask it to damp.
        In debug mode it has been released and LocoClient.Damp() has nobody to
        talk to (the RPC just times out), so damp at the motor level instead by
        streaming kp=0 / kd>0 to rt/lowcmd.
        """
        logutil.log("estop", "pressed | " + self.diag_snapshot())

        if self.last_mode == "ai":
            self.stop_joint_control()
            if self.loco:
                logutil.log("estop", "calling loco.Damp() ...")
                code = self.loco.Damp()
                logutil.log("estop", f"loco.Damp() returned {code}")
            else:
                logutil.log("estop", "no loco client — nothing to damp")
            self._log("E-STOP: Damp() [ai]")
        else:
            ok = self.start_lowlevel_damping()
            logutil.log("estop", f"start_lowlevel_damping -> {ok}")
            if ok:
                self._log("E-STOP: low-level damping [debug]")
            else:
                self._log("E-STOP 실패: 저수준 댐핑 불가 (로그 확인)")

        logutil.log("estop", "done | " + self.diag_snapshot())

    def start_lowlevel_damping(self, kd: float = DAMP_KD) -> bool:
        """Stream pure damping (kp=0, kd>0, tau=0) to every motor.

        Starts the 500Hz loop if it is not already running: damping needs a
        continuous command stream, a single burst is not enough.
        """
        if self.low_state is None:
            logutil.log("estop",
                        "low_state is None: rt/lowstate never arrived "
                        f"(connected={self.connected})")
            self._log("E-STOP: no low_state — cannot damp at motor level")
            return False

        with self._lock:
            if self._joint_targets is None:
                self._joint_targets = {}
            self._joint_targets.clear()
            self._sin_motion.clear()
            self._damp_kd = kd
            self._damping = True

        if self._control_thread is None:
            self._mode_machine = self.low_state.mode_machine
            self._joint_hold = [
                self.low_state.motor_state[i].q for i in range(G1_NUM_MOTOR)
            ]
            if self._low_cmd is None:
                self._low_cmd = unitree_hg_msg_dds__LowCmd_()
            if self._low_cmd_pub is None:
                self._low_cmd_pub = ChannelPublisher("rt/lowcmd", LowCmd_)
                self._low_cmd_pub.Init()
            self._loop_ticks = 0
            self._loop_t0 = time.time()
            self._control_thread = RecurrentThread(
                interval=0.002, target=self._joint_control_loop, name="joint_ctrl"
            )
            self._control_thread.Start()
            logutil.log("estop", "damping loop started (500Hz)")
        else:
            logutil.log("estop", "existing loop switched to damping")
        return True

    def damp(self):
        if self.loco:
            self._timed("Damp", self.loco.Damp)
            self._log("Damp()")

    def zero_torque(self):
        if self.loco:
            self._timed("ZeroTorque", self.loco.ZeroTorque)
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
        """Start the 500Hz low-level control loop. Must be in debug mode.

        If the loop is already running purely as an E-STOP damper, take it back
        over for position control instead of returning early.
        """
        if self._control_thread is not None and not self._damping:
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

        self._damping = False
        self._mode_machine = self.low_state.mode_machine
        self._joint_hold = [self.low_state.motor_state[i].q for i in range(G1_NUM_MOTOR)]
        self._joint_initial = list(self._joint_hold)  # snapshot of initial pose
        self._joint_targets = {}

        if self._low_cmd is None:
            self._low_cmd = unitree_hg_msg_dds__LowCmd_()
        if self._low_cmd_pub is None:
            self._low_cmd_pub = ChannelPublisher("rt/lowcmd", LowCmd_)
            self._low_cmd_pub.Init()

        if self._control_thread is None:
            self._control_thread = RecurrentThread(
                interval=0.002, target=self._joint_control_loop, name="joint_ctrl"
            )
            self._loop_ticks = 0
            self._loop_t0 = time.time()
            self._control_thread.Start()
        self._log("Joint control started (500Hz)")

    def stop_joint_control(self):
        if self._control_thread is not None:
            self._control_thread.Wait(timeout=2.0)
            self._control_thread = None
            self._sin_motion.clear()
            self._damping = False
            self.loop_hz = 0.0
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

                if self._damping:
                    # E-STOP: no position tracking at all, just resist motion.
                    self._low_cmd.motor_cmd[i].kp = 0.0
                    self._low_cmd.motor_cmd[i].kd = self._damp_kd
                    self._low_cmd.motor_cmd[i].q = 0.0
                    continue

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

        self._loop_ticks += 1
        span = now - self._loop_t0
        if span >= 1.0:
            self.loop_hz = self._loop_ticks / span
            self._loop_ticks = 0
            self._loop_t0 = now
