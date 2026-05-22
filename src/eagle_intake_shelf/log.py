"""Local app logging for Eagle Intake Shelf (separate from Eagle audit logs)."""
from __future__ import annotations

import logging
import os
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]  # .../EagleIntakeShelf
_LOG_DIR = _REPO_ROOT / "logs"
_CONFIGURED = False


def get_logger(name: str = "eagle_intake_shelf") -> logging.Logger:
    """Return the app logger, configuring a file + console handler once."""
    global _CONFIGURED
    logger = logging.getLogger("eagle_intake_shelf")
    if not _CONFIGURED:
        logger.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

        console = logging.StreamHandler()
        console.setFormatter(fmt)
        logger.addHandler(console)

        try:
            os.makedirs(_LOG_DIR, exist_ok=True)
            file_handler = logging.FileHandler(_LOG_DIR / "shelf.log", encoding="utf-8")
            file_handler.setFormatter(fmt)
            logger.addHandler(file_handler)
        except OSError:
            # File logging is best-effort; console still works.
            pass

        _CONFIGURED = True
    return logger.getChild(name) if name != "eagle_intake_shelf" else logger
