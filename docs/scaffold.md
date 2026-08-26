# 프로젝트 스캐폴드 — Electron + C++ 백엔드

> 근거: [docs/prd_electron_migration.md](prd_electron_migration.md), [proto/humanoid_controller.proto](../proto/humanoid_controller.proto)
> 상태: 초안 (세부는 추후 보강)

신규 앱은 3개 최상위 디렉터리로 구성: `proto/`(계약), `backend/`(C++ gRPC 서버), `frontend/`(Electron+React+TS).

---

## 1. 디렉터리 트리

```
src/g1/
├── proto/                       # gRPC 계약 (단일 소스)
│   ├── humanoid_controller.proto
│   ├── buf.yaml
│   └── buf.gen.yaml             # C++ -> backend/gen, TS -> frontend/src/gen
│
├── backend/                     # C++ gRPC 서버 (unitree_sdk2)
│   ├── CMakeLists.txt
│   ├── gen/                     # buf 생성물 (.pb.cc/.grpc.pb.cc) — gitignore
│   └── src/
│       ├── main.cpp             # 진입점: gRPC 서버 기동
│       ├── rpc_service.h/.cpp   # HumanoidController 서비스 구현 (RPC -> controller)
│       ├── robot_controller.h   # 추상 인터페이스 (멀티 휴머노이드)
│       ├── g1_controller.h/.cpp # G1 구현 (unitree_sdk2)
│       ├── robot_profile.h/.cpp # RobotProfile 정의/로더
│       ├── control_loop.h/.cpp  # 500Hz 저수준 루프 + 안전 로직
│       └── telemetry.h/.cpp     # 구독 -> 스트림 푸시
│
└── frontend/                    # Electron + React + TypeScript
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── electron/
    │   ├── main.ts              # Electron 메인: 창 + 백엔드 수명주기 + ZMQ 카메라
    │   └── preload.ts           # IPC 브리지 (카메라 프레임 등)
    └── src/
        ├── gen/                 # buf 생성물 (connect-es TS) — gitignore
        ├── main.tsx             # React 진입
        ├── App.tsx              # 셸 + 탭 레이아웃 + 다크테마
        ├── grpc/client.ts       # Connect-RPC 클라이언트
        ├── store/               # 텔레메트리 구독 스토어 (zustand)
        ├── viewer/              # three.js 3D 뷰어 (glTF)
        └── panels/              # Tkinter 프레임 대응 컴포넌트
            ├── Connection.tsx
            ├── ModePanel.tsx
            ├── LocoControl.tsx
            ├── ArmActions.tsx
            ├── AudioLed.tsx
            ├── SensorMonitor.tsx
            ├── JointControl.tsx
            ├── CommandLog.tsx
            └── EStop.tsx
```

---

## 2. 백엔드 (C++) 스텁

### backend/CMakeLists.txt
```cmake
cmake_minimum_required(VERSION 3.16)
project(humanoid_backend LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Threads REQUIRED)
# find_package(unitree_sdk2 REQUIRED)
# find_package(gRPC CONFIG REQUIRED)
# find_package(Protobuf CONFIG REQUIRED)

set(GEN_DIR ${CMAKE_CURRENT_SOURCE_DIR}/gen)
file(GLOB GEN_SRCS ${GEN_DIR}/*.cc)

add_executable(humanoid_backend
  src/main.cpp
  src/rpc_service.cpp
  src/control_loop.cpp
  src/g1_controller.cpp
  src/robot_profile.cpp
  src/telemetry.cpp
  # ${GEN_SRCS}   # uncomment after `buf generate`
)

target_include_directories(humanoid_backend PRIVATE src ${GEN_DIR})
target_link_libraries(humanoid_backend PRIVATE
  Threads::Threads
  # unitree_sdk2 gRPC::grpc++ protobuf::libprotobuf
)
```

### backend/src/robot_controller.h — 추상 인터페이스 (멀티 휴머노이드)
```cpp
#pragma once
#include <string>
#include <vector>
#include <functional>

// 모든 휴머노이드 구현이 만족해야 하는 계약.
// G1 = 첫 구현. 신규 기종은 이 인터페이스 + RobotProfile 추가로 지원.
class RobotController {
public:
  virtual ~RobotController() = default;

  // -- connection --
  virtual bool Connect(const std::string& iface, uint32_t domain_id) = 0;
  virtual void Disconnect() = 0;

  // -- mode (안전: AI 전환 전 StopJointControl 선행) --
  virtual void SetModeReady() = 0;
  virtual void SetModeWalk() = 0;
  virtual void SetModeDebug() = 0;
  virtual void SetModeAi() = 0;
  virtual void ZeroTorque() = 0;

  // -- locomotion / arm / audio --
  virtual void Move(double vx, double vy, double vz) = 0;
  virtual void ArmAction(const std::string& key, bool auto_release) = 0;
  virtual void SetVolume(int v) = 0;
  virtual void Tts(const std::string& text, const std::string& lang) = 0;
  virtual void LedControl(int r, int g, int b) = 0;

  // -- joint control (debug, 500Hz loop) --
  virtual void StartJointControl() = 0;
  virtual void StopJointControl() = 0;
  virtual void SetJointTarget(uint32_t idx, double deg, double dur) = 0;
  virtual void StartSinMotion(uint32_t idx, double amp_deg, double freq_hz) = 0;
  virtual void StopSinMotion(uint32_t idx) = 0;

  // -- safety --
  virtual void EmergencyStop() = 0;   // StopJointControl + sin stop + Damp
};
```

