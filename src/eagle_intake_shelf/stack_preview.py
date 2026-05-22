"""
Collapsed-mode thumbnail stack: a compact widget that paints up to a few overlapping
asset thumbnails so the shelf reads like a small physical stack of items, with a count
badge. Clicking it requests expansion.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QRect, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap, QFont
from PySide6.QtWidgets import QWidget

from .shelf_models import ShelfItem
from .item_view import _placeholder_icon

_MAX_LAYERS = 4


class StackPreview(QWidget):
    """Overlapping thumbnail stack + count badge. Click to expand."""

    expandRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[ShelfItem] = []
        self.setMinimumHeight(96)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to expand the shelf")

    def set_items(self, items: list[ShelfItem]) -> None:
        self._items = list(items)
        self.update()

    def _pixmap_for(self, item: ShelfItem, size: int) -> QPixmap:
        if item.is_image and os.path.isfile(item.path):
            pm = QPixmap(item.path)
            if not pm.isNull():
                return pm.scaled(size, size, Qt.KeepAspectRatioByExpanding,
                                 Qt.SmoothTransformation)
        return _placeholder_icon(item, size).pixmap(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        if not self._items:
            p.setPen(QColor("#9a8aa8"))
            p.drawText(self.rect(), Qt.AlignCenter, "Empty shelf")
            p.end()
            return

        size = min(h - 16, 72)
        layers = self._items[:_MAX_LAYERS]
        offset = 10
        total_w = size + offset * (len(layers) - 1)
        x0 = (w - total_w) // 2
        y0 = (h - size) // 2
        for i, item in enumerate(layers):
            x = x0 + i * offset
            y = y0 - i * 2
            pm = self._pixmap_for(item, size)
            # Card backing for each layer.
            p.setBrush(QColor("#3a2c49"))
            p.setPen(QColor("#52416a"))
            p.drawRoundedRect(QRect(x - 2, y - 2, size + 4, size + 4), 8, 8)
            p.drawPixmap(QRect(x, y, size, size), pm,
                         QRect(0, 0, pm.width(), pm.height()))

        # Count badge (top-right).
        badge = f"{len(self._items)}"
        p.setBrush(QColor("#c879d6"))
        p.setPen(Qt.NoPen)
        bw = 22 + 8 * (len(badge) - 1)
        p.drawRoundedRect(w - bw - 8, 8, bw, 22, 11, 11)
        p.setPen(QColor("#1b1322"))
        f = QFont()
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRect(w - bw - 8, 8, bw, 22), Qt.AlignCenter, badge)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.expandRequested.emit()
