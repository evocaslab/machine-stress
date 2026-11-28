"""A plain lock file so two stress runs never overlap (released by the kernel when the process dies)."""

import fcntl
import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import final


@final
class LockHeldError(Exception):
    """Another stress run holds the lock."""

    def __init__(self, path: Path, holder: str) -> None:
        super().__init__(f"another run holds {path} (pid {holder})")
        self.holder = holder


def _holder(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


@contextmanager
def acquire(path: Path) -> Generator[None]:
    """Hold the exclusive lock at PATH for the block; raise LockHeldError when someone else has it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LockHeldError(path, _holder(path)) from None
        _ = os.ftruncate(fd, 0)
        _ = os.write(fd, f"{os.getpid()}\n".encode())
        yield
    finally:
        os.close(fd)  # closing drops the flock


def is_held(path: Path) -> bool:
    """Return True when another process holds the lock at PATH (looks only, takes nothing for long)."""
    if not path.exists():
        return False
    try:
        with acquire(path):
            return False
    except LockHeldError:
        return True
