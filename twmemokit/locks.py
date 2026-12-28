"""One writer at a time on the fact-check reports, across sessions and tools.

A site that keeps its data in several places adds `before_save` and `after_save` functions (twmemokit/ext.py): they
run while the lock is held, e.g. to fetch the newest data first and pass the saved data on afterwards. A
`before_save` that raises stops the save before anything is written.
"""
from __future__ import annotations
import fcntl
from contextlib import contextmanager
from pathlib import Path

from twmemokit import ext, paths

SAVE_LOCK = paths.FACTCHECKS / ".save.lock"


@contextmanager
def save_lock(lock_path: Path = SAVE_LOCK):
    """One `factcheck_cli save` (or report-editing tool) at a time across sessions (they share policies.json)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        ours = Path(lock_path).resolve() == SAVE_LOCK.resolve()    # a test's or a copy's own lock file: no hooks
        for fn in ext.hooks("before_save") if ours else ():
            fn()
        yield
        for fn in ext.hooks("after_save") if ours else ():         # not after an error: nothing complete to pass on
            fn()
