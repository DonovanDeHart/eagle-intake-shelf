"""Live approval dialog tests; no Eagle or runner calls."""
from __future__ import annotations

import pytest


def _qt_app():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_live_approval_requires_exact_proposal_bound_phrase():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.live_approval_dialog import LiveApprovalDialog

    dialog = LiveApprovalDialog(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.md",
        approved_count=1,
        deferred_count=0,
        unsupported_count=0,
        expected_count_before=346,
        expected_count_after=347,
        expected_returned_id_count=1,
        gate_mode="smoke",
        audit_destination="B:/AI/Staging/Eagle_Logs",
    )

    assert dialog.approve_button.isEnabled() is False
    dialog.phrase_input.setText("ENABLE LIVE IMPORT")
    assert dialog.approve_button.isEnabled() is False
    dialog.phrase_input.setText("ENABLE LIVE IMPORT FOR proposal_b")
    assert dialog.approve_button.isEnabled() is False
    dialog.phrase_input.setText("ENABLE LIVE IMPORT FOR proposal_a")
    assert dialog.approve_button.isEnabled() is True
    assert dialog.approval_record().matched is True


def test_live_approval_dialog_labels_pilot_mode_and_returned_id_count():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.live_gate import LiveGateMode
    from eagle_intake_shelf.live_approval_dialog import LiveApprovalDialog

    dialog = LiveApprovalDialog(
        proposal_id="intake_20260525T101628Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260525T101628Z.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260525T101628Z.md",
        approved_count=3,
        deferred_count=0,
        unsupported_count=0,
        expected_count_before=349,
        expected_count_after=352,
        expected_returned_id_count=3,
        gate_mode=LiveGateMode.PILOT,
        audit_destination="B:/AI/Staging/Eagle_Logs",
    )

    assert "LIVE PILOT APPLY" in dialog._warning.text()
    assert dialog._mode_value.text() == "pilot"
    assert dialog._expected_returned_value.text() == "3"
    assert dialog.approve_button.text() == "Run Live Pilot"


def test_live_approval_dialog_labels_pilot_continuation_mode():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.live_gate import LiveGateMode
    from eagle_intake_shelf.live_approval_dialog import LiveApprovalDialog

    dialog = LiveApprovalDialog(
        proposal_id="intake_20260526T030201Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260526T030201Z.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260526T030201Z.md",
        approved_count=2,
        deferred_count=0,
        unsupported_count=0,
        expected_count_before=350,
        expected_count_after=352,
        expected_returned_id_count=2,
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        audit_destination="B:/AI/Staging/Eagle_Logs",
    )

    assert "LIVE PILOT CONTINUATION APPLY" in dialog._warning.text()
    assert dialog._mode_value.text() == "pilot_continuation"
    assert dialog._expected_returned_value.text() == "2"
    assert dialog.approve_button.text() == "Run Live Pilot Continuation"


def test_live_approval_dialog_labels_production_mode():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.live_gate import LiveGateMode
    from eagle_intake_shelf.live_approval_dialog import LiveApprovalDialog

    dialog = LiveApprovalDialog(
        proposal_id="intake_20260606T120000Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260606T120000Z.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260606T120000Z.md",
        approved_count=5,
        deferred_count=0,
        unsupported_count=0,
        expected_count_before=355,
        expected_count_after=360,
        expected_returned_id_count=5,
        gate_mode=LiveGateMode.PRODUCTION,
        audit_destination="B:/AI/Staging/Eagle_Logs",
    )

    assert "LIVE PRODUCTION APPLY" in dialog._warning.text()
    assert dialog._mode_value.text() == "production"
    assert dialog._expected_returned_value.text() == "5"
    assert dialog.approve_button.text() == "Run Live Production Import"


def test_live_approval_dialog_preview_mode_is_inert():
    pytest.importorskip("PySide6")
    _qt_app()
    from PySide6.QtWidgets import QLabel, QDialog, QDialogButtonBox
    from eagle_intake_shelf.live_gate import LiveGateMode
    from eagle_intake_shelf.live_approval_dialog import LiveApprovalDialog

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

    labels = "\n".join(label.text() for label in dialog.findChildren(QLabel))
    assert "REHEARSAL PREVIEW ONLY - no Eagle import can run" in labels
    assert "LIVE PRODUCTION APPLY" in labels
    assert "ENABLE LIVE IMPORT FOR preview_production_rehearsal" in labels
    assert dialog.approve_button.text() == "Run Live Production Import"
    assert dialog.approve_button.isEnabled() is False

    dialog.phrase_input.setText("ENABLE LIVE IMPORT FOR preview_production_rehearsal")

    assert dialog.approve_button.isEnabled() is False
    assert dialog._buttons.button(QDialogButtonBox.Cancel).text() == "Close Preview"
    dialog.accept()
    assert dialog.result() != QDialog.Accepted


def test_live_approval_dialog_labels_final_one_item_pilot_continuation():
    pytest.importorskip("PySide6")
    _qt_app()
    from PySide6.QtWidgets import QLabel
    from eagle_intake_shelf.live_gate import LiveGateMode
    from eagle_intake_shelf.live_approval_dialog import LiveApprovalDialog

    dialog = LiveApprovalDialog(
        proposal_id="intake_20260528T100123Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260528T100123Z.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260528T100123Z.md",
        approved_count=1,
        deferred_count=0,
        unsupported_count=0,
        expected_count_before=354,
        expected_count_after=355,
        expected_returned_id_count=1,
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        audit_destination="B:/AI/Staging/Eagle_Logs",
    )

    assert "LIVE PILOT CONTINUATION APPLY" in dialog._warning.text()
    assert dialog._mode_value.text() == "pilot_continuation"
    assert dialog._expected_returned_value.text() == "1"
    labels = [label.text() for label in dialog.findChildren(QLabel)]
    assert "354" in labels
    assert "355" in labels
