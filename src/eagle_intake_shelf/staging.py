"""
Safe staging of dropped candidates into the Eagle Inbox.

Copies (never moves) candidate files into
`<inbox_root>/intake_<UTC-timestamp>/`, writing an `intake_manifest.json` and an
`intake_instruction.txt`. Every source and destination path is guarded against
`.library` access.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .paths import assert_safe_path
from .log import get_logger

log = get_logger("staging")


def make_intake_id() -> str:
    """Return a timestamped intake id, e.g. intake_20260522T143005Z."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"intake_{ts}"


def expand_candidates(paths: Iterable[str], recurse_depth: int = 1) -> list[str]:
    """
    Expand a mix of files and folders into a flat list of file paths.

    Folders are walked up to `recurse_depth` levels (1 = the folder's direct
    children). Any path under `*.library` is skipped.
    """
    files: list[str] = []
    for raw in paths:
        if not raw:
            continue
        if not _safe(raw):
            continue
        if os.path.isfile(raw):
            files.append(os.path.abspath(raw))
        elif os.path.isdir(raw):
            files.extend(_walk_folder(raw, recurse_depth))
    # De-dup while preserving order.
    seen: set[str] = set()
    result = []
    for f in files:
        key = os.path.normcase(f)
        if key not in seen:
            seen.add(key)
            result.append(f)
    return result


def _walk_folder(folder: str, recurse_depth: int) -> list[str]:
    base_depth = os.path.abspath(folder).rstrip(os.sep).count(os.sep)
    found: list[str] = []
    for root, dirs, names in os.walk(folder):
        depth = os.path.abspath(root).rstrip(os.sep).count(os.sep) - base_depth
        # Collect files only within the allowed depth (recurse_depth=1 => direct children).
        if depth < recurse_depth:
            for name in names:
                p = os.path.join(root, name)
                if _safe(p) and os.path.isfile(p):
                    found.append(os.path.abspath(p))
        # Stop descending once the next level would exceed the limit.
        if depth + 1 >= recurse_depth:
            dirs[:] = []
    return found


def _safe(path: str) -> bool:
    try:
        assert_safe_path(path)
        return True
    except Exception as e:  # UnsafePathError
        log.warning("Skipping unsafe path: %s (%s)", path, e)
        return False


def stage_candidates(
    candidate_paths: Iterable[str],
    inbox_root: str,
    instruction: str = "",
    recurse_depth: int = 1,
) -> dict:
    """
    Copy candidates into a fresh intake folder under inbox_root.

    Returns a dict: {intake_id, staging_folder, manifest_path, instruction_path,
    files: [{source, dest, size_bytes}], skipped: [...]}.
    """
    assert_safe_path(inbox_root)
    files = expand_candidates(candidate_paths, recurse_depth)
    if not files:
        raise ValueError("No safe, importable files found in the dropped items.")

    intake_id = make_intake_id()
    staging_folder = os.path.join(inbox_root, intake_id)
    assert_safe_path(staging_folder)
    os.makedirs(staging_folder, exist_ok=False)

    # Candidate files go in a `files/` subfolder so the manifest/instruction at the
    # intake root are NOT picked up by the runner's folder scan.
    payload_folder = os.path.join(staging_folder, "files")
    os.makedirs(payload_folder, exist_ok=False)

    manifest_files = []
    for src in files:
        assert_safe_path(src)
        filename = os.path.basename(src)
        dest = os.path.join(payload_folder, filename)
        dest = _dedupe_dest(dest)
        assert_safe_path(dest)
        shutil.copy2(src, dest)  # copy, never move
        manifest_files.append({
            "source": src.replace("\\", "/"),
            "dest": dest.replace("\\", "/"),
            "filename": os.path.basename(dest),
            "size_bytes": os.path.getsize(dest),
        })

    manifest = {
        "intake_id": intake_id,
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "staging_folder": staging_folder.replace("\\", "/"),
        "payload_folder": payload_folder.replace("\\", "/"),
        "file_count": len(manifest_files),
        "files": manifest_files,
        "instruction": instruction,
    }
    manifest_path = os.path.join(staging_folder, "intake_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    instruction_path = os.path.join(staging_folder, "intake_instruction.txt")
    with open(instruction_path, "w", encoding="utf-8") as f:
        f.write(instruction or "")

    log.info("Staged %d files into %s", len(manifest_files), payload_folder)
    return {
        "intake_id": intake_id,
        "staging_folder": staging_folder,
        "payload_folder": payload_folder,
        "manifest_path": manifest_path,
        "instruction_path": instruction_path,
        "files": manifest_files,
    }


def _dedupe_dest(dest: str) -> str:
    """If dest exists, append _1, _2, ... so we never overwrite within staging."""
    if not os.path.exists(dest):
        return dest
    stem, ext = os.path.splitext(dest)
    i = 1
    while os.path.exists(f"{stem}_{i}{ext}"):
        i += 1
    return f"{stem}_{i}{ext}"
