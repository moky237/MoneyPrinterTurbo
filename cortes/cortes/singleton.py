"""Trava de instância única por arquivo (Windows e POSIX), sem dependência extra.

O sistema operacional solta a trava se o processo morrer (msvcrt/fcntl), então não sobra trava "presa".
"""
from __future__ import annotations

import os
from pathlib import Path

from .config import get_settings


class SingleInstance:
    def __init__(self, name: str, base: Path | None = None):
        d = Path(base or get_settings().data_dir) / "locks"
        d.mkdir(parents=True, exist_ok=True)
        self.path = d / f"{name}.lock"
        self.fh = None

    def __enter__(self) -> bool:
        self.fh = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.fh.close()
            self.fh = None
            return False
        return True

    def __exit__(self, *exc) -> None:
        if self.fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
        finally:
            self.fh.close()
            self.fh = None
