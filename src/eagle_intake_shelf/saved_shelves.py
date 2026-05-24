"""
Local-only saved-shelves persistence.

A saved shelf is a small JSON record describing a working intake set: its items (by
original source path and/or staged path), the instruction, any generated proposal/audit
paths, and a status. Binaries are NEVER copied here — only referenced by path.

Storage: <repo>/data/shelves/<shelf_id>.json (git-ignored). No Eagle calls are made by
any function in this module; everything is local filesystem I/O guarded against
`.library` access.
"""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .paths import assert_safe_path, is_safe_path
from . import shelf_models
from .log import get_logger

log = get_logger("saved_shelves")

_REPO_ROOT = Path(__file__).resolve().parents[2]  # .../EagleIntakeShelf
_STORE_DIR = _REPO_ROOT / "data" / "shelves"

VALID_STATUSES = (
    "draft",
    "proposed",
    "validated",
    "live-smoke-complete",
    "imported",
    "archived",
)


def store_dir() -> str:
    return str(_STORE_DIR)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_shelf_id() -> str:
    # Timestamp to the second + a short random suffix so ids minted within the same
    # second never collide.
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"shelf_{ts}_{secrets.token_hex(2)}"


def _file_summary(paths: list[str]) -> dict:
    """Count items by kind (image/document/audio/video/other)."""
    summary: dict[str, int] = {}
    for p in paths:
        _, ext = os.path.splitext(p)
        kind = shelf_models.classify(ext)
        summary[kind] = summary.get(kind, 0) + 1
    return summary


@dataclass
class SavedShelf:
    shelf_id: str
    display_name: str
    created_at: str
    updated_at: str
    status: str = "draft"
    source_paths: list[str] = field(default_factory=list)
    staged_paths: list[str] = field(default_factory=list)
    instruction: str = ""
    proposal_path: Optional[str] = None
    audit_log_path: Optional[str] = None
    item_count: int = 0
    file_summary: dict = field(default_factory=dict)

    # -- construction --------------------------------------------------------
    @classmethod
    def create(cls, display_name: str, source_paths: list[str] | None = None,
               staged_paths: list[str] | None = None, instruction: str = "",
               status: str = "draft") -> "SavedShelf":
        now = _now()
        src = list(source_paths or [])
        staged = list(staged_paths or [])
        ref = staged or src
        return cls(
            shelf_id=new_shelf_id(),
            display_name=display_name or "Untitled shelf",
            created_at=now,
            updated_at=now,
            status=status if status in VALID_STATUSES else "draft",
            source_paths=src,
            staged_paths=staged,
            instruction=instruction,
            item_count=len(ref),
            file_summary=_file_summary(ref),
        )

    def touch(self) -> None:
        self.updated_at = _now()
        ref = self.staged_paths or self.source_paths
        self.item_count = len(ref)
        self.file_summary = _file_summary(ref)

    def restore_paths(self) -> list[str]:
        """Paths to rebuild the shelf view from: staged if present, else source."""
        candidates = self.staged_paths or self.source_paths
        return [p for p in candidates if is_safe_path(p) and os.path.exists(p)]

    # -- (de)serialization with migration defaults ---------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "SavedShelf":
        now = _now()
        sid = raw.get("shelf_id") or new_shelf_id()
        status = raw.get("status", "draft")
        if status not in VALID_STATUSES:
            status = "draft"
        src = list(raw.get("source_paths") or [])
        staged = list(raw.get("staged_paths") or [])
        ref = staged or src
        return cls(
            shelf_id=sid,
            display_name=raw.get("display_name") or "Untitled shelf",
            created_at=raw.get("created_at") or now,
            updated_at=raw.get("updated_at") or now,
            status=status,
            source_paths=src,
            staged_paths=staged,
            instruction=raw.get("instruction", "") or "",
            proposal_path=raw.get("proposal_path"),
            audit_log_path=raw.get("audit_log_path"),
            item_count=raw.get("item_count", len(ref)),
            file_summary=raw.get("file_summary") or _file_summary(ref),
        )


# -- store operations --------------------------------------------------------
def _ensure_dir() -> None:
    assert_safe_path(str(_STORE_DIR))
    os.makedirs(_STORE_DIR, exist_ok=True)


def _path_for(shelf_id: str) -> Path:
    return _STORE_DIR / f"{shelf_id}.json"


def save(shelf: SavedShelf) -> str:
    """Persist a shelf (updates updated_at/derived fields). Returns the file path."""
    _ensure_dir()
    shelf.touch()
    path = _path_for(shelf.shelf_id)
    assert_safe_path(str(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(shelf.to_dict(), f, indent=2, ensure_ascii=False)
    log.info("Saved shelf %s (%s, %d items)", shelf.shelf_id, shelf.status,
             shelf.item_count)
    return str(path)


def load(shelf_id: str) -> Optional[SavedShelf]:
    path = _path_for(shelf_id)
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return SavedShelf.from_dict(json.load(f))
    except (OSError, json.JSONDecodeError) as e:
        log.warning("Could not load shelf %s: %s", shelf_id, e)
        return None


def list_index(include_archived: bool = False) -> list[dict]:
    """Return lightweight records (newest first) for the tray/menus."""
    if not _STORE_DIR.exists():
        return []
    rows = []
    for p in _STORE_DIR.glob("*.json"):
        try:
            with open(p, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue
        status = raw.get("status", "draft")
        if status == "archived" and not include_archived:
            continue
        rows.append({
            "shelf_id": raw.get("shelf_id", p.stem),
            "display_name": raw.get("display_name", p.stem),
            "status": status,
            "updated_at": raw.get("updated_at", ""),
            "item_count": raw.get("item_count", 0),
        })
    rows.sort(key=lambda r: r["updated_at"], reverse=True)
    return rows


def archive(shelf_id: str) -> bool:
    shelf = load(shelf_id)
    if not shelf:
        return False
    shelf.status = "archived"
    save(shelf)
    return True


def delete(shelf_id: str) -> bool:
    path = _path_for(shelf_id)
    try:
        if path.exists():
            assert_safe_path(str(path))
            path.unlink()
            log.info("Deleted shelf %s", shelf_id)
            return True
    except OSError as e:
        log.warning("Could not delete shelf %s: %s", shelf_id, e)
    return False
