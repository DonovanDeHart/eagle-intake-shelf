"""Proposal-bound live import approval dialog."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout,
)

from .live_gate import ApprovalRecord, approval_phrase, normalize_gate_mode


class LiveApprovalDialog(QDialog):
    """Final operator approval gate for a supervised live apply."""

    def __init__(
        self,
        *,
        proposal_id: str,
        proposal_json_path: str,
        proposal_md_path: str,
        approved_count: int,
        deferred_count: int,
        unsupported_count: int,
        expected_count_before: int,
        expected_count_after: int,
        expected_returned_id_count: int,
        gate_mode: str,
        audit_destination: str,
        preview_only: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.proposal_id = proposal_id
        self._preview_only = bool(preview_only)
        self._expected_phrase = approval_phrase(proposal_id)
        mode = normalize_gate_mode(gate_mode).value
        if mode == "pilot_continuation":
            title = "LIVE PILOT CONTINUATION APPLY"
            button_text = "Run Live Pilot Continuation"
        elif mode == "pilot":
            title = "LIVE PILOT APPLY"
            button_text = "Run Live Pilot"
        elif mode == "production":
            title = "LIVE PRODUCTION APPLY"
            button_text = "Run Live Production Import"
        else:
            title = "LIVE SMOKE APPLY"
            button_text = "Run Live Smoke Test"
        self.setWindowTitle("Live import approval")
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        if self._preview_only:
            preview_warning = QLabel("REHEARSAL PREVIEW ONLY - no Eagle import can run")
            preview_warning.setObjectName("SafetyLabel")
            preview_warning.setWordWrap(True)
            root.addWidget(preview_warning)
        self._warning = QLabel(
            f"<b>{title}</b><br>"
            "This supervised live operation will write to Eagle if approved. "
            "Eagle imports are not transactional and no automatic cleanup will run."
        )
        self._warning.setObjectName("SafetyLabel")
        self._warning.setWordWrap(True)
        root.addWidget(self._warning)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        root.addLayout(form)
        form.addRow("Proposal ID", QLabel(proposal_id))
        self._mode_value = QLabel(mode)
        form.addRow("Gate mode", self._mode_value)
        form.addRow("Proposal JSON", QLabel(proposal_json_path))
        form.addRow("Proposal MD", QLabel(proposal_md_path))
        form.addRow("Approved", QLabel(str(approved_count)))
        form.addRow("Deferred", QLabel(str(deferred_count)))
        form.addRow("Unsupported", QLabel(str(unsupported_count)))
        form.addRow("Expected before", QLabel(str(expected_count_before)))
        form.addRow("Expected after", QLabel(str(expected_count_after)))
        self._expected_returned_value = QLabel(str(expected_returned_id_count))
        form.addRow("Expected returned IDs", self._expected_returned_value)
        form.addRow("Audit destination", QLabel(audit_destination))

        prompt = QLabel(f"Type exactly: {self._expected_phrase}")
        prompt.setWordWrap(True)
        root.addWidget(prompt)
        self.phrase_input = QLineEdit()
        self.phrase_input.textChanged.connect(self._sync_approval_state)
        root.addWidget(self.phrase_input)

        self._buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        self.approve_button = self._buttons.button(QDialogButtonBox.Ok)
        self.approve_button.setText(button_text)
        self.approve_button.setEnabled(False)
        if self._preview_only:
            self._buttons.button(QDialogButtonBox.Cancel).setText("Close Preview")
        root.addWidget(self._buttons)

    def _sync_approval_state(self) -> None:
        if self._preview_only:
            self.approve_button.setEnabled(False)
            return
        self.approve_button.setEnabled(self.phrase_input.text() == self._expected_phrase)

    def accept(self) -> None:
        if self._preview_only:
            self.reject()
            return
        super().accept()

    def approval_record(self) -> ApprovalRecord:
        if self._preview_only:
            raise RuntimeError("Preview-only approval dialog cannot produce an approval record.")
        return ApprovalRecord.from_typed_phrase(self.proposal_id, self.phrase_input.text())
