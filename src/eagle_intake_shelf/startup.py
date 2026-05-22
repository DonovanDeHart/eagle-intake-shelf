"""
'Run at startup' support (Windows).

Creates or removes a small launcher in the user's Startup folder. We use a `.cmd`
(not a binary shortcut) so it is transparent and trivially reversible. This only touches
the user's own Startup folder — never Eagle or any `.library`.
"""
from __future__ import annotations

import os
from pathlib import Path

from .log import get_logger

log = get_logger("startup")

_LAUNCHER_NAME = "EagleIntakeShelf.cmd"
_REPO_ROOT = Path(__file__).resolve().parents[2]  # .../EagleIntakeShelf


def _startup_dir() -> Path | None:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _launcher_path() -> Path | None:
    d = _startup_dir()
    return (d / _LAUNCHER_NAME) if d else None


def is_enabled() -> bool:
    p = _launcher_path()
    return bool(p and p.exists())


def set_enabled(enabled: bool) -> bool:
    """Create/remove the Startup launcher. Returns True on success (best-effort)."""
    p = _launcher_path()
    if p is None:
        log.warning("No APPDATA; cannot manage startup launcher.")
        return False
    try:
        if enabled:
            p.parent.mkdir(parents=True, exist_ok=True)
            src = _REPO_ROOT / "src"
            content = (
                "@echo off\r\n"
                f'set PYTHONPATH={src}\r\n'
                'start "" pythonw.exe -m eagle_intake_shelf\r\n'
            )
            p.write_text(content, encoding="utf-8")
            log.info("Startup launcher created: %s", p)
        else:
            if p.exists():
                p.unlink()
                log.info("Startup launcher removed: %s", p)
        return True
    except OSError as e:
        log.warning("Could not update startup launcher: %s", e)
        return False
