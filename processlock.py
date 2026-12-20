"""OS-level worker mutex. Automatically released on process exit/crash."""
from contextlib import contextmanager
import os
from pathlib import Path

@contextmanager
def worker_lock(path):
    p=Path(path)
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('a+b') as f:
        # msvcrt locks bytes, so ensure a byte exists.
        if p.stat().st_size==0:
            f.write(b'0');f.flush()
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('An office worker is already running. Stop it before starting another.') from exc
        try:
            yield
        finally:
            f.seek(0)
            if os.name=='nt':
                msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:
                fcntl.flock(f.fileno(),fcntl.LOCK_UN)
