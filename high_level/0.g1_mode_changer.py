"""
G1 모드 확인 및 변경

  1 : 디버그 모드 (ReleaseMode - 저수준 직접 제어)
  2 : 리모컨 제어 모드 (SelectMode 'ai')
  c : 현재 모드 확인
  q : 종료
"""

from unitree_sdk2py.core.channel import ChannelFactoryInitialize
from unitree_sdk2py.comm.motion_switcher.motion_switcher_client import MotionSwitcherClient


def check_mode(msc):
    code, result = msc.CheckMode()
    if code == 0:
        name = result.get('name', '') if result else ''
        if name:
            print(f"  현재 모드: '{name}'")
        else:
            print("  현재 모드: 디버그 모드 (내장 컨트롤러 해제)")
    else:
        print(f"  CheckMode 실패 (code={code})")


def main():
    ChannelFactoryInitialize(0, "enp4s0")

    msc = MotionSwitcherClient()
    msc.SetTimeout(5.0)
    msc.Init()

    print("=" * 50)
    print("  G1 모드 제어")
    print("  1 : 디버그 모드 (저수준 직접 제어)")
    print("  2 : 리모컨 제어 모드 (ai)")
    print("  c : 현재 모드 확인")
    print("  q : 종료")
    print("=" * 50)

    check_mode(msc)

    while True:
        try:
            line = input("\n명령 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n종료.")
            break

        if not line:
            continue

        if line == 'q':
            print("종료.")
            break

        elif line == 'c':
            check_mode(msc)

        elif line == '1':
            print("  디버그 모드로 전환 중...")
            code, result = msc.CheckMode()
            name = result.get('name', '') if result else ''
            while name:
                msc.ReleaseMode()
                code, result = msc.CheckMode()
                name = result.get('name', '') if result else ''
            print("  디버그 모드 활성화 완료 (내장 컨트롤러 해제)")
            check_mode(msc)

        elif line == '2':
            print("  리모컨 제어 모드(ai)로 전환 중...")
            code, _ = msc.SelectMode("ai")
            if code == 0:
                print("  리모컨 제어 모드 전환 성공")
            else:
                print(f"  전환 실패 (code={code})")
            check_mode(msc)

        else:
            print("  알 수 없는 명령. 1 / 2 / c / q")


if __name__ == "__main__":
    main()
