# G1 Controller GUI 아키텍처 분석

> 대상: `src/g1/gui/` 전체
> 작성일: 2026-06-18
> 목적: 각 파일의 역할과 전체 설계 구조 문서화

---

## 1. 개요

G1 휴머노이드 로봇을 제어하는 **Tkinter 기반 데스크톱 GUI**.
Unitree `unitree_sdk2py` SDK를 래핑해 모드 전환, 보행, 팔 동작, 오디오/LED, 저수준 관절 제어, 센서/카메라 모니터링, MuJoCo 3D 뷰어를 하나의 창에서 제공한다.

**실행:**
```bash
python3 -m g1.gui.main
# 또는
python3 src/g1/gui/main.py
```

### 핵심 설계 패턴
- **Service-Frame 분리**: 모든 SDK 호출은 `G1Service` 싱글톤에 집중. UI 프레임은 서비스 메서드만 호출 → SDK 클라이언트가 GUI 전체에서 단일 인스턴스로 공유됨.
- **싱글톤**: `G1Service`는 `__new__` 오버라이드로 싱글톤. 어느 프레임에서 `G1Service()`를 호출해도 동일 객체 반환.
- **스레드 분리**: SDK 호출(블로킹 가능)은 전부 `threading.Thread(daemon=True)`로 백그라운드 실행 → UI 멈춤 방지.
- **폴링 기반 UI 갱신**: 상태 표시는 Tkinter `after()`로 주기 폴링 (IMU 200ms, 모드 1s, 카메라 33ms, 뷰어 15fps).
- **콜백 주입**: 로그는 `svc.on_log` 콜백으로 `CommandLog` 프레임에 연결.

---

## 2. 파일 구조

```
gui/
├── main.py              # 진입점, 앱 셸, 테마, 레이아웃
├── g1_service.py        # SDK 래퍼 싱글톤 (핵심 로직)
├── config.json          # interface/domain_id/카메라 호스트 저장
├── requirements.txt     # psutil, opencv-python, Pillow, numpy, gtts
├── __init__.py          # (빈 파일)
└── frames/              # UI 패널 (각 ttk.LabelFrame 서브클래스)
    ├── connection.py    # 시작 화면: 네트워크 IF + DOMAIN_ID 선택
    ├── mode_panel.py    # 모드 전환 (레디/보행/디버그/Zero Torque)
    ├── loco_control.py  # 가상 조이스틱 + 회전 슬라이더
    ├── arm_actions.py   # 프리셋 팔 동작 버튼 그리드
    ├── audio_led.py     # 볼륨 / TTS / LED 색상
    ├── sensor_monitor.py# IMU 표시 + ZMQ 카메라 스트림
    ├── joint_control.py # 저수준 관절 제어 (디버그 전용)
    ├── robot_viewer.py  # MuJoCo 실시간 3D 렌더
    ├── command_log.py   # 타임스탬프 명령 로그
    └── estop.py         # 항상 보이는 비상정지 버튼
```

---

## 3. 핵심: `g1_service.py` (487줄)

전체 시스템 두뇌. 모든 SDK 클라이언트 보유 + 저수준 제어 루프.

### 3.1 보유 SDK 클라이언트 (connect 시 초기화)
| 클라이언트 | 용도 |
|---|---|
| `MotionSwitcherClient` (msc) | 모드 전환/조회 (ai/debug) |
| `LocoClient` (loco) | 보행, 자세, FSM, Move, Damp |
| `G1ArmActionClient` (arm) | 프리셋 팔 동작 |
| `AudioClient` (audio) | 볼륨, TTS PCM 스트림, LED |

### 3.2 구독 (Subscriber)
- `rt/lowstate` → `LowState_` : 29모터 상태 + IMU rpy. `self.low_state`에 저장.
- `rt/lf/sportmodestate` → `SportModeState_` : 오도메트리(위치/속도). `self.sport_state`에 저장.

### 3.3 발행 (Publisher)
- `rt/lowcmd` → `LowCmd_` : 저수준 관절 명령. 500Hz 제어 루프에서 발행.

### 3.4 상수
- `G1_NUM_MOTOR = 29`
- `KP`/`KD`: 관절별 PD 게인 배열(29개). 다리는 높게(60~100), 팔/허리는 낮게(40).
- `JOINT_NAMES`: 29개 관절 영문명 (왼다리→오른다리→허리→왼팔→오른팔 순서).
- `JOINT_GROUPS`: 부위별 인덱스 묶음 (왼다리 0-5, 오른다리 6-11, 허리 12-14, 왼팔 15-21, 오른팔 22-28).

### 3.5 모드 관리 (중요한 안전 로직)
- `set_mode_ai()`: **AI 모드 전환 전 반드시 `stop_joint_control()` 호출.** 이유: GUI 루프와 AI 컨트롤러가 동시에 `rt/lowcmd`에 발행하면 모터 진동 발생.
- `set_mode_normal()` (레디): ai 모드 아니면 ai 전환 후 1.5s 대기 → `SetFsmId(4)`.
- `set_mode_walk()`: `SetFsmId(501)`.
- `set_mode_debug()`: `ReleaseMode()` 반복 호출로 모든 모드 해제 → debug 상태.

