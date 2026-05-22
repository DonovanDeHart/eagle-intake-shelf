"""Generic background worker so runner calls never block the Qt UI thread."""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    """Runs a callable on a background thread; emits succeeded/failed."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[..., Any], *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as e:  # surface to UI, never crash silently
            self.failed.emit(str(e))
        else:
            self.succeeded.emit(result)
