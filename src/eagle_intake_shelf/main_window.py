"""
The floating Intake Shelf window: frameless, always-on-top, drag-to-move, with the
full intake state machine (IDLE -> COLLECTED -> PROPOSING -> REVIEW -> APPLYING -> DONE).
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QPoint, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton,
    QSizePolicy, QDialog, QStackedWidget, QVBoxLayout, QWidget,
)

from .config import ShelfConfig
from .drop_area import DropArea
from .instruction_box import InstructionBox
from .review_view import ReviewView
from .item_view import ItemView
from .stack_preview import StackPreview
from .worker import Worker
from . import runner_bridge, staging, shelf_models, saved_shelves
from .instruction_parser import parse_instruction
from .live_approval_dialog import LiveApprovalDialog
from .live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState
from .log import get_logger

log = get_logger("main_window")


class MainWindow(QWidget):
    closedToTray = Signal()
    settingsRequested = Signal()

    def __init__(self, config: ShelfConfig, live_session: LiveSessionState | None = None):
        super().__init__()
        self.config = config
        self.live_session = live_session or LiveSessionState.from_config(config, requested=False)
        self._candidate_paths: list[str] = []
        self._proposal_result: runner_bridge.ProposalResult | None = None
        self._last_audit_path: str | None = None
        self._drag_offset: QPoint | None = None
        self._worker: Worker | None = None
        self._collapsed = False
        self._expanded_size = None  # remembered before collapsing
        # Saved-shelf identity for the current working set.
        self._shelf_id: str | None = None
        self._shelf_name = "New shelf"
        self._shelf_status = "draft"
        self._staged_paths: list[str] = []
        self._proposal_path: str | None = None

        self.setWindowTitle("Eagle Intake Shelf")
        flags = Qt.FramelessWindowHint | Qt.Tool
        if config.window.get("always_on_top", True):
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)  # let #Card show rounded corners
        self.resize(config.window.get("width", 340), config.window.get("height", 460))
        self._restore_position()

        self._build_ui()

    # -- UI construction -----------------------------------------------------
    def _build_ui(self) -> None:
        # Translucent window holds a single rounded card; the gap leaves room for
        # the rounded corners to read as a floating shelf.
        outer = QVBoxLayout(self)
        outer.setContentsMargins(7, 7, 7, 7)
        self._card = QFrame()
        self._card.setObjectName("Card")
        outer.addWidget(self._card)

        root = QVBoxLayout(self._card)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)

        # Title bar (drag handle + pin + settings + close-to-tray)
        title_bar = QWidget()
        title_bar.setObjectName("TitleBar")
        bar = QHBoxLayout(title_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)
        icon = QLabel("🦅")
        icon.setObjectName("AppIcon")
        icon.setFixedSize(32, 32)
        icon.setAlignment(Qt.AlignCenter)
        title = QLabel("Eagle Intake Shelf")
        title.setObjectName("TitleLabel")
        title.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._collapse_btn = QPushButton("▾")
        self._collapse_btn.setObjectName("IconButton")
        self._collapse_btn.setFixedSize(28, 28)
        self._collapse_btn.setToolTip("Collapse / expand the shelf")
        self._collapse_btn.clicked.connect(self.toggle_collapsed)
        self._pin = QPushButton("📌")
        self._pin.setObjectName("IconButton")
        self._pin.setFixedSize(28, 28)
        self._pin.setCheckable(True)
        self._pin.setChecked(self.config.window.get("always_on_top", True))
        self._pin.setToolTip("Always on top")
        self._pin.toggled.connect(self._toggle_on_top)
        self._settings_btn = QPushButton("⚙")
        self._settings_btn.setObjectName("IconButton")
        self._settings_btn.setFixedSize(28, 28)
        self._settings_btn.setToolTip("Settings")
        self._settings_btn.clicked.connect(self.settingsRequested.emit)
        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconButton")
        close_btn.setFixedSize(28, 28)
        close_btn.setToolTip("Close shelf (save / discard)")
        close_btn.clicked.connect(self._close_shelf)
        bar.addWidget(icon)
        bar.addWidget(title)
        bar.addWidget(self._collapse_btn)
        bar.addWidget(self._pin)
        bar.addWidget(self._settings_btn)
        bar.addWidget(close_btn)
        root.addWidget(title_bar)

        # Shelf header: name + rename + status badge.
        header = QHBoxLayout()
        header.setSpacing(5)
        self._shelf_name_label = QLabel(self._shelf_name)
        self._shelf_name_label.setObjectName("ShelfName")
        self._rename_btn = QPushButton("✎")
        self._rename_btn.setObjectName("IconButton")
        self._rename_btn.setToolTip("Rename shelf")
        self._rename_btn.clicked.connect(self._rename_shelf)
        self._status_badge = QLabel(self._shelf_status)
        self._status_badge.setObjectName("StatusBadge")
        header.addWidget(self._shelf_name_label)
        header.addWidget(self._rename_btn)
        header.addStretch(1)
        header.addWidget(self._status_badge)
        root.addLayout(header)

        # Collapsed-mode stack preview (hidden until collapsed).
        self._stack_preview = StackPreview()
        self._stack_preview.expandRequested.connect(lambda: self.set_collapsed(False))
        self._stack_preview.setVisible(False)
        root.addWidget(self._stack_preview)

        self._stack = QStackedWidget()
        root.addWidget(self._stack, 1)

        # --- Page 0: intake ---
        intake = QWidget()
        il = QVBoxLayout(intake)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(9)
        self._drop = DropArea()
        self._drop.pathsDropped.connect(self._on_paths_dropped)
        il.addWidget(self._drop)
        # Expanded item view (grid/list) shown once items are on the shelf.
        self._item_view = ItemView(view_mode=self.config.default_view_mode)
        self._item_view.itemsChanged.connect(self._on_items_changed)
        self._item_view.setVisible(False)
        il.addWidget(self._item_view, 1)
        instr_label = QLabel("Instruction (optional)")
        instr_label.setObjectName("SectionLabel")
        il.addWidget(instr_label)
        self._instruction = InstructionBox()
        il.addWidget(self._instruction)
        actions = QWidget()
        actions.setObjectName("BottomActions")
        action_row = QHBoxLayout(actions)
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(10)
        self._create_btn = QPushButton("Create Proposal")
        self._create_btn.setObjectName("Primary")
        self._create_btn.setMinimumHeight(42)
        self._create_btn.setEnabled(False)
        self._create_btn.clicked.connect(self._on_create_proposal)
        self._clear_btn = QPushButton("Clear")
        self._clear_btn.setObjectName("SecondaryAction")
        self._clear_btn.setMinimumHeight(42)
        self._clear_btn.clicked.connect(self._reset)
        action_row.addWidget(self._create_btn)
        action_row.addWidget(self._clear_btn)
        il.addWidget(actions)
        self._stack.addWidget(intake)

        # --- Page 1: review ---
        self._review = ReviewView(
            live_writes_enabled=self.live_session.active,
            live_pilot_enabled=bool(self.config.live_pilot_enabled),
            live_pilot_continuation_enabled=bool(self.config.live_pilot_continuation_enabled),
        )
        self._review.backClicked.connect(self._reset)
        self._review.approveClicked.connect(self._on_approve)
        self._stack.addWidget(self._review)

        # --- Page 2: busy/result ---
        self._status_page = QWidget()
        self._status_page.setObjectName("StatusPanel")
        sl = QVBoxLayout(self._status_page)
        sl.setContentsMargins(14, 14, 14, 14)
        sl.setSpacing(10)
        self._status_label = QLabel("")
        self._status_label.setWordWrap(True)
        self._status_label.setAlignment(Qt.AlignTop)
        self._status_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        sl.addWidget(self._status_label, 1)
        audit_row = QHBoxLayout()
        self._open_audit_btn = QPushButton("Open audit log")
        self._open_audit_btn.setVisible(False)
        self._open_audit_btn.clicked.connect(self.open_last_audit)
        self._copy_audit_btn = QPushButton("Copy audit log path")
        self._copy_audit_btn.setVisible(False)
        self._copy_audit_btn.clicked.connect(self._copy_audit_path)
        audit_row.addWidget(self._open_audit_btn)
        audit_row.addWidget(self._copy_audit_btn)
        sl.addLayout(audit_row)
        self._status_back = QPushButton("Done")
        self._status_back.clicked.connect(self._reset)
        sl.addWidget(self._status_back)
        self._stack.addWidget(self._status_page)

        self._set_state("IDLE")

    # -- state ---------------------------------------------------------------
    def _set_state(self, state: str) -> None:
        self._state = state
        if state in ("IDLE", "COLLECTED"):
            self._stack.setCurrentIndex(0)
        elif state == "REVIEW":
            self._stack.setCurrentIndex(1)
        else:  # PROPOSING / APPLYING / DONE / ERROR
            self._stack.setCurrentIndex(2)
        log.info("state -> %s", state)

    # -- intake handlers -----------------------------------------------------
    def _on_paths_dropped(self, paths: list[str]) -> None:
        depth = self.config.folder_recurse_depth
        new = staging.expand_candidates(paths, recurse_depth=depth)
        # Accumulate onto the shelf rather than replacing (dedupe by path).
        existing = set(self._candidate_paths)
        for p in new:
            if p not in existing:
                self._candidate_paths.append(p)
                existing.add(p)
        self._refresh_shelf()
        self._set_state("COLLECTED" if self._candidate_paths else "IDLE")

    def _refresh_shelf(self) -> None:
        """Sync the drop badge, item view, and stack preview to candidate_paths."""
        items = shelf_models.build_items(self._candidate_paths)
        count = len(items)
        self._drop.set_count(count)
        self._item_view.set_items(items)
        self._item_view.setVisible(count > 0)
        self._stack_preview.set_items(items)
        # Shrink the drop strip once items are present so the list gets room.
        self._drop.setMaximumHeight(104 if count > 0 else 16777215)
        self._create_btn.setEnabled(count > 0)

    def _on_items_changed(self, remaining_paths: list[str]) -> None:
        """User removed item(s) from the shelf via the item view."""
        self._candidate_paths = list(remaining_paths)
        self._refresh_shelf()
        if not self._candidate_paths:
            self._set_state("IDLE")
            if self.config.close_when_empty and not self._collapsed:
                self._peek_hide()

    def _on_create_proposal(self) -> None:
        if not self._candidate_paths:
            return
        instruction = self._instruction.instruction()
        self._show_busy("Staging files and generating proposal…")

        def job():
            staged = staging.stage_candidates(
                self._candidate_paths,
                inbox_root=self.config.inbox_root,
                instruction=instruction,
                recurse_depth=self.config.folder_recurse_depth,
            )
            # Hints are advisory; recorded alongside the instruction file already.
            _ = parse_instruction(instruction)
            result = runner_bridge.create_proposal(
                staging_folder=staged["payload_folder"],
                output_prefix=staged["intake_id"],
                runner_dir=self.config.runner_dir,
                expected_count=self.config.expected_count,
                live_dupe_check=True,
            )
            return {"staged": staged, "result": result}

        self._run_worker(job, self._on_proposal_ready)

    def _on_proposal_ready(self, payload: dict) -> None:
        staged = payload["staged"]
        result = payload["result"]
        self._proposal_result = result
        self._staged_paths = [f["dest"] for f in staged.get("files", [])]
        self._proposal_path = result.proposal_json_path
        self._set_shelf_status("proposed")
        self._review.load(result.proposal, result.proposal_md_path)
        self._set_state("REVIEW")

    # -- approve / apply (gated dry-run) -------------------------------------
    def _on_approve(self) -> None:
        if not self._proposal_result:
            return
        if self.live_session.active:
            self._on_live_approve()
            return
        self._show_busy("Running Approve & Import (DRY-RUN — no Eagle writes)…")

        def job():
            return runner_bridge.apply(
                proposal_json_path=self._proposal_result.proposal_json_path,
                expected_count=self.config.expected_count,
                runner_dir=self.config.runner_dir,
                live=False,  # GATED: v1 never performs live writes
            )

        self._run_worker(job, self._on_apply_done)

    def _on_live_approve(self) -> None:
        """Run the pre-approval live gate for a one-item smoke test."""
        assert self._proposal_result is not None
        gate_mode = self._review.selected_live_gate_mode()
        expected_count_before = runner_bridge.get_current_item_count(self.config.runner_dir)
        preflight = runner_bridge.run_live_preflight(
            self._proposal_result.proposal_json_path,
            expected_count_before,
            self.config.runner_dir,
            gate_mode=gate_mode,
            expected_proposal_id=self._proposal_result.proposal.get("proposal_id", ""),
            pilot_enabled=bool(self.config.live_pilot_enabled),
            pilot_proposal_id=self.config.live_pilot_proposal_id,
            pilot_continuation_enabled=bool(self.config.live_pilot_continuation_enabled),
            pilot_continuation_proposal_id=self.config.live_pilot_continuation_proposal_id,
        )
        if not preflight.passed:
            proposal_id = preflight.proposal_id or self._proposal_result.proposal.get("proposal_id", "")
            expected_returned_id_count = getattr(
                preflight, "expected_returned_id_count", preflight.approved_count
            )
            failed_proof = GateProof(
                proposal_id=proposal_id,
                proposal_json_path=self._proposal_result.proposal_json_path,
                live_session=self.live_session,
                approval=ApprovalRecord.from_typed_phrase(proposal_id, ""),
                preflight_passed=False,
                smoke_test=(gate_mode == LiveGateMode.SMOKE and preflight.approved_count == 1),
                gate_mode=gate_mode,
                approved_count=preflight.approved_count,
                expected_count_before=expected_count_before,
                expected_count_after=preflight.expected_count_after,
                expected_returned_id_count=expected_returned_id_count,
                pilot_enabled=bool(self.config.live_pilot_enabled),
                pilot_proposal_id_match=(
                    bool(self.config.live_pilot_proposal_id)
                    and self.config.live_pilot_proposal_id == proposal_id
                ),
                pilot_continuation_enabled=bool(self.config.live_pilot_continuation_enabled),
                pilot_continuation_proposal_id_match=(
                    bool(self.config.live_pilot_continuation_proposal_id)
                    and self.config.live_pilot_continuation_proposal_id == proposal_id
                ),
                pilot_continuation_dry_run_audit_valid=any(
                    c.get("name") == "pilot_continuation_dry_run_audit"
                    and c.get("status") == "PASS"
                    for c in preflight.checks
                ),
                production_proposal_id_match=any(
                    c.get("name") == "production_proposal_id"
                    and c.get("status") == "PASS"
                    for c in preflight.checks
                ),
            )
            logs_dir = os.path.join(
                os.path.dirname(self.config.inbox_root.rstrip("/\\")), "Eagle_Logs"
            )
            try:
                self._last_audit_path = str(runner_bridge.write_live_gate_audit(
                    logs_dir=logs_dir,
                    gate_proof=failed_proof,
                    preflight=preflight.to_dict(),
                    aborted=True,
                    abort_reason="Live preflight failed.",
                ))
            except OSError as e:
                log.warning("Could not write live gate audit: %s", e)
            failures = [c for c in preflight.checks if c.get("status") == "FAIL"]
            detail = "<br>".join(
                f"{c.get('name')}: {c.get('detail')}" for c in failures[:8]
            )
            self._status_label.setText(
                "<b>Live preflight blocked.</b><br>"
                f"{detail or 'Unknown preflight failure.'}"
            )
            self._reset_live_config_to_dry_run("Live session expired after live preflight failure.")
            self._status_back.setText("Back")
            self._set_state("ERROR")
            return

        proposal = self._proposal_result.proposal
        scan = proposal.get("scan_summary", {})
        expected_returned_id_count = getattr(
            preflight, "expected_returned_id_count", preflight.approved_count
        )
        dialog = LiveApprovalDialog(
            proposal_id=preflight.proposal_id or proposal.get("proposal_id", ""),
            proposal_json_path=self._proposal_result.proposal_json_path,
            proposal_md_path=self._proposal_result.proposal_md_path,
            approved_count=preflight.approved_count,
            deferred_count=scan.get("deferred", 0),
            unsupported_count=scan.get("unsupported", 0),
            expected_count_before=expected_count_before,
            expected_count_after=preflight.expected_count_after or expected_count_before,
            expected_returned_id_count=expected_returned_id_count,
            gate_mode=gate_mode,
            audit_destination=os.path.join(
                os.path.dirname(self.config.inbox_root.rstrip("/\\")), "Eagle_Logs"
            ),
            parent=self,
        )
        if dialog.exec() != QDialog.Accepted:
            return

        proof = GateProof(
            proposal_id=preflight.proposal_id or proposal.get("proposal_id", ""),
            proposal_json_path=self._proposal_result.proposal_json_path,
            live_session=self.live_session,
            approval=dialog.approval_record(),
            preflight_passed=preflight.passed,
            smoke_test=(gate_mode == LiveGateMode.SMOKE and preflight.approved_count == 1),
            gate_mode=gate_mode,
            approved_count=preflight.approved_count,
            expected_count_before=expected_count_before,
            expected_count_after=preflight.expected_count_after,
            expected_returned_id_count=expected_returned_id_count,
            pilot_enabled=bool(self.config.live_pilot_enabled),
            pilot_proposal_id_match=(
                bool(self.config.live_pilot_proposal_id)
                and self.config.live_pilot_proposal_id == (preflight.proposal_id or proposal.get("proposal_id", ""))
            ),
            pilot_continuation_enabled=bool(self.config.live_pilot_continuation_enabled),
            pilot_continuation_proposal_id_match=(
                bool(self.config.live_pilot_continuation_proposal_id)
                and self.config.live_pilot_continuation_proposal_id
                == (preflight.proposal_id or proposal.get("proposal_id", ""))
            ),
            pilot_continuation_dry_run_audit_valid=any(
                c.get("name") == "pilot_continuation_dry_run_audit"
                and c.get("status") == "PASS"
                for c in preflight.checks
            ),
            production_proposal_id_match=any(
                c.get("name") == "production_proposal_id"
                and c.get("status") == "PASS"
                for c in preflight.checks
            ),
        )
        if gate_mode == LiveGateMode.PILOT_CONTINUATION:
            busy_text = "Running LIVE pilot continuation…"
        elif gate_mode == LiveGateMode.PILOT:
            busy_text = "Running LIVE pilot…"
        elif gate_mode == LiveGateMode.PRODUCTION:
            busy_text = "Running LIVE production import…"
        else:
            busy_text = "Running LIVE smoke test…"
        self._show_busy(busy_text)

        def job():
            return runner_bridge.apply(
                proposal_json_path=self._proposal_result.proposal_json_path,
                expected_count=expected_count_before,
                runner_dir=self.config.runner_dir,
                live=True,
                gate_proof=proof,
            )

        self._run_worker(job, self._on_apply_done)

    def _on_apply_done(self, view: "runner_bridge.ApplyResultView") -> None:
        # Prefer the exact audit log the runner just wrote (not the proposal file).
        self._last_audit_path = view.audit_log_path
        if not self._last_audit_path:
            self._find_last_audit()
        if view.aborted:
            title = "Live import aborted." if view.mode == "APPLY" else "Dry-run aborted."
            self._status_label.setText(f"<b>{title}</b><br>{view.abort_reason or ''}")
        elif view.mode == "APPLY":
            gate_mode = (
                view.gate_mode.value
                if isinstance(view.gate_mode, LiveGateMode)
                else str(view.gate_mode or "")
            )
            if gate_mode == LiveGateMode.SMOKE.value:
                title = "Live smoke import complete."
                next_status = "live-smoke-complete"
            else:
                title = "Live import complete."
                next_status = "imported"
            write_success_count = view.raw.get("write_success_count", view.imported_count)
            write_failure_count = view.raw.get("write_failure_count", len(view.errors))
            audit_note = (
                "Audit log is available."
                if self._last_audit_path
                else "Audit log path was not resolved."
            )
            self._status_label.setText(
                f"<b>{title}</b><br><br>"
                f"Imported: {view.imported_count}<br>"
                f"Write successes: {write_success_count}<br>"
                f"Write failures: {write_failure_count}<br>"
                f"Errors: {len(view.errors)}<br><br>"
                f"<i>{audit_note}</i>"
            )
            self._set_shelf_status(next_status)
        else:
            self._status_label.setText(
                "<b>Dry-run complete — no Eagle writes were performed.</b><br><br>"
                f"Would import: {view.imported_count}<br>"
                f"Skipped duplicates: {view.deferred_count}<br>"
                f"Errors: {len(view.errors)}<br><br>"
                "<i>Live importing is disabled in v1. Enable it via the separately "
                "approved go-live change.</i>"
            )
            self._set_shelf_status("validated")
        has_audit = bool(self._last_audit_path)
        self._open_audit_btn.setVisible(has_audit)
        self._copy_audit_btn.setVisible(has_audit)
        self._copy_audit_btn.setText("Copy audit log path")
        if view.mode == "APPLY":
            self._reset_live_config_to_dry_run("Live session expired after one live attempt.")
        self._status_back.setText("Done")
        self._set_state("DONE")

    def _reset_live_config_to_dry_run(self, reason: str) -> None:
        self.config.live_writes_enabled = False
        self.config.live_pilot_enabled = False
        self.config.live_pilot_proposal_id = ""
        self.config.live_pilot_continuation_enabled = False
        self.config.live_pilot_continuation_proposal_id = ""
        self.config.save()
        self.live_session = LiveSessionState(
            requested=False,
            persistent_enabled=False,
            active=False,
            block_reason=reason,
        )

    # -- worker plumbing -----------------------------------------------------
    def _run_worker(self, fn, on_success) -> None:
        self._worker = Worker(fn)
        self._worker.succeeded.connect(on_success)
        self._worker.failed.connect(self._on_worker_error)
        self._worker.start()

    def _on_worker_error(self, message: str) -> None:
        if self.live_session.active:
            self._reset_live_config_to_dry_run("Live session expired after a live worker error.")
        self._status_label.setText(f"<b>Error</b><br>{message}")
        self._open_audit_btn.setVisible(False)
        self._copy_audit_btn.setVisible(False)
        self._status_back.setText("Back")
        self._set_state("ERROR")

    def _copy_audit_path(self) -> None:
        if not self._last_audit_path:
            self._find_last_audit()
        if self._last_audit_path:
            QApplication.clipboard().setText(os.path.abspath(self._last_audit_path))
            self._copy_audit_btn.setText("Copied ✓")

    def _show_busy(self, message: str) -> None:
        self._status_label.setText(message)
        self._open_audit_btn.setVisible(False)
        self._copy_audit_btn.setVisible(False)
        self._status_back.setText("Back")
        self._set_state("PROPOSING")

    # -- audit ---------------------------------------------------------------
    def _find_last_audit(self) -> None:
        try:
            logs_dir = os.path.join(
                os.path.dirname(self.config.inbox_root.rstrip("/")), "Eagle_Logs"
            )
            if not os.path.isdir(logs_dir):
                return
            jsons = [os.path.join(logs_dir, f) for f in os.listdir(logs_dir)
                     if f.endswith(".json")]
            if jsons:
                self._last_audit_path = max(jsons, key=os.path.getmtime)
        except OSError:
            pass

    def open_last_audit(self) -> None:
        if not self._last_audit_path:
            self._find_last_audit()
        if self._last_audit_path and os.path.exists(self._last_audit_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._last_audit_path))

    # -- misc ----------------------------------------------------------------
    def _reset(self) -> None:
        """Clear the working set AND start a fresh, unsaved shelf identity."""
        self._candidate_paths = []
        self._proposal_result = None
        self._staged_paths = []
        self._proposal_path = None
        self._last_audit_path = None
        self._shelf_id = None
        self._shelf_name = "New shelf"
        self._shelf_status = "draft"
        self._instruction.clear()
        self._update_shelf_header()
        self._refresh_shelf()
        self._set_state("IDLE")

    # -- saved shelves -------------------------------------------------------
    def _update_shelf_header(self) -> None:
        self._shelf_name_label.setText(self._shelf_name)
        self._status_badge.setText(self._shelf_status)

    def _set_shelf_status(self, status: str) -> None:
        self._shelf_status = status
        self._update_shelf_header()
        # Keep an existing saved record in sync as the status advances.
        if self._shelf_id:
            self.save_current_shelf(announce=False)

    def _rename_shelf(self) -> None:
        name, ok = QInputDialog.getText(self, "Rename shelf", "Shelf name:",
                                        text=self._shelf_name)
        if ok and name.strip():
            self._shelf_name = name.strip()
            self._update_shelf_header()
            if self._shelf_id:
                self.save_current_shelf(announce=False)

    def _default_shelf_name(self) -> str:
        if self._candidate_paths:
            base = os.path.basename(self._candidate_paths[0].rstrip("/\\"))
            return base or "Untitled shelf"
        return "Untitled shelf"

    def save_current_shelf(self, announce: bool = True) -> "saved_shelves.SavedShelf | None":
        """Persist the current working set as a saved shelf (local-only, no Eagle)."""
        if not self._candidate_paths and not self._staged_paths:
            return None
        if self._shelf_name in ("", "New shelf"):
            self._shelf_name = self._default_shelf_name()
        existing = saved_shelves.load(self._shelf_id) if self._shelf_id else None
        if existing is None:
            shelf = saved_shelves.SavedShelf.create(
                display_name=self._shelf_name,
                source_paths=self._candidate_paths,
                staged_paths=self._staged_paths,
                instruction=self._instruction.instruction(),
                status=self._shelf_status,
            )
        else:
            shelf = existing
            shelf.display_name = self._shelf_name
            shelf.source_paths = list(self._candidate_paths)
            shelf.staged_paths = list(self._staged_paths)
            shelf.instruction = self._instruction.instruction()
            shelf.status = self._shelf_status
        shelf.proposal_path = self._proposal_path
        shelf.audit_log_path = self._last_audit_path
        saved_shelves.save(shelf)
        self._shelf_id = shelf.shelf_id
        self._update_shelf_header()
        if announce:
            log.info("Shelf saved: %s", shelf.shelf_id)
        return shelf

    def reopen_shelf(self, shelf_id: str) -> None:
        """Restore a saved shelf into the current view."""
        shelf = saved_shelves.load(shelf_id)
        if not shelf:
            QMessageBox.warning(self, "Saved shelves", "That shelf could not be loaded.")
            return
        self._shelf_id = shelf.shelf_id
        self._shelf_name = shelf.display_name
        self._shelf_status = shelf.status if shelf.status != "archived" else "draft"
        self._proposal_path = shelf.proposal_path
        self._last_audit_path = shelf.audit_log_path
        self._staged_paths = list(shelf.staged_paths)
        self._candidate_paths = shelf.restore_paths()
        self._instruction.setPlainText(shelf.instruction)
        self._proposal_result = None
        self._update_shelf_header()
        self._refresh_shelf()
        if self._shelf_status == "proposed":
            self._restore_saved_proposal_review(shelf)
        else:
            self._set_state("COLLECTED" if self._candidate_paths else "IDLE")
        self.show()
        self.raise_()
        self.activateWindow()
        log.info("Reopened shelf %s (%d items restored)", shelf_id,
                 len(self._candidate_paths))

    def _restore_saved_proposal_review(self, shelf: "saved_shelves.SavedShelf") -> None:
        """Restore an existing proposed shelf without regenerating its proposal."""
        if not shelf.proposal_path:
            self._show_saved_proposal_restore_error(
                "Saved shelf is proposed but has no proposal_path."
            )
            return
        try:
            result = runner_bridge.load_existing_proposal(shelf.proposal_path)
        except Exception as e:
            log.warning("Could not restore proposal for shelf %s: %s", shelf.shelf_id, e)
            self._show_saved_proposal_restore_error(str(e))
            return
        self._proposal_result = result
        self._proposal_path = result.proposal_json_path
        self._review.load(result.proposal, result.proposal_md_path)
        self._set_state("REVIEW")

    def _show_saved_proposal_restore_error(self, detail: str) -> None:
        self._proposal_result = None
        self._status_label.setText(
            "<b>Saved shelf could not restore existing proposal.</b><br>"
            f"{detail}"
        )
        self._status_back.setText("Back")
        self._set_state("ERROR")

    # -- collapsed / expanded shelf -----------------------------------------
    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self._collapsed)

    def set_collapsed(self, collapsed: bool) -> None:
        if collapsed == self._collapsed:
            return
        self._collapsed = collapsed
        if collapsed:
            self._expanded_size = (self.width(), self.height())
            self._stack.setVisible(False)
            self._stack_preview.setVisible(True)
            self._collapse_btn.setText("▴")
            self.resize(max(self.width(), 240), 150)
        else:
            self._stack.setVisible(True)
            self._stack_preview.setVisible(False)
            self._collapse_btn.setText("▾")
            if self._expanded_size:
                self.resize(*self._expanded_size)
        log.info("collapsed=%s", collapsed)

    def _toggle_on_top(self, on: bool) -> None:
        was_visible = self.isVisible()
        flags = self.windowFlags()
        if on:
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        self.config.window["always_on_top"] = on
        self.setWindowFlags(flags)
        if was_visible:  # changing flags hides the window; only re-show if it was up
            self.show()

    def set_always_on_top(self, on: bool) -> None:
        """Public setter used by Settings; keeps the pin control in sync."""
        if self._pin.isChecked() != on:
            self._pin.setChecked(on)  # emits toggled -> _toggle_on_top
        else:
            self._toggle_on_top(on)

    def apply_view_mode(self, mode: str) -> None:
        """Apply the default item view mode (grid/list) if the item view exists."""
        self.config.default_view_mode = mode
        view = getattr(self, "_item_view", None)
        if view is not None:
            view.set_view_mode(mode)

    def _peek_hide(self) -> None:
        """Hide to tray WITHOUT touching the working set (quick toggle/peek)."""
        self._save_position()
        self.hide()
        self.closedToTray.emit()

    def _close_shelf(self) -> None:
        """Close the shelf: save or prompt if it has items, then reset and hide."""
        has_items = bool(self._candidate_paths or self._staged_paths)
        if has_items:
            if self.config.save_when_closed:
                self.save_current_shelf(announce=True)
            else:
                choice = QMessageBox.question(
                    self, "Close shelf",
                    "This shelf has items. Save it before closing?",
                    QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                    QMessageBox.Save,
                )
                if choice == QMessageBox.Cancel:
                    return
                if choice == QMessageBox.Save:
                    self.save_current_shelf(announce=True)
                # Discard: fall through without saving.
        self._save_position()
        self._reset()
        self.hide()
        self.closedToTray.emit()

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self._peek_hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    # -- frameless drag-to-move ---------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None

    def _restore_position(self) -> None:
        x = self.config.window.get("last_x")
        y = self.config.window.get("last_y")
        if isinstance(x, int) and isinstance(y, int):
            self.move(x, y)

    def _save_position(self) -> None:
        pos = self.frameGeometry().topLeft()
        self.config.save_window_position(pos.x(), pos.y())

    def closeEvent(self, event):
        # Treat window close as "close shelf" (save/prompt); app exits via tray Quit.
        event.ignore()
        self._close_shelf()
