#!/usr/bin/env python3
"""
G1 Motor Temperature Report Generator
CSV 로그 → HTML 리포트 (Chart.js 그래프 포함)

사용법:
    python3 monitoring/report.py monitoring/logs/motor_temp_*.csv
    python3 monitoring/report.py monitoring/logs/motor_temp_20260609_174450.csv -o report.html
"""

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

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

JOINT_GROUPS = {
    "왼쪽 다리": list(range(0, 6)),
    "오른쪽 다리": list(range(6, 12)),
    "허리": list(range(12, 15)),
    "왼쪽 팔": list(range(15, 22)),
    "오른쪽 팔": list(range(22, 29)),
}

COLORS = [
    "#89b4fa","#a6e3a1","#f38ba8","#f9e2af","#cba6f7",
    "#89dceb","#fab387","#74c7ec","#94e2d5","#eba0ac",
    "#b4befe","#a6e3a1","#f5c2e7","#cdd6f4","#7f849c",
    "#89b4fa","#a6e3a1","#f38ba8","#f9e2af","#cba6f7",
    "#89dceb","#fab387","#74c7ec","#94e2d5","#eba0ac",
    "#b4befe","#a6e3a1","#f5c2e7","#cdd6f4",
]

WARN = 70.0
CRIT = 80.0


def load_csv(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def build_report(rows: list[dict], source: str, warn: float, crit: float) -> str:
    if not rows:
        print("ERROR: CSV에 데이터 없음")
        sys.exit(1)

    timestamps = [r["timestamp"] for r in rows]
    elapsed    = [float(r["elapsed_s"]) for r in rows]

    # 모터별 온도 시계열
    series: dict[str, list[float]] = {
        name: [float(r[name]) for r in rows] for name in JOINT_NAMES
    }

    # 통계
    stats = {}
    for name in JOINT_NAMES:
        vals = series[name]
        stats[name] = {
            "min": min(vals), "max": max(vals),
            "avg": sum(vals) / len(vals),
            "warn_count": sum(1 for v in vals if v >= warn),
            "crit_count": sum(1 for v in vals if v >= crit),
        }

    global_max      = max(stats[n]["max"] for n in JOINT_NAMES)
    global_max_name = max(JOINT_NAMES, key=lambda n: stats[n]["max"])
    duration        = elapsed[-1] if elapsed else 0
    sample_count    = len(rows)
    crit_events     = sum(1 for r in rows if r.get("status") == "CRITICAL")
    warn_events     = sum(1 for r in rows if r.get("status") == "WARNING")

    # Chart.js datasets per group
    def make_datasets(indices):
        ds = []
        for i in indices:
            name = JOINT_NAMES[i]
            ds.append({
                "label": name,
                "data": series[name],
                "borderColor": COLORS[i],
                "backgroundColor": COLORS[i] + "22",
                "borderWidth": 2,
                "pointRadius": 3,
                "tension": 0.3,
            })
        return ds

    group_charts = {}
    for gname, indices in JOINT_GROUPS.items():
        group_charts[gname] = {
            "labels": timestamps,
            "datasets": make_datasets(indices),
        }

    all_chart = {
        "labels": timestamps,
        "datasets": make_datasets(range(29)),
    }

    # 통계 테이블 행 HTML
    stat_rows_html = ""
    sorted_names   = sorted(JOINT_NAMES, key=lambda n: stats[n]["max"], reverse=True)
    for name in sorted_names:
        s    = stats[name]
        flag = ""
        row_class = ""
        if s["crit_count"] > 0:
            flag = '<span class="badge crit">CRITICAL</span>'
            row_class = "row-crit"
        elif s["warn_count"] > 0:
            flag = '<span class="badge warn">WARNING</span>'
            row_class = "row-warn"
        stat_rows_html += f"""
        <tr class="{row_class}">
          <td>{name}</td>
          <td>{s['min']:.1f}</td>
          <td>{s['avg']:.1f}</td>
          <td><strong>{s['max']:.1f}</strong></td>
          <td>{s['warn_count']}</td>
          <td>{s['crit_count']}</td>
          <td>{flag}</td>
        </tr>"""

    # 그룹별 chart div
    group_divs = ""
    group_js   = ""
    for gname, data in group_charts.items():
        cid = gname.replace(" ", "_")
        group_divs += f"""
        <div class="chart-card">
          <h3>{gname}</h3>
          <canvas id="chart_{cid}"></canvas>
        </div>"""
        group_js += f"""
        makeChart('chart_{cid}', {json.dumps(data, ensure_ascii=False)});
        """

    status_color = "#f38ba8" if crit_events > 0 else ("#f9e2af" if warn_events > 0 else "#a6e3a1")
    status_text  = "CRITICAL 발생" if crit_events > 0 else ("WARNING 발생" if warn_events > 0 else "정상")

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>G1 모터 온도 리포트</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js"></script>
  <style>
    :root {{
      --bg:#1e1e2e; --surface:#2a2a3d; --card:#313145; --border:#3b3b55;
      --fg:#cdd6f4; --dim:#7f849c; --accent:#89b4fa;
      --green:#a6e3a1; --red:#f38ba8; --yellow:#f9e2af;
    }}
    *{{box-sizing:border-box;margin:0;padding:0}}
    body{{background:var(--bg);color:var(--fg);font-family:'Segoe UI',system-ui,sans-serif;padding:32px}}
    h1{{font-size:1.8rem;margin-bottom:4px}}
    .sub{{color:var(--dim);font-size:.9rem;margin-bottom:32px}}
    .kpi-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:32px}}
    .kpi{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:18px 20px}}
    .kpi .val{{font-size:2rem;font-weight:700;margin-bottom:4px}}
    .kpi .lbl{{color:var(--dim);font-size:.85rem}}
    h2{{font-size:1.2rem;color:var(--accent);margin:32px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--border)}}
    h3{{font-size:1rem;color:var(--yellow);margin-bottom:10px}}
    table{{width:100%;border-collapse:collapse;font-size:.88rem;margin-bottom:24px}}
    th{{background:var(--card);color:var(--accent);text-align:left;padding:8px 12px;border-bottom:2px solid var(--border)}}
    td{{padding:7px 12px;border-bottom:1px solid var(--border)}}
    tr:hover td{{background:rgba(137,180,250,.05)}}
    .row-crit td{{background:rgba(243,139,168,.08)}}
    .row-warn td{{background:rgba(249,226,175,.06)}}
    .badge{{display:inline-block;padding:2px 8px;border-radius:10px;font-size:.75rem;font-weight:600}}
    .badge.crit{{background:rgba(243,139,168,.2);color:var(--red)}}
    .badge.warn{{background:rgba(249,226,175,.2);color:var(--yellow)}}
    .charts-grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:24px}}
    .chart-card{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:20px}}
    .chart-full{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:20px;margin-bottom:24px}}
    @media(max-width:900px){{.charts-grid{{grid-template-columns:1fr}}}}
    .warn-line{{border-top:1px dashed var(--yellow);position:absolute}}
    footer{{color:var(--dim);font-size:.8rem;margin-top:40px;text-align:center}}
  </style>
