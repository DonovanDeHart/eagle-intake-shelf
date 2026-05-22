"""Single-instance guard for Eagle Intake Shelf."""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import sys
import tempfile
from pathlib import Path
from typing import Callable

MUTEX_NAME = "Global\\EagleIntakeShelfV1"
ERROR_ALREADY_EXISTS = 183
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def default_lock_path() -> Path:
    return Path(tempfile.gettempdir()) / "EagleIntakeShelfV1.lock"


def _process_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [
            ctypes.wintypes.DWORD,
            ctypes.wintypes.BOOL,
            ctypes.wintypes.DWORD,
        ]
        kernel32.OpenProcess.restype = ctypes.wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


class LockFileGuard:
    """Exclusive lock-file fallback with stale PID recovery."""

    def __init__(
        self,
        path: Path,
        *,
        process_exists: Callable[[int], bool] = _process_exists,
    ):
        self.path = Path(path)
        self._process_exists = process_exists
        self._acquired = False

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and not self._is_stale():
            return False
        try:
            fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if not self._is_stale():
                return False
            try:
                self.path.unlink()
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except OSError:
                return False
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        self._acquired = True
        return True

    def release(self) -> None:
        if not self._acquired:
            return
        try:
            if self.path.read_text(encoding="utf-8") == str(os.getpid()):
                self.path.unlink()
        except OSError:
            pass
        self._acquired = False

    def _is_stale(self) -> bool:
        try:
            raw = self.path.read_text(encoding="utf-8").strip()
            pid = int(raw)
        except (OSError, ValueError):
            return True
        return not self._process_exists(pid)


class WindowsMutexGuard:
    """Named mutex guard. Windows releases it automatically on process exit."""

    def __init__(self, name: str = MUTEX_NAME):
        self.name = name
        self._handle = None

    def acquire(self) -> bool:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [
            ctypes.wintypes.LPVOID,
            ctypes.wintypes.BOOL,
            ctypes.wintypes.LPCWSTR,
        ]
        kernel32.CreateMutexW.restype = ctypes.wintypes.HANDLE
        handle = kernel32.CreateMutexW(None, False, self.name)
        if not handle:
            return False
        self._handle = handle
        return ctypes.get_last_error() != ERROR_ALREADY_EXISTS

    def release(self) -> None:
        if not self._handle:
            return
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
        kernel32.CloseHandle(self._handle)
        self._handle = None


class SingleInstanceGuard:
    """Use a named mutex on Windows, with lock-file fallback elsewhere."""

    def __init__(self):
        if sys.platform == "win32":
            self._guard = WindowsMutexGuard()
        else:
            self._guard = LockFileGuard(default_lock_path())

    def acquire(self) -> bool:
        return self._guard.acquire()

    def release(self) -> None:
        self._guard.release()
