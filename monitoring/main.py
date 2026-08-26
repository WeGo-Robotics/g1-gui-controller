#!/usr/bin/env python3
"""
G1 Motor Temperature Monitor
- rt/lowstate 구독해서 29개 모터 온도 로깅
- 오버히트 임계값 초과 시 WARNING 출력
- 로봇 작동 중지 직전까지 CSV + 콘솔 로그 기록
- 다른 프로세스 영향 최소화: 낮은 폴링 주기, nice +10, 최소 CPU

사용법:
    python3 monitoring/test.py --interface enp4s0 [--domain 0] [--interval 2.0]
    python3 monitoring/test.py --interface enp4s0 --warn 70 --crit 80
"""

import argparse
import csv
import os
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

# nice +10 — CPU 스케줄링 우선순위 낮춤 (다른 프로세스 영향 최소화)
try:
    os.nice(10)
except Exception:
    pass

# SDK 경로
_sdk_path = Path(__file__).resolve().parents[2] / "unitree_sdk2_python"
if str(_sdk_path) not in sys.path and _sdk_path.exists():
    sys.path.insert(0, str(_sdk_path))

from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelSubscriber
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowState_

# ── 상수 ────────────────────────────────────────────────────────────────────

NUM_MOTOR = 29

JOINT_NAMES = [
    "L_HipPitch", "L_HipRoll", "L_HipYaw",
    "L_Knee", "L_AnklePitch", "L_AnkleRoll",
    "R_HipPitch", "R_HipRoll", "R_HipYaw",
    "R_Knee", "R_AnklePitch", "R_AnkleRoll",
    "WaistYaw", "WaistRoll", "WaistPitch",
    "L_ShoulderPitch", "L_ShoulderRoll", "L_ShoulderYaw",
    "L_Elbow", "L_WristRoll", "L_WristPitch", "L_WristYaw",
    "R_ShoulderPitch", "R_ShoulderRoll", "R_ShoulderYaw",
    "R_Elbow", "R_WristRoll", "R_WristPitch", "R_WristYaw",
]

WARN_TEMP_DEFAULT  = 70.0   # °C — 경고
CRIT_TEMP_DEFAULT  = 80.0   # °C — 위험 (오버히트 임박)


# ── 상태 ────────────────────────────────────────────────────────────────────

_latest_state: LowState_ | None = None

def _lowstate_cb(msg: LowState_):
    global _latest_state
    _latest_state = msg


# ── 로그 파일 준비 ───────────────────────────────────────────────────────────

def _init_log_file(log_dir: Path) -> tuple[Path, csv.writer]:
    log_dir.mkdir(parents=True, exist_ok=True)
    ts  = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = log_dir / f"motor_temp_{ts}.csv"
    fh   = open(path, "w", newline="", buffering=1)   # line-buffered
    writer = csv.writer(fh)
    writer.writerow(["timestamp", "elapsed_s"] + JOINT_NAMES + ["max_temp", "max_joint", "status"])
    print(f"[monitor] Log → {path}")
    return path, writer, fh


# ── 콘솔 출력 ───────────────────────────────────────────────────────────────

def _bar(temp: float, warn: float, crit: float, width: int = 20) -> str:
    ratio = min(temp / crit, 1.0)
    filled = int(ratio * width)
    if temp >= crit:
        color = "\033[91m"  # red
    elif temp >= warn:
        color = "\033[93m"  # yellow
    else:
        color = "\033[92m"  # green
    return f"{color}{'█' * filled}{'░' * (width - filled)}\033[0m"


def _print_status(temps: list[float], warn: float, crit: float, elapsed: float):
    os.system("clear")
    print(f"  G1 Motor Temperature Monitor   elapsed: {elapsed:.0f}s   {datetime.now().strftime('%H:%M:%S')}")
    print(f"  WARN ≥ {warn}°C   CRIT ≥ {crit}°C\n")
    for i, (name, t) in enumerate(zip(JOINT_NAMES, temps)):
        flag = ""
        if t >= crit:
            flag = "  \033[91m◄ CRITICAL\033[0m"
        elif t >= warn:
            flag = "  \033[93m◄ WARNING\033[0m"
        print(f"  [{i:02d}] {name:<18s} {t:5.1f}°C  {_bar(t, warn, crit)}{flag}")
    print(f"\n  max: {max(temps):.1f}°C @ {JOINT_NAMES[temps.index(max(temps))]}")