### backend/src/main.cpp — 진입점 스텁
```cpp
#include <memory>
#include <grpcpp/grpcpp.h>
#include "rpc_service.h"
#include "g1_controller.h"

int main(int argc, char** argv) {
  const std::string addr = "0.0.0.0:50051";

  auto controller = std::make_shared<G1Controller>();   // 기종 선택 시 교체
  HumanoidServiceImpl service(controller);

  grpc::ServerBuilder builder;
  builder.AddListeningPort(addr, grpc::InsecureServerCredentials());
  builder.RegisterService(&service);

  auto server = builder.BuildAndStart();
  // TODO: 종료 시 controller->StopJointControl() 보장
  server->Wait();
  return 0;
}
```

> `rpc_service.cpp`는 각 RPC를 `RobotController` 메서드로 위임, 텔레메트리는 server-streaming으로 `low_state`/`sport_state`/`mode`/`log`를 push. 안전 로직(AI 전환 전 정지, E-STOP Damp, 뮤텍스, CRC, 관절 범위 클램프)은 `control_loop.cpp`에 구현 — 기존 Python `g1_service.py`를 골든 레퍼런스로 포팅.

---

## 3. 프런트엔드 (Electron + React + TS) 스텁

### frontend/package.json
```json
{
  "name": "humanoid-controller",
  "version": "0.1.0",
  "main": "dist-electron/main.js",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build && electron-builder",
    "gen": "cd ../proto && buf generate"
  },
  "dependencies": {
    "@connectrpc/connect": "^1",
    "@connectrpc/connect-web": "^1",
    "react": "^18",
    "react-dom": "^18",
    "three": "^0.160",
    "zustand": "^4",
    "zeromq": "^6"
  },
  "devDependencies": {
    "electron": "^30",
    "electron-builder": "^24",
    "vite": "^5",
    "vite-plugin-electron": "^0.28",
    "typescript": "^5",
    "@bufbuild/protoc-gen-es": "^1",
    "@connectrpc/protoc-gen-connect-es": "^1"
  }
}
```

### frontend/electron/main.ts — 창 + 백엔드 + ZMQ 카메라
```ts
import { app, BrowserWindow, ipcMain } from "electron";
import { spawn } from "child_process";
// import * as zmq from "zeromq";   // 카메라 ZMQ 직결

let backend: ReturnType<typeof spawn> | null = null;

function startBackend() {
  // C++ gRPC 서버 기동 (경로/포트는 config)
  // backend = spawn("humanoid_backend", []);
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1200, height: 800,
    webPreferences: { preload: __dirname + "/preload.js" },
  });
  win.loadURL(process.env.VITE_DEV_SERVER_URL ?? "dist/index.html");
}

// 카메라: 메인 프로세스가 ZMQ 구독 -> IPC로 렌더러 push (gRPC 우회)
async function startCameraRelay(host: string, port: number) {
  // const sock = new zmq.Subscriber();
  // sock.connect(`tcp://${host}:${port}`); sock.subscribe();
  // for await (const [frame] of sock) win.webContents.send("camera:frame", frame);
}

app.whenReady().then(() => { startBackend(); createWindow(); });
app.on("window-all-closed", () => { backend?.kill(); app.quit(); });
```

### frontend/src/grpc/client.ts — Connect-RPC 클라이언트
```ts
import { createPromiseClient } from "@connectrpc/connect";
import { createConnectTransport } from "@connectrpc/connect-web";
import { HumanoidController } from "../gen/humanoid_controller_connect";

const transport = createConnectTransport({ baseUrl: "http://localhost:50051" });
export const client = createPromiseClient(HumanoidController, transport);

// 예: 텔레메트리 구독
// for await (const msg of client.streamLowState({})) updateStore(msg);
```

### frontend/src/App.tsx — 셸 스텁
```tsx
import { useState } from "react";
// import { Connection, ModePanel, LocoControl, ... } from "./panels";

export default function App() {
  const [connected, setConnected] = useState(false);
  if (!connected) return <div>{/* <Connection onConnect={...} /> */}연결 화면</div>;
  return (
    <div className="app dark">
      {/* 상단바 + EStop */}
      {/* 탭1: 제어  탭2: 관절 제어 (RobotProfile 기반 동적 구성) */}
      {/* viewer: three.js 3D */}
    </div>
  );
}
```

> 패널 컴포넌트는 기존 Tkinter 프레임과 1:1 대응. UI 구성(관절 탭/슬라이더/동작 버튼)은 `getProfile` RPC로 받은 `RobotProfile`로 동적 렌더 — 기종 하드코딩 금지.

---

## 4. 코드 생성 흐름

```
proto/humanoid_controller.proto
        │  buf generate (proto/buf.gen.yaml)
        ├──> backend/gen/      (C++ : *.pb.cc, *.grpc.pb.cc)
        └──> frontend/src/gen/ (TS  : connect-es)
```

- 실행: `cd proto && buf generate`
- `gen/` 디렉터리는 **gitignore** (생성물). proto만 커밋.

---

## 5. 다음 단계 (스캐폴드 이후)

1. `buf generate` 파이프라인 구동 확인 (C++/TS 생성).
2. 백엔드: `unitree_sdk2` 링크 + Connect/Mode/EStop 최소 동작.
3. 프런트: 연결 화면 + 텔레메트리 구독 1종(IMU) E2E.
4. MuJoCo XML → glTF 변환 (3D 뷰어용).
5. 패널 순차 이전 (저위험 → 관절제어).