</head>
<body>
  <h1>G1 모터 온도 리포트</h1>
  <p class="sub">소스: {source} &nbsp;|&nbsp; 생성: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="val" style="color:var(--accent)">{sample_count}</div>
      <div class="lbl">총 샘플 수</div>
    </div>
    <div class="kpi">
      <div class="val" style="color:var(--dim)">{duration:.0f}s</div>
      <div class="lbl">모니터링 시간</div>
    </div>
    <div class="kpi">
      <div class="val" style="color:{status_color}">{global_max:.1f}°C</div>
      <div class="lbl">최고 온도 ({global_max_name})</div>
    </div>
    <div class="kpi">
      <div class="val" style="color:var(--yellow)">{warn_events}</div>
      <div class="lbl">WARNING 샘플</div>
    </div>
    <div class="kpi">
      <div class="val" style="color:var(--red)">{crit_events}</div>
      <div class="lbl">CRITICAL 샘플</div>
    </div>
    <div class="kpi">
      <div class="val" style="color:{status_color}">{status_text}</div>
      <div class="lbl">최종 상태</div>
    </div>
  </div>

  <h2>전체 모터 온도 추이</h2>
  <div class="chart-full">
    <canvas id="chart_all" height="80"></canvas>
  </div>

  <h2>그룹별 온도 추이</h2>
  <div class="charts-grid">
    {group_divs}
  </div>

  <h2>모터별 통계 (최고온도 내림차순)</h2>
  <table>
    <thead>
      <tr>
        <th>관절</th><th>최저(°C)</th><th>평균(°C)</th><th>최고(°C)</th>
        <th>WARN 횟수</th><th>CRIT 횟수</th><th>상태</th>
      </tr>
    </thead>
    <tbody>{stat_rows_html}</tbody>
  </table>

  <footer>WARN ≥ {warn}°C &nbsp;|&nbsp; CRIT ≥ {crit}°C &nbsp;|&nbsp; G1 Controller — WeGo Robotics</footer>

