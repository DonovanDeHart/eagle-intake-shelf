"""Lightweight models for items sitting on the shelf (pre-proposal)."""
from __future__ import annotations

import os
from dataclasses import dataclass

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
_DOC_EXTS = {".pdf", ".txt", ".doc", ".docx", ".md", ".rtf"}
_AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg"}
_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm"}


def classify(ext: str) -> str:
    ext = ext.lower()
    if ext in _IMAGE_EXTS:
        return "image"
    if ext in _DOC_EXTS:
        return "document"
    if ext in _AUDIO_EXTS:
        return "audio"
    if ext in _VIDEO_EXTS:
        return "video"
    return "other"


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


@dataclass
class ShelfItem:
    path: str
    name: str
    ext: str
    kind: str
    size_bytes: int

    @property
    def is_image(self) -> bool:
        return self.kind == "image"

    @property
    def size_label(self) -> str:
        return human_size(self.size_bytes)

    @classmethod
    def from_path(cls, path: str) -> "ShelfItem":
        name = os.path.basename(path)
        _, ext = os.path.splitext(name)
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        return cls(path=path, name=name, ext=ext.lower(), kind=classify(ext),
                   size_bytes=size)


def build_items(paths: list[str]) -> list[ShelfItem]:
    return [ShelfItem.from_path(p) for p in paths]