### 3.6 저수준 관절 제어 루프 (`_joint_control_loop`, 500Hz)
`RecurrentThread(interval=0.002)`로 구동. 매 틱 29모터에 대해:
- 기본: `_joint_hold[i]` 위치 유지.
- 진자(sin) 모션 등록된 관절: `center + amp·sin(2π·f·t)`.
- 목표(target) 보간 중인 관절: `q_start → q_target` 선형 보간 (duration 동안).
- 완료된 보간은 `_joint_hold`에 흡수.
- CRC 계산 후 `rt/lowcmd` 발행.

상태 dict 3종이 핵심:
- `_joint_hold`: 29개 유지 위치.
- `_joint_targets`: `{idx: (q_start, q_target, dur, t0)}` 보간 중.
- `_sin_motion`: `{idx: (center, amp, freq, t0)}` 진자 운동 중.
- `_lock`: 위 dict들 동시접근 보호.

### 3.7 TTS 파이프라인 (`tts`)
gTTS(한국어) → mp3 저장 → ffmpeg로 16kHz mono PCM 변환 → 96KB(3초) 청크로 `audio.PlayStream` → 재생 완료 후 `PlayStop` → 임시파일 삭제.

### 3.8 `preview_joints`
관절 제어 패널 슬라이더 조작 시 `{idx: rad}`로 설정. RobotViewer가 이 값을 live 상태보다 우선 렌더 → **전송 전 미리보기**. `None`이면 live 추종.

---

## 4. 앱 셸: `main.py` (241줄)

### 역할
1. **테마** (`_apply_theme`): Catppuccin 풍 다크 팔레트. ttk `clam` 베이스에 커스텀 스타일(버튼/노트북/탭/카드/상태색).
2. **`G1App`**: 루트 윈도우, 서비스 생성, 화면 전환 관리.
   - `_show_connection()` → 연결 화면.
   - `_on_connect()` → `svc.connect()`, 실패 시 messagebox.
   - `_show_main()` → 메인 패널 구성.
   - `_on_close()` → `stop_joint_control()` 후 종료.

### 메인 레이아웃 (탭 2개)
**탭1 "제어"** — 3열 구성:
- 좌: ModePanel + ArmActionsPanel + AudioLedPanel
- 중: LocoControl + SensorMonitor
- 우: CommandLog + RobotViewer

**탭2 "관절 제어"** — 2열:
- 좌: JointControlPanel
- 우: RobotViewer (별도 인스턴스)

상단바: 타이틀 + IF/DOMAIN 표시 + EStopButton(우측).

---

## 5. 프레임별 역할

### connection.py (143줄) — 시작 화면
- `psutil.net_if_addrs()`로 네트워크 인터페이스 목록 + IP 표시.
- ROS_DOMAIN_ID 스핀박스(0~232).
- 선택값 `config.json` 저장/로드.
- `on_connect(interface, domain_id)` / `on_skip()` 콜백. "건너뛰기"로 미연결 디버그 진입 가능.

### mode_panel.py (101줄) — 모드 제어
- 버튼: Zero Torque / 레디 / 보행 제어 / 디버그 모드.
- 디버그 전환 시 크레인 체결 경고 confirm.
- `_poll_mode()` 1초마다 현재 모드 표시 + LED 색(ai=파랑, debug=노랑).
- 모든 액션 백그라운드 스레드 + 버튼 임시 비활성화.

### loco_control.py (126줄) — 보행 제어 (AI 모드)
- **가상 조이스틱**(Canvas 드래그): 위=전진(vx), 좌=좌이동(vy). vx 최대 0.5, vy 최대 0.3.
- 회전 슬라이더(vz, ±0.5). 놓으면 500ms 후 자동 0 복귀.
- 릴리즈 시 `move(0,0,0)` 정지.
- 자세 버튼 배열은 현재 전부 주석처리(비활성).

### arm_actions.py (51줄) — 팔 동작 (스탠딩)
- 14개 프리셋 버튼 그리드(악수/하이파이브/포옹/박수/키스 등).
- `(라벨, action_key, auto_release)` 튜플. auto_release=True면 2초 후 자동 "release arm".

### audio_led.py (74줄) — 오디오/LED
- 볼륨 슬라이더(0~100) + 적용.
- TTS 입력창 + 발화.
- LED 색상 선택(colorchooser) + 적용.

### sensor_monitor.py (122줄) — 센서/카메라
- IMU Roll/Pitch/Yaw 표시(`low_state.imu_state.rpy`, 200ms 폴링).
- **카메라**: `../../camera/cam_sub.py`의 `CameraSubscriber`(ZMQ)로 컬러 프레임 수신 → cv2 리사이즈 → PIL → Canvas. 33ms(~30fps) 폴링.
- 호스트/포트는 config.json (`cam_zmq_host`, 기본 192.168.123.164:55555).
- cv2/PIL 없으면 비활성. `destroy()`에서 구독 정지.