<script>
const warnLevel = {warn};
const critLevel = {crit};

function makeChart(id, data) {{
  const ctx = document.getElementById(id);
  if (!ctx) return;
  new Chart(ctx, {{
    type: 'line',
    data: data,
    options: {{
      responsive: true,
      animation: false,
      plugins: {{
        legend: {{ labels: {{ color: '#cdd6f4', boxWidth: 12, font: {{ size: 11 }} }} }},
        annotation: {{}}
      }},
      scales: {{
        x: {{
          ticks: {{ color: '#7f849c', maxTicksLimit: 8,
                    callback: (_, i) => data.labels[i]?.slice(11,19) }},
          grid: {{ color: '#3b3b55' }}
        }},
        y: {{
          ticks: {{ color: '#7f849c', callback: v => v + '°C' }},
          grid: {{ color: '#3b3b55' }},
          min: 20,
          afterDataLimits(scale) {{
            scale.max = Math.max(scale.max, critLevel + 5);
          }}
        }}
      }}
    }},
    plugins: [{{
      afterDraw(chart) {{
        const {{ctx, scales: {{y, x}}}} = chart;
        const drawLine = (temp, color, label) => {{
          const yPos = y.getPixelForValue(temp);
          ctx.save();
          ctx.beginPath();
          ctx.moveTo(x.left, yPos);
          ctx.lineTo(x.right, yPos);
          ctx.strokeStyle = color;
          ctx.lineWidth = 1;
          ctx.setLineDash([6, 4]);
          ctx.stroke();
          ctx.fillStyle = color;
          ctx.font = '11px Segoe UI';
          ctx.fillText(label, x.right - 60, yPos - 4);
          ctx.restore();
        }};
        drawLine(warnLevel, '#f9e2af', 'WARN ' + warnLevel + '°C');
        drawLine(critLevel, '#f38ba8', 'CRIT ' + critLevel + '°C');
      }}
    }}]
  }});
}}

makeChart('chart_all', {json.dumps(all_chart, ensure_ascii=False)});
{group_js}
</script>
</body>
</html>"""


LOG_DIR = Path(__file__).parent / "logs"


def find_latest_csv() -> Path:
    csvs = sorted(LOG_DIR.glob("motor_temp_*.csv"))
    if not csvs:
        print(f"ERROR: {LOG_DIR} 에 CSV 없음. 먼저 test.py 실행하세요.")
        sys.exit(1)
    return csvs[-1]


def main():
    parser = argparse.ArgumentParser(description="G1 motor temp CSV → HTML report")
    parser.add_argument("csv", nargs="*", help="CSV log file(s) (생략 시 최신 파일 자동 선택)")
    parser.add_argument("-o", "--output", default=None, help="output HTML path")
    parser.add_argument("--warn", type=float, default=WARN)
    parser.add_argument("--crit", type=float, default=CRIT)
    args = parser.parse_args()

    if args.csv:
        csv_files = args.csv
    else:
        latest = find_latest_csv()
        print(f"[report] 최신 CSV 사용: {latest.name}")
        csv_files = [str(latest)]

    all_rows = []
    for p in sorted(csv_files):
        all_rows.extend(load_csv(Path(p)))

    if not all_rows:
        print("ERROR: 데이터 없음")
        sys.exit(1)

    source = ", ".join(Path(p).name for p in csv_files)
    html   = build_report(all_rows, source, args.warn, args.crit)

    if args.output:
        out = Path(args.output)
    else:
        first = Path(csv_files[0])
        out   = first.parent / first.with_suffix(".html").name

    out.write_text(html, encoding="utf-8")
    print(f"Report → {out}")
    import subprocess
    subprocess.Popen(["xdg-open", str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
