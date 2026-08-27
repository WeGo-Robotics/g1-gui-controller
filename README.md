# G1 Robot Controller GUI

Unitree G1 / H1-2 휴머노이드 로봇을 위한 PyQt5 기반 제어 애플리케이션입니다.
`unitree_sdk2py`를 기반으로 고수준 자율 제어부터 저수준 관절 직접 제어까지 지원하며,
MuJoCo 오프스크린 렌더링으로 로봇의 현재 자세를 실시간 3D로 확인할 수 있습니다.

![제어 화면](docs/images/02-control.png)

---

## 화면 구성

좌측 내비게이션 레일로 4개 페이지를 전환합니다. 상단 바에는 항상 **E-STOP**이,
좌측 하단에는 로봇 상태 카드(연결 / 배터리 / 관절 온도 히트맵)가 고정 표시됩니다.

### 🎮 제어

모드 전환, 팔 동작 프리셋, 오디오·LED, 조이스틱 이동, IMU, 카메라, 명령 로그, 텔레메트리,
로봇 뷰어를 한 화면에 배치한 기본 작업 화면입니다.

![제어 화면](docs/images/02-control.png)

### 🦾 관절 제어

디버그 모드 전용. 29개 관절의 목표 각도를 슬라이더로 지정하고, 특정 관절에 정현파(진자) 운동을
걸어 특성을 테스트합니다. 우측 뷰어는 방위각 / 고도 / 거리 슬라이더와 드래그·스크롤 조작을 지원합니다.

![관절 제어 화면](docs/images/03-joint.png)

### 📊 모니터링

29개 모터의 각도 / 속도 / 토크 / 온도 / 전압을 표로 실시간 표시합니다.

![모니터링 화면](docs/images/04-monitoring.png)

### ⚙ 설정

카메라 스트림(ZMQ) 호스트·포트·teleimager 경로 설정, 현재 세션 정보 확인 및 재연결.

![설정 화면](docs/images/05-settings.png)

### 연결 화면

앱 시작 시 표시됩니다. 네트워크 인터페이스와 ROS_DOMAIN_ID를 지정해 SDK를 초기화하며,
로봇 없이 UI만 확인할 때는 **연결 건너뛰기**를 사용합니다.

![연결 화면](docs/images/01-connection.png)

---

## 주요 기능

| 기능 | 설명 |
|------|------|
| **연결 관리** | 네트워크 인터페이스 및 ROS_DOMAIN_ID 설정, 마지막 설정 자동 저장 |
| **AI 모드** | 자율 균형 유지 + 버추얼 조이스틱으로 이동 / 회전 |
| **팔 동작** | 하이파이브, 포옹, 손흔들기 등 14가지 프리셋 동작 |
| **디버그 모드** | 29개 전체 관절에 직접 목표 각도 지정 및 정현파 운동 테스트 |
| **로봇 뷰어** | MuJoCo 오프스크린 렌더링으로 실제 관절 상태를 3D로 실시간 재현 |
| **센서 모니터** | 실시간 IMU(Roll/Pitch/Yaw) + 카메라 피드 |
| **모터 모니터링** | 29개 모터의 각도 / 속도 / 토크 / 온도 / 전압 테이블, 과열 경고 |
| **오디오/LED** | 볼륨 조절, 한국어 TTS, RGB LED 색상 제어 |
| **비상 정지** | 항상 상단에 고정된 E-STOP 버튼 |

---

## 프로젝트 구조

```
g1/
├── gui/
│   ├── main.py               # 메인 진입점 (PyQt5, 페이지 셸 + 스타일시트)
│   ├── g1_service.py         # SDK 클라이언트 싱글톤 래퍼
│   ├── logutil.py            # 파일 로거 (gui/logs/g1_gui.log)
│   ├── requirements.txt      # Python 의존성
│   ├── config.json           # 연결 / 카메라 / MuJoCo 경로 설정 저장
│   └── frames/
│       ├── qt_common.py      # 공통 위젯(Card, FloatSlider) 및 색상 토큰
│       ├── sidebar.py        # 내비게이션 레일 + 로봇 상태 카드
│       ├── topbar.py         # 상단 바 (타이틀, DOMAIN_ID, E-STOP)
│       ├── statusbar.py      # 하단 상태 표시줄
│       ├── connection.py     # 연결 설정 화면
│       ├── mode_panel.py     # 모드 전환 (Zero Torque / 댐핑 / 레디 / 보행 / 디버그)
│       ├── loco_control.py   # 이동 제어 (버추얼 조이스틱)
│       ├── arm_actions.py    # 팔 동작 프리셋
│       ├── audio_led.py      # 오디오 / LED 제어
│       ├── sensor_monitor.py # IMU + 카메라(ZMQ)
│       ├── joint_control.py  # 저수준 관절 제어
│       ├── robot_viewer.py   # MuJoCo 실시간 3D 뷰어
│       ├── telemetry.py      # 높이 / 방향 / 이동량 텔레메트리
│       ├── monitoring.py     # 29 DOF 모터 상태 테이블
│       ├── settings.py       # 카메라 설정 / 세션 정보
│       ├── command_log.py    # 명령 이력 로그
│       └── estop.py          # 비상 정지 버튼
├── monitoring/               # 모터 온도 모니터링 CLI + HTML 리포트
├── high_level/               # 고수준 SDK 예제 스크립트
├── low_level/                # 저수준 SDK 예제 스크립트
├── camera/                   # 로봇 측 카메라 퍼블리셔
├── audio/                    # 오디오 관련 예제 스크립트
├── proto/                    # gRPC 인터페이스 정의 (Electron 이전용)
└── docs/                     # 아키텍처 문서 / UI 목업 / 스크린샷
```

