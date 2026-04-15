"""
Joint Control Panel - Real-time joint monitoring + individual joint angle control.
Debug mode only. Uses rt/lowstate (read) and rt/lowcmd (write).
"""

import math
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from ..g1_service import G1Service, JOINT_NAMES, JOINT_GROUPS, G1_NUM_MOTOR


class JointControlPanel(ttk.LabelFrame):
    def __init__(self, parent):
        super().__init__(parent, text="관절 제어 (디버그 모드 전용)", padding=10)
        self._svc = G1Service()
        self._joint_widgets = {}  # {idx: {current, speed, torque, target_entry}}
        self._control_active = False
        self._build_ui()
        self._poll_state()

    def _build_ui(self):
        # -- Top toolbar --
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 8))

        ttk.Label(toolbar, text="이동 시간:").pack(side="left")
        self._duration_var = tk.DoubleVar(value=3.0)
        dur_scale = ttk.Scale(toolbar, from_=0.5, to=10.0, variable=self._duration_var, orient="horizontal", length=120)
        dur_scale.pack(side="left", padx=5)
        self._dur_label = ttk.Label(toolbar, text="3.0s", width=5)
        self._dur_label.pack(side="left")
        dur_scale.bind("<Motion>", lambda _: self._dur_label.config(text=f"{self._duration_var.get():.1f}s"))

        ttk.Button(toolbar, text="제로 포지션", command=self._zero_all).pack(side="right", padx=2)
        ttk.Button(toolbar, text="전체 적용", command=self._apply_all).pack(side="right", padx=2)
        ttk.Button(toolbar, text="현재값 복사", command=self._copy_current).pack(side="right", padx=2)

        # Start/stop control
        self._ctrl_btn = ttk.Button(toolbar, text="제어 시작", command=self._toggle_control)
        self._ctrl_btn.pack(side="right", padx=(0, 10))

        # -- Sin motion toolbar --
        sin_bar = ttk.LabelFrame(self, text="진자운동", padding=5)
        sin_bar.pack(fill="x", pady=(0, 8))

        sin_left = ttk.Frame(sin_bar)
        sin_left.pack(side="left")

        ttk.Label(sin_left, text="관절:").grid(row=0, column=0, padx=2)
        self._sin_joint_var = tk.StringVar()
        self._sin_joint_combo = ttk.Combobox(
            sin_left, textvariable=self._sin_joint_var, width=18, state="readonly",
            values=[f"{i}: {JOINT_NAMES[i]}" for i in range(G1_NUM_MOTOR)],
        )
        self._sin_joint_combo.grid(row=0, column=1, padx=2)
        self._sin_joint_combo.current(0)

        ttk.Label(sin_left, text="진폭(°):").grid(row=0, column=2, padx=(10, 2))
        self._sin_amp_var = tk.DoubleVar(value=10.0)
        sin_amp_scale = ttk.Scale(sin_left, from_=1.0, to=45.0, variable=self._sin_amp_var, orient="horizontal", length=100)
        sin_amp_scale.grid(row=0, column=3, padx=2)
        self._sin_amp_label = ttk.Label(sin_left, text="10.0°", width=6)
        self._sin_amp_label.grid(row=0, column=4, padx=2)
        sin_amp_scale.bind("<Motion>", lambda _: self._sin_amp_label.config(text=f"{self._sin_amp_var.get():.1f}°"))

        ttk.Label(sin_left, text="주파수(Hz):").grid(row=0, column=5, padx=(10, 2))
        self._sin_freq_var = tk.DoubleVar(value=0.5)
        sin_freq_scale = ttk.Scale(sin_left, from_=0.1, to=3.0, variable=self._sin_freq_var, orient="horizontal", length=100)
        sin_freq_scale.grid(row=0, column=6, padx=2)
        self._sin_freq_label = ttk.Label(sin_left, text="0.5Hz", width=6)
        self._sin_freq_label.grid(row=0, column=7, padx=2)
        sin_freq_scale.bind("<Motion>", lambda _: self._sin_freq_label.config(text=f"{self._sin_freq_var.get():.2f}Hz"))

        sin_right = ttk.Frame(sin_bar)
        sin_right.pack(side="right")

        self._sin_start_btn = ttk.Button(sin_right, text="시작", command=self._start_sin)
        self._sin_start_btn.pack(side="left", padx=2)
        self._sin_stop_btn = ttk.Button(sin_right, text="정지", command=self._stop_sin)
        self._sin_stop_btn.pack(side="left", padx=2)
        ttk.Button(sin_right, text="전체 정지", command=self._stop_all_sin).pack(side="left", padx=2)

        # -- Body-layout joint table --
        container = ttk.Frame(self)
        container.pack(fill="both", expand=True)

        canvas = tk.Canvas(container, highlightthickness=0, bg="#1e1e2e")
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        self._scroll_frame = ttk.Frame(canvas)

        self._scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self._scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _on_linux_scroll(event):
            if event.num == 4:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5:
                canvas.yview_scroll(1, "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        canvas.bind_all("<Button-4>", _on_linux_scroll)
        canvas.bind_all("<Button-5>", _on_linux_scroll)

        self._build_joint_table()

    # Column definitions: (header, key, width)
    _MONITOR_COLS = [
        ("q(°)", "q", 7),
        ("dq", "dq", 7),
        ("ddq", "ddq", 7),
        ("tau", "tau", 7),
        ("temp", "temp", 5),
        ("vol", "vol", 5),
    ]

    def _build_group(self, parent, group_name, indices):
        """Build a single joint group panel with full motor state info."""
        group = ttk.LabelFrame(parent, text=group_name, padding=4)

        # Column headers
        headers = ["관절명"] + [c[0] for c in self._MONITOR_COLS] + ["목표(°)", ""]
        widths = [13] + [c[2] for c in self._MONITOR_COLS] + [7, 3]
        for j, (text, w) in enumerate(zip(headers, widths)):
            anchor = "w" if j == 0 else "e"
            ttk.Label(group, text=text, width=w, anchor=anchor,
                      font=("Segoe UI", 8)).grid(row=0, column=j, padx=1)

        for r, idx in enumerate(indices, start=1):
            c = 0
            name_lbl = ttk.Label(group, text=JOINT_NAMES[idx], width=13, anchor="w",
                                 font=("Segoe UI", 9))
            name_lbl.grid(row=r, column=c, padx=1, sticky="w")
            c += 1

            monitor_labels = {}
            for _, key, w in self._MONITOR_COLS:
                lbl = ttk.Label(group, text="---", width=w, anchor="e",
                                font=("Consolas", 8))
                lbl.grid(row=r, column=c, padx=1)
                monitor_labels[key] = lbl
                c += 1

            target_var = tk.StringVar(value="0.0")
            target_entry = ttk.Entry(group, textvariable=target_var, width=7, justify="right")
            target_entry.grid(row=r, column=c, padx=1)
            c += 1

            move_btn = ttk.Button(
                group, text="Go", width=3,
                command=lambda i=idx, v=target_var: self._move_single(i, v),
            )
            move_btn.grid(row=r, column=c, padx=1)

            self._joint_widgets[idx] = {
                "monitors": monitor_labels,
                "target_var": target_var,
                "entry": target_entry,
                "btn": move_btn,
            }

        return group

    def _build_joint_table(self):
        frame = self._scroll_frame

        # Row 0: Arms  (Right | Left) — from robot's perspective
        arm_row = ttk.Frame(frame)
        arm_row.pack(fill="x", pady=(4, 2))
        right_arm = self._build_group(arm_row, "오른팔", JOINT_GROUPS["오른팔"])
        right_arm.pack(side="left", fill="both", expand=True, padx=(0, 4))
        left_arm = self._build_group(arm_row, "왼팔", JOINT_GROUPS["왼팔"])
        left_arm.pack(side="left", fill="both", expand=True)

        # Row 1: Waist (center)
        waist_row = ttk.Frame(frame)
        waist_row.pack(fill="x", pady=2)
        # spacer left
        ttk.Frame(waist_row).pack(side="left", fill="both", expand=True)
        waist = self._build_group(waist_row, "허리", JOINT_GROUPS["허리"])
        waist.pack(side="left", padx=4)
        # spacer right
        ttk.Frame(waist_row).pack(side="left", fill="both", expand=True)

        # Row 2: Legs  (Right | Left)
        leg_row = ttk.Frame(frame)
        leg_row.pack(fill="x", pady=(2, 4))
        right_leg = self._build_group(leg_row, "오른다리", JOINT_GROUPS["오른다리"])
        right_leg.pack(side="left", fill="both", expand=True, padx=(0, 4))
        left_leg = self._build_group(leg_row, "왼다리", JOINT_GROUPS["왼다리"])
        left_leg.pack(side="left", fill="both", expand=True)

    # -- Polling --

    def _poll_state(self):
        ls = self._svc.low_state
        if ls is not None:
            for idx in range(G1_NUM_MOTOR):
                w = self._joint_widgets.get(idx)
                if w is None:
                    continue
                m = ls.motor_state[idx]
                mon = w["monitors"]
                mon["q"].config(text=f"{math.degrees(m.q):+.1f}")
                mon["dq"].config(text=f"{m.dq:+.2f}")
                mon["ddq"].config(text=f"{m.ddq:+.1f}")
                mon["tau"].config(text=f"{m.tau_est:+.2f}")
                mon["temp"].config(text=f"{m.temperature[0]}")
                mon["vol"].config(text=f"{m.vol:.1f}")

        # Sync UI if control was stopped externally (e.g. AI mode switch)
        if self._control_active and self._svc._control_thread is None:
            self._control_active = False
            self._ctrl_btn.config(text="제어 시작")

        # Enable/disable controls based on control state
        state = "normal" if self._control_active else "disabled"
        for idx, w in self._joint_widgets.items():
            w["entry"].config(state=state)
            w["btn"].config(state=state)

        self.after(200, self._poll_state)

    # -- Control toggle --

    def _toggle_control(self):
        if not self._control_active:
            mode = self._svc.check_mode()
            if mode:
                messagebox.showwarning(
                    "모드 확인",
                    f"현재 '{mode}' 모드입니다.\n관절 제어는 디버그 모드에서만 가능합니다.\n먼저 디버그 모드로 전환하세요."
                )
                return

            ok = messagebox.askyesno(
                "관절 제어 시작",
                "저수준 관절 제어를 시작합니다.\n"
                "크레인이 체결되어 있는지 확인하세요.\n\n시작하시겠습니까?"
            )
            if not ok:
                return

            self._ctrl_btn.config(state="disabled", text="시작 중...")
            threading.Thread(target=self._do_start_control, daemon=True).start()
        else:
            self._svc.stop_joint_control()
            self._control_active = False
            self._ctrl_btn.config(text="제어 시작")

    def _do_start_control(self):
        self._svc.start_joint_control()
        success = self._svc._control_thread is not None
        self.after(0, lambda: self._on_control_started(success))

    def _on_control_started(self, success):
        if success:
            self._control_active = True
            self._ctrl_btn.config(state="normal", text="제어 중지")
            self._fill_initial_targets()
        else:
            self._ctrl_btn.config(state="normal", text="제어 시작")

    def _fill_initial_targets(self):
        initial = getattr(self._svc, '_joint_initial', None)
        if initial is None:
            return
        for idx, w in self._joint_widgets.items():
            deg = math.degrees(initial[idx])
            w["target_var"].set(f"{deg:.1f}")

    # -- Actions --

    def _move_single(self, joint_idx, target_var):
        try:
            deg = float(target_var.get())
        except ValueError:
            messagebox.showwarning("입력 오류", "유효한 각도(숫자)를 입력하세요.")
            return
        duration = self._duration_var.get()
        self._svc.set_joint_target(joint_idx, deg, duration)

    def _apply_all(self):
        if not self._control_active:
            messagebox.showinfo("알림", "먼저 '제어 시작' 버튼을 눌러주세요.")
            return
        duration = self._duration_var.get()
        targets = {}
        for idx, w in self._joint_widgets.items():
            try:
                deg = float(w["target_var"].get())
                targets[idx] = deg
            except ValueError:
                continue
        if targets:
            self._svc.set_all_joint_targets(targets, duration)

    def _copy_current(self):
        ls = self._svc.low_state
        if ls is None:
            return
        for idx, w in self._joint_widgets.items():
            deg = math.degrees(ls.motor_state[idx].q)
            w["target_var"].set(f"{deg:.1f}")

    def _zero_all(self):
        if not self._control_active:
            messagebox.showinfo("알림", "먼저 '제어 시작' 버튼을 눌러주세요.")
            return
        initial = getattr(self._svc, '_joint_initial', None)
        if initial is None:
            return
        ok = messagebox.askyesno("초기 포지션", "모든 관절을 초기 위치로 이동합니다.\n계속하시겠습니까?")
        if not ok:
            return
        duration = self._duration_var.get()
        targets = {i: math.degrees(initial[i]) for i in range(G1_NUM_MOTOR)}
        self._svc.set_all_joint_targets(targets, duration)
        for idx, w in self._joint_widgets.items():
            w["target_var"].set(f"{targets[idx]:.1f}")

    # -- Sin motion actions --

    def _get_sin_joint_idx(self) -> int:
        text = self._sin_joint_var.get()
        return int(text.split(":")[0])

    def _start_sin(self):
        if not self._control_active:
            messagebox.showinfo("알림", "먼저 '제어 시작' 버튼을 눌러주세요.")
            return
        idx = self._get_sin_joint_idx()
        amp = self._sin_amp_var.get()
        freq = self._sin_freq_var.get()
        self._svc.start_sin_motion(idx, amp, freq)

    def _stop_sin(self):
        idx = self._get_sin_joint_idx()
        self._svc.stop_sin_motion(idx)

    def _stop_all_sin(self):
        self._svc.stop_all_sin_motion()