### joint_control.py (307줄) — 저수준 관절 제어 (디버그 전용)
가장 큰 프레임. 디버그 모드에서만 동작.
- 툴바: 제어 시작/중지 토글, 이동시간 슬라이더(0.5~10s), 현재값 복사/전체 적용/초기 위치.
- **진자 운동 바**: 관절 선택 + 진폭(°) + 주파수(Hz) → 시작/정지/전체정지.
- 부위별 탭(왼팔/오른팔/허리/왼다리/오른다리). 각 관절 행: 관절명 / 현재값 / 목표 슬라이더 / 목표값 / Go.
- 슬라이더 범위는 `_JOINT_RANGE`로 관절별 안전 제한.
- 슬라이더 조작 → `preview_joints` 갱신 → 뷰어 미리보기. Go/전체적용 시 실제 전송.
- `_poll_state()` 200ms로 현재 각도 갱신 + 제어 비활성 시 슬라이더 disable.
- 제어 시작 전 모드 확인(디버그 아니면 경고) + 크레인 안전 confirm.

### robot_viewer.py (237줄) — MuJoCo 3D 뷰어
- XML: `/home/wego/GMR/assets/unitree_g1/g1_mocap_29dof.xml` (29DOF + pelvis free joint).
- **별도 렌더 스레드**에서 EGL 오프스크린 렌더(640×480, 15fps). 큐로 프레임 전달, Tk `after`로 캔버스 표시.
- qpos 매핑: `[0:7]`=pelvis(위치+쿼터니언), `[7:36]`=29모터.
- 입력: live `low_state` 관절각, IMU rpy→pelvis 쿼터니언(scipy), sport_state→pelvis 위치. `preview_joints`가 있으면 해당 관절 우선.
- 카메라: 방위각/고도/거리 슬라이더 + 마우스 드래그 회전 + 스크롤 줌.
- 상태 표시: 미리보기/렌더링/오돔없음/미연결 구분 색상.

### command_log.py (45줄) — 명령 로그
- `svc.on_log = self.append` 연결. 모든 `_log()` 호출이 여기로.
- 타임스탬프 `[HH:MM:SS]` 프리픽스. 읽기전용 Text + 스크롤바 + 지우기.

### estop.py (32줄) — 비상정지
- 빨간 항상-표시 버튼. 어느 모드에서도 동작.
- `svc.emergency_stop()`: 관절제어 루프 정지 + sin 정지 + 전 모터 Damp. 백그라운드 스레드.

---

## 6. 데이터 흐름 요약

```
[connection] ──connect(if,domain)──> G1Service.connect()
                                        ├─ SDK 클라이언트 4종 Init
                                        ├─ rt/lowstate  구독 ─> low_state
                                        └─ rt/lf/sportmodestate 구독 ─> sport_state

[UI 프레임들] ──메서드 호출──> G1Service ──SDK──> 로봇
                                  │
                                  └─ on_log ─> [command_log]

low_state / sport_state / preview_joints
   ├─> [sensor_monitor]  (IMU 폴링)
   ├─> [joint_control]   (각도 폴링)
   └─> [robot_viewer]    (MuJoCo 렌더 스레드)

rt/lowcmd <── _joint_control_loop (500Hz) <── joint_targets/sin_motion/hold
```

---

## 7. 주요 안전 / 동시성 메커니즘

1. **lowcmd 경쟁 방지**: AI 모드 전환 전 항상 관절제어 루프 정지 (이중 발행 → 모터 진동 방지).
2. **`_lock`**: 500Hz 루프와 UI 스레드 간 joint dict 보호.
3. **크레인 confirm**: 디버그 전환 + 관절제어 시작 시 안전장치 경고.
4. **E-STOP 상시 노출**: 모드 무관 즉시 Damp.
5. **preview 분리**: 슬라이더 조작이 즉시 로봇에 가지 않고 뷰어 미리보기 후 명시적 전송.
6. **daemon 스레드 + after 폴링**: UI 블로킹 방지.

---

## 8. 외부 의존성

- `unitree_sdk2py` — 로봇 SDK (필수).
- `psutil` — 네트워크 인터페이스 조회.
- `opencv-python`, `Pillow`, `numpy` — 카메라/뷰어 이미지 처리.
- `gtts` + `ffmpeg`(시스템) — TTS.
- `mujoco`, `scipy` — 3D 뷰어 (없으면 뷰어만 비활성).
- `../../camera/cam_sub.py` — ZMQ 카메라 구독자.

---

## 9. 관찰된 개선 여지 (참고)

- `robot_viewer.py`의 XML 경로 하드코딩(`/home/wego/GMR/...`) → config화 권장.
- `loco_control.py` 자세 버튼 전부 주석처리됨 → 의도 확인 필요.
- `joint_control.py`가 `_svc._control_thread`, `_svc._joint_initial` 등 private 속성 직접 접근 → 캡슐화 약함.
- mode_panel/joint_control 양쪽에서 `import threading` 중복.
```
