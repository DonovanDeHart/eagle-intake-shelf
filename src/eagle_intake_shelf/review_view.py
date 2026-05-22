"""Proposal review screen: plain-language summary of a runner proposal."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)


def summarize(proposal: dict) -> dict:
    """Reduce a runner proposal dict to display-ready fields."""
    scan = proposal.get("scan_summary", {})
    approved = proposal.get("approved_candidates", [])
    folders = sorted({c.get("proposed_folder") for c in approved if c.get("proposed_folder")})
    tags: set[str] = set()
    for c in approved:
        tags.update(c.get("proposed_tags", []))
    return {
        "status": proposal.get("status", "?"),
        "approved": scan.get("approved", len(approved)),
        "deferred": scan.get("deferred", 0),
        "unsupported": scan.get("unsupported", 0),
        "folders": folders,
        "tags": sorted(tags),
        "approved_files": [c.get("filename", "?") for c in approved],
        "deferred_files": [c.get("filename", "?") for c in proposal.get("deferred_candidates", [])],
        "unsupported_files": [c.get("filename", "?") for c in proposal.get("unsupported_files", [])],
    }


class ReviewView(QWidget):
    """Shows the proposal summary with Approve & Import / Back buttons."""

    approveClicked = Signal()
    backClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._md_path: str | None = None

        root = QVBoxLayout(self)
        self._heading = QLabel("Review proposal")
        self._heading.setStyleSheet("font-weight: bold; font-size: 14px;")
        root.addWidget(self._heading)

        self._counts = QLabel("")
        root.addWidget(self._counts)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._detail = QLabel("")
        self._detail.setWordWrap(True)
        self._detail.setAlignment(Qt.AlignTop)
        self._detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        scroll.setWidget(self._detail)
        root.addWidget(scroll, 1)

        self._open_md = QPushButton("Open full proposal (.md)")
        self._open_md.clicked.connect(self._open_proposal_md)
        root.addWidget(self._open_md)

        buttons = QHBoxLayout()
        self._back = QPushButton("Back")
        self._back.clicked.connect(self.backClicked.emit)
        self._approve = QPushButton("Approve && Import (dry-run)")
        self._approve.setStyleSheet("font-weight: bold;")
        self._approve.clicked.connect(self.approveClicked.emit)
        buttons.addWidget(self._back)
        buttons.addWidget(self._approve)
        root.addLayout(buttons)

    def load(self, proposal: dict, md_path: str | None) -> None:
        self._md_path = md_path
        s = summarize(proposal)
        self._counts.setText(
            f"✅ {s['approved']} to import   "
            f"⏭ {s['deferred']} duplicate(s) skipped   "
            f"🚫 {s['unsupported']} unsupported"
        )
        lines = []
        if s["folders"]:
            lines.append("<b>Target folders:</b> " + ", ".join(s["folders"]))
        if s["tags"]:
            lines.append("<b>Tags:</b> " + ", ".join(s["tags"]))
        if s["approved_files"]:
            lines.append("<b>Will import:</b><br>" + "<br>".join(s["approved_files"]))
        if s["deferred_files"]:
            lines.append("<b>Skipped (duplicate):</b><br>" + "<br>".join(s["deferred_files"]))
        if s["unsupported_files"]:
            lines.append("<b>Unsupported:</b><br>" + "<br>".join(s["unsupported_files"]))
        self._detail.setText("<br><br>".join(lines) or "No candidates.")
        self._open_md.setEnabled(bool(md_path and os.path.exists(md_path)))
        self._approve.setEnabled(s["approved"] > 0)

    def _open_proposal_md(self) -> None:
        if self._md_path and os.path.exists(self._md_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._md_path))