---

## 의존성

### SDK

- [`unitree_sdk2py`](https://github.com/unitreerobotics/unitree_sdk2_python) — Unitree 공식 Python SDK

### Python 패키지

```bash
pip install -r gui/requirements.txt
```

`PyQt5`, `numpy`, `scipy`, `opencv-python`, `Pillow`, `psutil`, `gtts`, `mujoco`.

### 외부 리소스 (선택)

| 항목 | 용도 | 미설치 시 |
|------|------|-----------|
| MuJoCo G1 모델 XML (`g1_mocap_29dof.xml`) | 로봇 뷰어 3D 렌더링 | 뷰어 패널만 비활성 |
| `teleimager` (ZMQ 카메라 클라이언트) | 카메라 피드 | 카메라 패널만 비활성 |

---

## 설치 및 실행

### 1. unitree_sdk2py 설치

```bash
git clone https://github.com/unitreerobotics/unitree_sdk2_python.git ~/unitree_sdk2_python
cd ~/unitree_sdk2_python
pip install -e .
```

### 2. 의존성 설치

```bash
pip install -r ~/g1/gui/requirements.txt
```

### 3. 실행

```bash
python3 ~/g1/gui/main.py
```

### 런처 스크립트 (권장)

venv에 PyQt5를 wheel로 설치한 환경에서는 wheel이 자체 Qt5를 함께 배포합니다.
이때 시스템/ROS 설정이 `LD_LIBRARY_PATH`에 `/usr/lib/x86_64-linux-gnu`를 넣어두면
`libqxcb.so`가 시스템 `libQt5XcbQpa`에 바인딩되어 Qt private 심볼 불일치로 즉시 abort 합니다.

```
qt.qpa.plugin: Could not load the Qt platform plugin "xcb" in "" even though it was found.
중지됨 (코어 덤프됨)
```

wheel의 Qt 경로를 앞에 붙여주는 런처를 홈에 두고 쓰는 것을 권장합니다.

```bash
cat > ~/run_g1_gui.sh <<'EOF'
#!/usr/bin/env bash
G1_DIR="$HOME/g1"

# PyQt5가 wheel이면 자체 Qt5를 동봉한다. 시스템/ROS LD_LIBRARY_PATH가 우선하면
# libqxcb.so가 시스템 libQt5XcbQpa에 바인딩되어 private 심볼 불일치로 abort 한다.
# apt로 설치한 PyQt5에는 Qt5/lib이 없으므로 무해한 no-op.
QT_LIB="$(python3 -c 'import PyQt5, os; p = os.path.join(os.path.dirname(PyQt5.__file__), "Qt5", "lib"); print(p if os.path.isdir(p) else "")' 2>/dev/null)"
[ -n "$QT_LIB" ] && export LD_LIBRARY_PATH="$QT_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

exec python3 "$G1_DIR/gui/main.py" "$@"
EOF
chmod +x ~/run_g1_gui.sh
~/run_g1_gui.sh
```

---

## 설정 파일 (`gui/config.json`)

| 키 | 설명 | 기본값 |
|----|------|--------|
| `interface` | 마지막으로 사용한 네트워크 인터페이스 | 자동 저장 |
| `domain_id` | ROS_DOMAIN_ID | `0` |
| `mujoco_xml_path` | 로봇 뷰어용 MuJoCo 모델 XML 경로 | 내장 기본 경로 |
| `cam_zmq_host` | 카메라 ZMQ 호스트 | `192.168.123.164` |
| `cam_request_port` | 카메라 설정 요청 포트 | `60000` |
| `teleimager_path` | `teleimager` 소스 경로 | 개발 PC 기본 경로 |

`mujoco_xml_path`는 환경변수 `G1_MUJOCO_XML`로도 지정할 수 있습니다.

---

## 사용법

### 연결

1. **Network Interface** 드롭다운에서 로봇과 연결된 네트워크 인터페이스 선택 (예: `enp4s0`)
2. **ROS_DOMAIN_ID** 설정 (기본값: `0`)
3. **연결** 버튼 클릭 → SDK 클라이언트 초기화

마지막 연결 설정은 `gui/config.json`에 자동 저장됩니다.

---

### 운영 모드

#### AI 모드 (기본 권장)
- GUI 연결 전, 리모컨으로 **레디 모드 → 스탠드 모드** 전환이 선행되어야 합니다.
- 스탠드 모드 진입 후 GUI에서 AI 모드를 활성화하세요.
- 로봇이 자율적으로 균형을 유지합니다.
- 버추얼 조이스틱으로 전/후/좌/우 이동 및 회전 슬라이더로 제자리 회전을 제어합니다.
- 팔 동작 프리셋 사용 가능합니다.

#### 디버그 모드 (크레인/하네스 필수)
- 29개 관절에 직접 목표 각도를 입력합니다.
- 500Hz 제어 루프가 활성화됩니다.
- 정현파 운동(진폭, 주파수 설정)으로 관절 특성을 테스트합니다.
- **반드시 로봇을 공중에 고정한 상태에서 사용하세요.**

#### 비상 정지 (E-STOP)
- 상단 바의 빨간 **E-STOP** 버튼을 클릭하면 즉시 모든 관절 제어가 중단됩니다.
- 두 모드 모두에서 언제든 사용 가능합니다.

---

### 관절 구성 (29개)

| 그룹 | 인덱스 | 관절명 |
|------|--------|--------|
| 왼쪽 다리 | 0–5 | LeftHipPitch/Roll/Yaw, LeftKnee, LeftAnklePitch/Roll |
| 오른쪽 다리 | 6–11 | RightHipPitch/Roll/Yaw, RightKnee, RightAnklePitch/Roll |
| 허리 | 12–14 | WaistYaw, WaistRoll, WaistPitch |
| 왼쪽 팔 | 15–21 | LeftShoulder(Pitch/Roll/Yaw), LeftElbow, LeftWrist(Roll/Pitch/Yaw) |
| 오른쪽 팔 | 22–28 | RightShoulder(Pitch/Roll/Yaw), RightElbow, RightWrist(Roll/Pitch/Yaw) |

---

### 팔 동작 프리셋

하이파이브, 포옹, 손흔들기, 키스, 박수, X-RAY 자세, 양손 들기, 거절 등 14가지 동작.
대부분의 동작은 실행 후 2초 뒤 자동으로 릴리즈됩니다.

---

### 오디오 / LED

- **볼륨**: 슬라이더로 0–100% 조절
- **TTS**: 텍스트 입력 후 전송 → 로봇 스피커로 한국어 음성 재생 (Google TTS)
- **LED**: 색상 선택기로 RGB 값 설정

---

### 카메라 토픽 사용

센서 모니터의 카메라 피드를 사용하려면 G1 로봇에 SSH 접속 후 퍼블리셔를 먼저 실행해야 합니다.

```bash
scp camera/cam_pub.py unitree@192.168.123.164:경로

# G1 로봇에 SSH 접속
ssh unitree@192.168.123.164

# 카메라 퍼블리셔 실행
cd 경로
python cam_pub.py
```

실행 후 GUI의 센서 모니터 패널에서 카메라 토픽이 자동으로 연결됩니다.

---

### 모터 온도 모니터링 CLI

GUI와 별개로 장시간 온도 로깅 및 HTML 리포트를 만들 수 있습니다.

```bash
python3 monitoring/main.py --interface enp4s0 --interval 1.0 --warn 65 --crit 75
python3 monitoring/report.py            # CSV → HTML 리포트
```

자세한 옵션은 [`monitoring/README.md`](monitoring/README.md) 참고.

---

## 통신 프로토콜

- **DDS (Data Distribution Service)** — `unitree_sdk2py` 내장
- 주요 토픽:
  - `rt/lowstate` — 모터 피드백 구독 (IMU, 관절 상태)
  - `rt/lowcmd` — 모터 명령 발행 (저수준 모드)
  - `rt/secondary_imu` — 골반 IMU (지원 모델 한정)

---

## 문서

| 문서 | 내용 |
|------|------|
| [`docs/gui_architecture.md`](docs/gui_architecture.md) | 현재 PyQt5 GUI 구조 |
| [`docs/prd_electron_migration.md`](docs/prd_electron_migration.md) | Electron + gRPC 이전 PRD |
| [`docs/scaffold.md`](docs/scaffold.md) | 이전 대상 스캐폴드 |
| [`docs/ui_mockup.html`](docs/ui_mockup.html) | UI 목업 |

---

## 참고 사항

- `idl/unitree_go` — Go2 / B2 / H1 / B2w / Go2w 로봇용
- `idl/unitree_hg` — **G1 / H1-2** 로봇용 (본 프로젝트)
- 로그는 `gui/logs/g1_gui.log`에 기록됩니다.
