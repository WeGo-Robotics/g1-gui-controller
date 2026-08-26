# G1 Motor Temperature Monitor

G1 로봇 모터 온도 모니터링 및 리포트 생성 도구.

---

## 파일 구성

```
monitoring/
├── main.py      # 온도 모니터링 (실시간 로깅)
├── report.py    # CSV → HTML 리포트 생성
└── logs/        # 자동 생성 (CSV + HTML 저장)
```

---

## main.py — 실시간 모니터링

로봇 연결 상태에서 실행. 29개 모터 온도를 폴링하여 CSV 로그 저장.

```bash
# 기본 실행
python3 main.py --interface enp4s0

# 옵션 지정
python3 main.py --interface enp4s0 --interval 1.0 --warn 65 --crit 75

# 백그라운드 실행 (GUI와 병행)
python3 main.py --interface enp4s0 --no-clear > logs/console.log 2>&1 &
```

| 옵션 | 기본값 | 설명 |
|------|--------|------|
| `--interface` | 필수 | 네트워크 인터페이스 (예: `enp4s0`) |
| `--domain` | `0` | ROS_DOMAIN_ID |
| `--interval` | `2.0` | 폴링 주기 (초) |
| `--warn` | `70` | 경고 임계 온도 (°C) |
| `--crit` | `80` | 위험 임계 온도 (°C) |
| `--no-clear` | off | 터미널 클리어 비활성 |

종료: `Ctrl+C`  
로그: `logs/motor_temp_YYYYMMDD_HHMMSS.csv` 자동 생성

---

## report.py — HTML 리포트 생성

```bash
# 최신 CSV 자동 선택 → 브라우저 자동 오픈
python3 report.py

# 특정 파일 지정
python3 report.py logs/motor_temp_20260609_174812.csv

# 여러 파일 병합
python3 report.py logs/motor_temp_A.csv logs/motor_temp_B.csv

# 출력 경로 지정
python3 report.py -o ~/Desktop/report.html
```

리포트 내용:
- KPI 카드 (샘플 수, 최고온도, WARN/CRIT 횟수)
- 전체 29개 모터 온도 추이 그래프
- 그룹별 차트 (왼다리 / 오른다리 / 허리 / 왼팔 / 오른팔)
- 모터별 통계 테이블 (최저 / 평균 / 최고 / 경고 횟수)

---

## 빠른 시작

```bash
# 1. 터미널 열고 monitoring 폴더로 이동
cd ~/g1_ws/src/g1/monitoring

# 2. 모니터링 시작 (네트워크 인터페이스는 `ip a` 로 확인)
python3 main.py --interface enp4s0

# 3. 로봇 종료 또는 Ctrl+C 후, 결과 리포트 확인
python3 report.py
```
