"""Proposal review screen: plain-language summary of a runner proposal."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QPushButton, QRadioButton, QScrollArea, QVBoxLayout, QWidget,
)

from .live_gate import LiveGateMode


def summarize(proposal: dict) -> dict:
    """Reduce a runner proposal dict to display-ready fields."""
    scan = proposal.get("scan_summary", {})
    approved = proposal.get("approved_candidates", [])
    folders = sorted({c.get("proposed_folder") for c in approved if c.get("proposed_folder")})
    executable_folder_count = sum(
        1
        for c in approved
        if isinstance(c.get("folder_ids"), list) and bool(c.get("folder_ids"))
    )
    display_only_folder_count = sum(
        1
        for c in approved
        if c.get("proposed_folder")
        and not (isinstance(c.get("folder_ids"), list) and bool(c.get("folder_ids")))
    )
    display_only_statuses = sorted({
        str(c.get("folder_resolution_status"))
        for c in approved
        if c.get("proposed_folder")
        and not (isinstance(c.get("folder_ids"), list) and bool(c.get("folder_ids")))
        and c.get("folder_resolution_status")
    })
    display_only_reason = f" ({', '.join(display_only_statuses)})" if display_only_statuses else ""
    if executable_folder_count and display_only_folder_count:
        folder_assignment = (
            f"Executable folder assignment: {executable_folder_count} candidate(s); "
            f"display-only skipped: {display_only_folder_count}{display_only_reason}."
        )
    elif executable_folder_count:
        folder_assignment = f"Executable folder assignment: {executable_folder_count} candidate(s)."
    elif display_only_folder_count:
        folder_assignment = (
            f"Display-only folder assignment; will be skipped: "
            f"{display_only_folder_count} candidate(s){display_only_reason}."
        )
    else:
        folder_assignment = "No folder assignment requested."
    tags: set[str] = set()
    for c in approved:
        tags.update(c.get("proposed_tags", []))
    return {
        "status": proposal.get("status", "?"),
        "approved": scan.get("approved", len(approved)),
        "deferred": scan.get("deferred", 0),
        "unsupported": scan.get("unsupported", 0),
        "folders": folders,
        "folder_assignment": folder_assignment,
        "tags": sorted(tags),
        "approved_files": [c.get("filename", "?") for c in approved],
        "deferred_files": [c.get("filename", "?") for c in proposal.get("deferred_candidates", [])],
        "unsupported_files": [c.get("filename", "?") for c in proposal.get("unsupported_files", [])],
    }


class ReviewView(QWidget):
    """Shows the proposal summary with Approve & Import / Back buttons."""

    approveClicked = Signal()
    backClicked = Signal()

    def __init__(
        self,
        parent=None,
        live_writes_enabled: bool = False,
        live_pilot_enabled: bool = False,
        live_pilot_continuation_enabled: bool = False,
    ):
        super().__init__(parent)
        self.setObjectName("ReviewPanel")
        self._md_path: str | None = None
        self._live_writes_enabled = live_writes_enabled
        self._live_pilot_enabled = live_pilot_enabled
        self._live_pilot_continuation_enabled = live_pilot_continuation_enabled

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)
        self._heading = QLabel("Review proposal")
        self._heading.setStyleSheet("font-weight: 600; font-size: 18px;")
        root.addWidget(self._heading)

        # Safety line shown before validation.
        self._safety = QLabel("Dry-run mode: no Eagle writes will occur.")
        self._safety.setObjectName("SafetyLabel")
        self._safety.setVisible(not live_writes_enabled)
        root.addWidget(self._safety)

        mode_row = QHBoxLayout()
        self._live_smoke = QRadioButton("Live Smoke")
        self._live_pilot = QRadioButton("Live Pilot")
        self._live_pilot_continuation = QRadioButton("Live Pilot Continuation")
        self._live_production = QRadioButton("Production")
        self._live_smoke.setChecked(True)
        self._live_pilot.setEnabled(bool(live_pilot_enabled))
        self._live_pilot_continuation.setEnabled(bool(live_pilot_continuation_enabled))
        self._live_production.setEnabled(bool(live_writes_enabled))
        mode_row.addWidget(self._live_smoke)
        mode_row.addWidget(self._live_pilot)
        mode_row.addWidget(self._live_pilot_continuation)
        mode_row.addWidget(self._live_production)
        self._mode_widget = QWidget()
        self._mode_widget.setLayout(mode_row)
        self._mode_widget.setVisible(bool(live_writes_enabled))
        root.addWidget(self._mode_widget)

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

        md_row = QHBoxLayout()
        self._open_md = QPushButton("Open full proposal (.md)")
        self._open_md.clicked.connect(self._open_proposal_md)
        self._copy_md = QPushButton("Copy proposal path")
        self._copy_md.clicked.connect(self._copy_proposal_path)
        md_row.addWidget(self._open_md)
        md_row.addWidget(self._copy_md)
        root.addLayout(md_row)

        buttons = QHBoxLayout()
        self._back = QPushButton("Back")
        self._back.clicked.connect(self.backClicked.emit)
        # Label is safety-forward when live writes are disabled.
        self._approve = QPushButton(self._action_label())
        self._approve.setObjectName("Primary")
        self._approve.clicked.connect(self.approveClicked.emit)
        buttons.addWidget(self._back)
        buttons.addWidget(self._approve)
        root.addLayout(buttons)

    def _action_label(self) -> str:
        """Single source of truth for the action button text."""
        # "&&" renders as a single "&" in a Qt button (mnemonic escaping).
        return "Validate Dry Run" if not self._live_writes_enabled else "Approve && Import"

    def selected_live_gate_mode(self) -> LiveGateMode:
        if (
            self._live_writes_enabled
            and self._live_pilot_continuation_enabled
            and self._live_pilot_continuation.isChecked()
        ):
            return LiveGateMode.PILOT_CONTINUATION
        if self._live_writes_enabled and self._live_pilot_enabled and self._live_pilot.isChecked():
            return LiveGateMode.PILOT
        if self._live_writes_enabled and self._live_production.isChecked():
            return LiveGateMode.PRODUCTION
        return LiveGateMode.SMOKE

    def load(self, proposal: dict, md_path: str | None) -> None:
        self._md_path = md_path
        # Re-assert the safety-forward label + safety line on every render so all
        # review paths (file-drop, folder-drop, duplicate/unsupported) are identical.
        self._approve.setText(self._action_label())
        self._safety.setVisible(not self._live_writes_enabled)
        self._mode_widget.setVisible(bool(self._live_writes_enabled))
        self._live_pilot.setEnabled(bool(self._live_pilot_enabled))
        self._live_pilot_continuation.setEnabled(bool(self._live_pilot_continuation_enabled))
        self._live_production.setEnabled(bool(self._live_writes_enabled))
        s = summarize(proposal)
        self._counts.setText(
            f"✅ {s['approved']} to import   "
            f"⏭ {s['deferred']} duplicate(s) skipped   "
            f"🚫 {s['unsupported']} unsupported"
        )
        lines = []
        if s["folders"]:
            lines.append("<b>Target folders:</b> " + ", ".join(s["folders"]))
        lines.append("<b>Folder assignment:</b> " + s["folder_assignment"])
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
        self._copy_md.setEnabled(bool(md_path))
        self._approve.setEnabled(s["approved"] > 0)

    def _open_proposal_md(self) -> None:
        if self._md_path and os.path.exists(self._md_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._md_path))

    def _copy_proposal_path(self) -> None:
        if self._md_path:
            QApplication.clipboard().setText(os.path.abspath(self._md_path))
            self._copy_md.setText("Copied ✓")
