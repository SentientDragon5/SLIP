"""
SLIP Temporary Diagnostic Logger: Appends timestamped lines to slip_debug.log in the working directory.
Used to trace the heightmap grayscale investigation end-to-end. Remove once the root cause is confirmed.
"""

import os
import time

_LOG_PATH = os.path.join(os.getcwd(), "slip_debug.log")


def debug_log(message: str):
    """Append a single timestamped diagnostic line; never raises."""
    try:
        with open(_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%H:%M:%S')}] {message}\n")
    except OSError:
        pass
