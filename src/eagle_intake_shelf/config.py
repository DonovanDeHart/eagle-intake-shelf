"""Configuration loading for Eagle Intake Shelf.

Loads `config/shelf_config.json` if present, otherwise falls back to
`config/shelf_config.example.json`, otherwise to built-in defaults.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

_REPO_ROOT = Path(__file__).resolve().parents[2]  # .../EagleIntakeShelf
_CONFIG_DIR = _REPO_ROOT / "config"

DEFAULTS = {
    "window": {"width": 390, "height": 610, "last_x": None, "last_y": None,
               "always_on_top": True},
    "hotkey": "ctrl+alt+e",
    "inbox_root": "B:/AI/Staging/Eagle_Inbox",
    "runner_dir": "B:/AI/Tools/EagleImportRunner",
    "expected_count": 346,
    "folder_recurse_depth": 1,
    "live_writes_enabled": False,
    "live_pilot_enabled": False,
    "live_pilot_proposal_id": "",
    "live_pilot_continuation_enabled": False,
    "live_pilot_continuation_proposal_id": "",
    # UX / settings
    "theme": "Solid Modern",
    "run_at_startup": False,
    "close_when_empty": False,
    "save_when_closed": True,
    "default_view_mode": "grid",   # "grid" | "list"
    "show_developer_paths": False,
}


@dataclass
class ShelfConfig:
    window: dict = field(default_factory=lambda: dict(DEFAULTS["window"]))
    hotkey: str = DEFAULTS["hotkey"]
    inbox_root: str = DEFAULTS["inbox_root"]
    runner_dir: str = DEFAULTS["runner_dir"]
    expected_count: int = DEFAULTS["expected_count"]
    folder_recurse_depth: int = DEFAULTS["folder_recurse_depth"]
    live_writes_enabled: bool = DEFAULTS["live_writes_enabled"]
    live_pilot_enabled: bool = DEFAULTS["live_pilot_enabled"]
    live_pilot_proposal_id: str = DEFAULTS["live_pilot_proposal_id"]
    live_pilot_continuation_enabled: bool = DEFAULTS["live_pilot_continuation_enabled"]
    live_pilot_continuation_proposal_id: str = DEFAULTS["live_pilot_continuation_proposal_id"]
    theme: str = DEFAULTS["theme"]
    run_at_startup: bool = DEFAULTS["run_at_startup"]
    close_when_empty: bool = DEFAULTS["close_when_empty"]
    save_when_closed: bool = DEFAULTS["save_when_closed"]
    default_view_mode: str = DEFAULTS["default_view_mode"]
    show_developer_paths: bool = DEFAULTS["show_developer_paths"]
    _source_path: Optional[str] = None

    @classmethod
    def load(cls) -> "ShelfConfig":
        for name in ("shelf_config.json", "shelf_config.example.json"):
            path = _CONFIG_DIR / name
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                raw.pop("_comment", None)
                merged = {**DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS}}
                cfg = cls(**merged)
                cfg._source_path = str(path)
                return cfg
        return cls()

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if not k.startswith("_")}

    def save(self) -> None:
        """Persist the full config to shelf_config.json (best-effort)."""
        target = _CONFIG_DIR / "shelf_config.json"
        try:
            with open(target, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, indent=2)
            self._source_path = str(target)
        except OSError:
            pass

    def save_window_position(self, x: int, y: int) -> None:
        """Persist the last window position."""
        self.window["last_x"] = x
        self.window["last_y"] = y
        self.save()
