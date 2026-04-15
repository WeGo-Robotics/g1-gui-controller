"""
Connection Frame - Network interface selection + ROS_DOMAIN_ID setting.
Shown at app startup before the main control panel.
"""

import os
import json
import tkinter as tk
from tkinter import ttk, messagebox
import psutil

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")


def _load_config() -> dict:
    try:
        with open(CONFIG_PATH, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_config(data: dict):
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass


def _get_interfaces() -> dict:
    """Return {interface_name: ip_address} for all network interfaces."""
    result = {}
    for name, addrs in psutil.net_if_addrs().items():
        for addr in addrs:
            if addr.family.name == "AF_INET":
                result[name] = addr.address
                break
        else:
            result[name] = "N/A"
    return result


class ConnectionFrame(ttk.Frame):
    def __init__(self, parent, on_connect, on_skip=None):
        """
        Args:
            parent: tk root or parent widget
            on_connect: callback(interface: str, domain_id: int) called on successful connect
            on_skip: callback() called when user skips connection (debug mode)
        """
        super().__init__(parent, padding=20)
        self._on_connect = on_connect
        self._on_skip = on_skip
        self._interfaces = _get_interfaces()
        self._config = _load_config()

        self._build_ui()

    def _build_ui(self):
        title = ttk.Label(self, text="G1 Controller - 연결 설정", font=("", 16, "bold"))
        title.pack(pady=(0, 20))

        # -- Network interface --
        if_frame = ttk.LabelFrame(self, text="네트워크 인터페이스", padding=10)
        if_frame.pack(fill="x", pady=(0, 10))

        self._if_var = tk.StringVar()
        if_names = list(self._interfaces.keys())
        saved_if = self._config.get("interface", "")
        if saved_if and saved_if in if_names:
            self._if_var.set(saved_if)
        elif if_names:
            self._if_var.set(if_names[0])

        self._if_combo = ttk.Combobox(if_frame, textvariable=self._if_var, values=if_names, width=25)
        self._if_combo.pack(side="left", padx=(0, 10))
        self._if_combo.bind("<<ComboboxSelected>>", self._on_if_changed)
        self._if_combo.bind("<KeyRelease>", self._on_if_changed)

        self._ip_label = ttk.Label(if_frame, text="", foreground="gray")
        self._ip_label.pack(side="left")

        self._update_ip_display()

        # -- ROS_DOMAIN_ID --
        domain_frame = ttk.LabelFrame(self, text="ROS_DOMAIN_ID", padding=10)
        domain_frame.pack(fill="x", pady=(0, 10))

        current_domain = os.environ.get("ROS_DOMAIN_ID", "0")
        saved_domain = self._config.get("domain_id", current_domain)

        self._domain_var = tk.IntVar(value=int(saved_domain))
        self._domain_spin = ttk.Spinbox(
            domain_frame, from_=0, to=232, textvariable=self._domain_var, width=6
        )
        self._domain_spin.pack(side="left", padx=(0, 10))

        self._domain_info = ttk.Label(
            domain_frame, text=f"(현재 환경변수: {current_domain})", foreground="gray"
        )
        self._domain_info.pack(side="left")

        # -- Connect buttons --
        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=20)

        self._connect_btn = ttk.Button(btn_frame, text="연결", command=self._do_connect)
        self._connect_btn.pack(side="left", padx=(0, 10))

        self._skip_btn = ttk.Button(btn_frame, text="연결 건너뛰기", command=self._do_skip)
        self._skip_btn.pack(side="left")

    def _on_if_changed(self, _event=None):
        self._update_ip_display()

    def _update_ip_display(self):
        name = self._if_var.get()
        ip = self._interfaces.get(name, "")
        self._ip_label.config(text=f"IP: {ip}" if ip else "")

    def _do_connect(self):
        interface = self._if_var.get().strip()
        if not interface:
            messagebox.showwarning("경고", "네트워크 인터페이스를 선택하세요.")
            return

        domain_id = self._domain_var.get()

        _save_config({"interface": interface, "domain_id": domain_id})

        self._connect_btn.config(state="disabled", text="연결 중...")
        self.update_idletasks()

        try:
            self._on_connect(interface, domain_id)
        except Exception as e:
            messagebox.showerror("연결 실패", str(e))
            self._connect_btn.config(state="normal", text="연결")

    def _do_skip(self):
        if self._on_skip:
            self._on_skip()
