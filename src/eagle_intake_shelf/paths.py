"""
Path guard for Eagle Intake Shelf.

Mirrors the Eagle Import Runner's `assert_safe_path` so the UI rejects any path that
touches Eagle `.library` internals *before* it ever reaches the runner. The runner
enforces the same guard independently — this is defense in depth, not a replacement.
"""
from __future__ import annotations

import os
import re

# Same patterns as EagleImportRunner/config.py FORBIDDEN_PATH_PATTERNS.
_FORBIDDEN_PATTERNS = [
    re.compile(r"[A-Za-z]:\\Eagle\\.*\.library", re.IGNORECASE),
    re.compile(r"[A-Za-z]:/Eagle/.*\.library", re.IGNORECASE),
]


class UnsafePathError(ValueError):
    """Raised when a path targets Eagle library internals."""


def is_safe_path(path: str) -> bool:
    """Return True if the path does not touch any `*.library` internals."""
    normalized = os.path.normpath(path)
    for pattern in _FORBIDDEN_PATTERNS:
        if pattern.search(normalized) or pattern.search(path):
            return False
    return True


def assert_safe_path(path: str) -> None:
    """Raise UnsafePathError if the path touches Eagle `.library` internals."""
    if not is_safe_path(path):
        raise UnsafePathError(
            f"BLOCKED: '{path}' targets Eagle library internals (*.library). "
            "Direct access to the Eagle library is prohibited."
        )
