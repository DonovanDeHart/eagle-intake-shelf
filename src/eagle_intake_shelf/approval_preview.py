"""Offline production approval dialog preview."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication

from .live_approval_dialog import LiveApprovalDialog
from .live_gate import LiveGateMode


def run_preview(argv: list[str] | None = None) -> int:
    """Show an inert production approval preview from fixture data only."""
    app = QApplication.instance() or QApplication(list(argv or []))
    dialog = LiveApprovalDialog(
        proposal_id="preview_production_rehearsal",
        proposal_json_path="fixture://preview_production_rehearsal.json",
        proposal_md_path="fixture://preview_production_rehearsal.md",
        approved_count=1,
        deferred_count=0,
        unsupported_count=0,
        expected_count_before=355,
        expected_count_after=356,
        expected_returned_id_count=1,
        gate_mode=LiveGateMode.PRODUCTION,
        audit_destination="preview://no-audit-written",
        preview_only=True,
    )
    dialog.exec()
    return 0
