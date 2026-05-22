"""Drag-and-drop zone widget. Emits the list of collected (safe) paths."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from .paths import is_safe_path
from .log import get_logger

log = get_logger("drop_area")


class DropArea(QFrame):
    """A dashed drop zone. Accepts files and folders; rejects `.library` paths."""

    pathsDropped = Signal(list)  # list[str] of safe local paths

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DropArea")
        self.setAcceptDrops(True)
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumHeight(184)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignCenter)
        self._ring = QLabel("◎", self)
        self._ring.setObjectName("DropRing")
        self._ring.setAlignment(Qt.AlignCenter)
        self._ring.setFixedHeight(46)
        layout.addWidget(self._ring)

        self._icon = QLabel("▽", self)
        self._icon.setObjectName("DropIcon")
        self._icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._icon)

        self._label = QLabel("Drop items into\nthe AI Funnel", self)
        self._label.setObjectName("DropText")
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setWordWrap(True)
        self._label.setMinimumWidth(220)
        layout.addWidget(self._label)

        self._badge = QLabel("", self)
        self._badge.setObjectName("MutedLabel")
        self._badge.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._badge)

        self._apply_style(active=False)

    # -- styling -------------------------------------------------------------
    def _apply_style(self, active: bool) -> None:
        # Colors come from the active theme's QSS via the dynamic `active` property;
        # we only flip the property and re-polish so the stylesheet re-evaluates.
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def set_count(self, n: int) -> None:
        self._badge.setText(f"{n} file(s) ready" if n else "")
        self._ring.setVisible(n == 0)

    # -- drag/drop events ----------------------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._apply_style(active=True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._apply_style(active=False)

    def dropEvent(self, event):
        self._apply_style(active=False)
        urls = event.mimeData().urls()
        paths: list[str] = []
        rejected = 0
        for url in urls:
            if not url.isLocalFile():
                continue
            p = url.toLocalFile()
            if is_safe_path(p):
                paths.append(p)
            else:
                rejected += 1
                log.warning("Rejected unsafe drop: %s", p)
        if rejected:
            self._label.setText(
                f"Dropped — {rejected} item(s) skipped (.library paths are blocked)"
            )
        else:
            self._label.setText("Drop items into\nthe AI Funnel")
        if paths:
            self.pathsDropped.emit(paths)
        event.acceptProposedAction()
