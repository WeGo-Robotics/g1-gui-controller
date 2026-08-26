"""
File logging for the GUI, so a running session can be inspected live.

Everything G1Service logs goes here, plus a 1Hz state snapshot and full
tracebacks from background worker threads (which otherwise die silently).

    tail -f gui/logs/g1_gui.log
"""

import os
import threading
import traceback
from datetime import datetime

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
LOG_PATH = os.path.join(LOG_DIR, "g1_gui.log")

_lock = threading.Lock()
_file = None


def init(reset: bool = True):
    """Open the log file. reset=True starts a fresh file each run."""
    global _file
    os.makedirs(LOG_DIR, exist_ok=True)
    with _lock:
        if _file is not None:
            return
        _file = open(LOG_PATH, "w" if reset else "a", buffering=1)
    log("LOG", f"session started, pid={os.getpid()}")


def log(tag: str, msg: str = ""):
    line = "%s [%-9s] %s" % (
        datetime.now().strftime("%H:%M:%S.%f")[:-3], tag, msg
    )
    with _lock:
        if _file is not None:
            _file.write(line + "\n")


def exception(tag: str, exc: BaseException):
    log(tag, f"EXCEPTION {type(exc).__name__}: {exc}")
    for line in traceback.format_exc().rstrip().splitlines():
        log(tag, "  " + line)


def guard(tag: str, func, *args, **kwargs):
    """Run func, logging any exception instead of letting a thread die mute."""
    try:
        return func(*args, **kwargs)
    except BaseException as e:            # noqa: BLE001 - diagnostics
        exception(tag, e)
        return None


def run_guarded(tag: str, func, *args, **kwargs) -> threading.Thread:
    t = threading.Thread(
        target=guard, args=(tag, func) + args, kwargs=kwargs, daemon=True
    )
    t.start()
    return t