# ── 메인 ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="G1 motor temperature monitor")
    parser.add_argument("--interface", "-i", required=True, help="network interface (e.g. enp4s0)")
    parser.add_argument("--domain",    "-d", type=int, default=0,    help="ROS_DOMAIN_ID (default 0)")
    parser.add_argument("--interval",  "-t", type=float, default=2.0, help="polling interval seconds (default 2.0)")
    parser.add_argument("--warn",       type=float, default=WARN_TEMP_DEFAULT, help="warning threshold °C")
    parser.add_argument("--crit",       type=float, default=CRIT_TEMP_DEFAULT, help="critical threshold °C")
    parser.add_argument("--log-dir",   default=str(Path(__file__).parent / "logs"), help="log output directory")
    parser.add_argument("--no-clear",  action="store_true", help="disable terminal clear (useful for piping)")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    _, writer, log_fh = _init_log_file(log_dir)

    # DDS 초기화
    os.environ["ROS_DOMAIN_ID"] = str(args.domain)
    ChannelFactoryInitialize(args.domain, args.interface)

    sub = ChannelSubscriber("rt/lowstate", LowState_)
    sub.Init(_lowstate_cb, 10)

    print(f"[monitor] Subscribed to rt/lowstate via {args.interface} (DOMAIN_ID={args.domain})")
    print(f"[monitor] Polling every {args.interval}s  |  WARN={args.warn}°C  CRIT={args.crit}°C")
    print("[monitor] Ctrl+C to stop\n")

    # 첫 메시지 대기
    print("[monitor] Waiting for first lowstate message...")
    for _ in range(50):
        if _latest_state is not None:
            break
        time.sleep(0.1)
    if _latest_state is None:
        print("[monitor] ERROR: No lowstate received. Check interface/robot connection.")
        sys.exit(1)

    start_time = time.time()
    _running = True

    def _shutdown(*_):
        nonlocal _running
        _running = False

    signal.signal(signal.SIGINT,  _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    while _running:
        loop_start = time.time()
        state = _latest_state

        temps = []
        for i in range(NUM_MOTOR):
            try:
                t = state.motor_state[i].temperature
                t = t[0] if isinstance(t, (list, tuple)) else t
            except Exception:
                t = 0.0
            temps.append(float(t))

        max_t   = max(temps)
        max_idx = temps.index(max_t)
        elapsed = loop_start - start_time

        # 상태 판정
        if max_t >= args.crit:
            status = "CRITICAL"
        elif max_t >= args.warn:
            status = "WARNING"
        else:
            status = "OK"

        # CSV 기록
        ts_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        writer.writerow([ts_str, f"{elapsed:.1f}"] + [f"{t:.1f}" for t in temps]
                        + [f"{max_t:.1f}", JOINT_NAMES[max_idx], status])

        # 콘솔 출력
        if args.no_clear:
            prefix = "CRIT " if status == "CRITICAL" else ("WARN " if status == "WARNING" else "     ")
            print(f"[{ts_str}] {prefix}max={max_t:.1f}°C @ {JOINT_NAMES[max_idx]}")
        else:
            _print_status(temps, args.warn, args.crit, elapsed)

        # CRITICAL 시 추가 경고 (벨 + 메시지)
        if status == "CRITICAL":
            print(f"\a[monitor] *** OVERHEAT: {JOINT_NAMES[max_idx]} = {max_t:.1f}°C ***")

        # 다음 폴링까지 대기 (sleep으로 CPU 점유 최소화)
        elapsed_loop = time.time() - loop_start
        sleep_time   = max(0.0, args.interval - elapsed_loop)
        time.sleep(sleep_time)

    log_fh.close()
    print(f"\n[monitor] Stopped. Log saved.")


if __name__ == "__main__":
    main()
