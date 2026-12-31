#!/usr/bin/env python3
"""Stand in for ffmpeg: keep a descendant active until the caller cancels."""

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
    # The image sits in a staging directory beside the destination.
    image = Path(sys.argv[sys.argv.index("-i") + 1].removeprefix("file:"))
    lock = image.parent.parent / "source.lock"
    child = subprocess.Popen([sys.executable, __file__, "--hold", str(lock)])
    try:
        child.wait(timeout=6)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
