"""
Expanded shelf view: list/grid toggle, thumbnails for images, per-item actions
(remove from shelf, open item, open in Explorer).

This view is read-only with respect to Eagle. It performs no import; the only path to a
proposal remains the existing dry-run flow.
"""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import Qt, QSize, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap, QColor, QPainter
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget,
)

from .shelf_models import ShelfItem
from .log import get_logger

log = get_logger("item_view")

_KIND_COLORS = {
    "image": "#c879d6", "document": "#6f8df0", "audio": "#56c596",
    "video": "#e0915c", "other": "#8a8a99",
}


def open_in_explorer(path: str) -> None:
    """Reveal a file in the OS file manager (read-only)."""
    path = os.path.normpath(path)
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{path}"])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])
    except OSError as e:
        log.warning("open_in_explorer failed for %s: %s", path, e)


def _placeholder_icon(item: ShelfItem, px: int = 64) -> QIcon:
    pix = QPixmap(px, px)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setBrush(QColor(_KIND_COLORS.get(item.kind, "#8a8a99")))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, px - 8, px - 8, 8, 8)
    p.setPen(QColor("#ffffff"))
    label = (item.ext.lstrip(".") or item.kind)[:4].upper()
    p.drawText(pix.rect(), Qt.AlignCenter, label)
    p.end()
    return QIcon(pix)


def _thumb_icon(item: ShelfItem, px: int = 64) -> QIcon:
    if item.is_image and os.path.isfile(item.path):
        pm = QPixmap(item.path)
        if not pm.isNull():
            return QIcon(pm.scaled(px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return _placeholder_icon(item, px)


class ItemView(QWidget):
    """Shows shelf items in grid or list mode with per-item actions."""

    itemsChanged = Signal(list)  # remaining paths after a removal

    def __init__(self, parent=None, view_mode: str = "grid"):
        super().__init__(parent)
        self.setObjectName("GlassPanel")
        self._items: list[ShelfItem] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        bar = QHBoxLayout()
        self._count = QLabel("0 items")
        self._count.setObjectName("MutedLabel")
        self._grid_btn = QPushButton("▦")
        self._grid_btn.setObjectName("IconButton")
        self._grid_btn.setCheckable(True)
        self._grid_btn.setToolTip("Grid view")
        self._grid_btn.clicked.connect(lambda: self.set_view_mode("grid"))
        self._list_btn = QPushButton("☰")
        self._list_btn.setObjectName("IconButton")
        self._list_btn.setCheckable(True)
        self._list_btn.setToolTip("List view")
        self._list_btn.clicked.connect(lambda: self.set_view_mode("list"))
        bar.addWidget(self._count)
        bar.addStretch(1)
        bar.addWidget(self._grid_btn)
        bar.addWidget(self._list_btn)
        root.addLayout(bar)

        self._list = QListWidget()
        self._list.setSelectionMode(QListWidget.ExtendedSelection)
        self._list.setIconSize(QSize(72, 72))
        self._list.itemDoubleClicked.connect(lambda _: self._open_selected())
        root.addWidget(self._list, 1)

        actions = QHBoxLayout()
        self._open_btn = QPushButton("Open")
        self._open_btn.clicked.connect(self._open_selected)
        self._explorer_btn = QPushButton("Show in Explorer")
        self._explorer_btn.clicked.connect(self._explorer_selected)
        self._remove_btn = QPushButton("Remove")
        self._remove_btn.setObjectName("SecondaryAction")
        self._remove_btn.clicked.connect(self._remove_selected)
        actions.addWidget(self._open_btn)
        actions.addWidget(self._explorer_btn)
        actions.addWidget(self._remove_btn)
        root.addLayout(actions)

        self.set_view_mode(view_mode)

    # -- public API ----------------------------------------------------------
    def set_items(self, items: list[ShelfItem]) -> None:
        self._items = list(items)
        self._rebuild()

    def items(self) -> list[ShelfItem]:
        return list(self._items)

    def set_view_mode(self, mode: str) -> None:
        mode = "list" if mode == "list" else "grid"
        self._view_mode = mode
        if mode == "grid":
            self._list.setViewMode(QListWidget.IconMode)
            self._list.setGridSize(QSize(112, 118))
            self._list.setWordWrap(True)
        else:
            self._list.setViewMode(QListWidget.ListMode)
            self._list.setGridSize(QSize())
            self._list.setWordWrap(False)
        self._grid_btn.setChecked(mode == "grid")
        self._list_btn.setChecked(mode == "list")
        self._rebuild()

    # -- internals -----------------------------------------------------------
    def _rebuild(self) -> None:
        self._list.clear()
        for it in self._items:
            if self._view_mode == "list":
                text = f"{it.name}    ({it.kind}, {it.size_label})"
            else:
                text = f"{it.name}\n{it.size_label}"
            li = QListWidgetItem(_thumb_icon(it), text)
            li.setData(Qt.UserRole, it.path)
            li.setToolTip(f"{it.path}\n{it.kind} · {it.size_label}")
            self._list.addItem(li)
        self._count.setText(f"{len(self._items)} item(s)")
        has = len(self._items) > 0
        for b in (self._open_btn, self._explorer_btn, self._remove_btn):
            b.setEnabled(has)

    def _selected_paths(self) -> list[str]:
        return [i.data(Qt.UserRole) for i in self._list.selectedItems()]

    def _open_selected(self) -> None:
        for p in self._selected_paths() or self._all_paths()[:1]:
            if os.path.exists(p):
                QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def _explorer_selected(self) -> None:
        for p in self._selected_paths() or self._all_paths()[:1]:
            open_in_explorer(p)

    def _remove_selected(self) -> None:
        remove = set(self._selected_paths())
        if not remove:
            return
        self._items = [it for it in self._items if it.path not in remove]
        self._rebuild()
        self.itemsChanged.emit(self._all_paths())

    def _all_paths(self) -> list[str]:
        return [it.path for it in self._items]
