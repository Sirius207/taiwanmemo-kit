"""One writer at a time on the fact-check reports, across sessions and tools."""
from __future__ import annotations
import fcntl
from contextlib import contextmanager
from pathlib import Path

from twmemokit import paths

SAVE_LOCK = paths.FACTCHECKS / ".save.lock"


@contextmanager
def save_lock(lock_path: Path = SAVE_LOCK):
    """One `factcheck_cli save` (or report-editing tool) at a time across sessions (they share policies.json)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        yield
