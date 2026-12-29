#!/usr/bin/env python3
"""Write partial staging, then keep a descendant active until the caller cancels."""

import fcntl
from pathlib import Path
import signal
import subprocess
import sys
import time


def hold_lock(lock):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    with lock.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        lock.with_suffix(".started").touch()
        time.sleep(5)


if len(sys.argv) == 3 and sys.argv[1] == "--hold":
    hold_lock(Path(sys.argv[2]))
elif len(sys.argv) == 3 and sys.argv[1] == "--unlocked":
    with Path(sys.argv[2]).open() as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
else:
    source = Path(sys.argv[sys.argv.index("-i") + 1].removeprefix("file:"))
    staged = Path(sys.argv[-1].removeprefix("file:"))
    staged.write_bytes(b"partial remux")
    child = subprocess.Popen([sys.executable, __file__, "--hold", str(source.with_suffix(".lock"))])
    try:
        child.wait(timeout=6)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
