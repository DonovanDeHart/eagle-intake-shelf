"""MainWindow-level saved-shelf lifecycle: save, restore, close-with-items."""
import json
from pathlib import Path

import pytest


def _qt_app():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store(tmp_path, monkeypatch):
    from eagle_intake_shelf import config
    from eagle_intake_shelf import runner_bridge
    from eagle_intake_shelf import saved_shelves
    temp_config_dir = tmp_path / "config"
    temp_config_dir.mkdir()
    monkeypatch.setattr(config, "_CONFIG_DIR", temp_config_dir)
    monkeypatch.setattr(
        runner_bridge,
        "_ALLOWED_PROPOSAL_ROOTS",
        (tmp_path / "Staging" / "Eagle_Metadata_Workbench",),
    )
    monkeypatch.setattr(saved_shelves, "_STORE_DIR", Path(tmp_path / "shelves"))
    return tmp_path


def test_lifecycle_tests_redirect_config_writes_to_temp_path(store):
    from eagle_intake_shelf import config

    assert config._CONFIG_DIR == store / "config"


def _window(store, tmp_path):
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.main_window import MainWindow
    cfg = ShelfConfig()
    return MainWindow(cfg)


def _live_window(store, tmp_path):
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import LiveSessionState
    from eagle_intake_shelf.main_window import MainWindow
    cfg = ShelfConfig(live_writes_enabled=True)
    return MainWindow(cfg, live_session=LiveSessionState.from_config(cfg, requested=True))


def _write_existing_proposal(tmp_path, proposal_id="intake_20260525T101628Z", status="PROPOSED"):
    workbench = tmp_path / "Staging" / "Eagle_Metadata_Workbench"
    workbench.mkdir(parents=True, exist_ok=True)
    proposal_path = workbench / f"{proposal_id}.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": proposal_id,
        "status": status,
        "scan_summary": {"approved": 3, "deferred": 0, "unsupported": 0},
        "approved_candidates": [
            {"filename": "a.pdf", "path": str(tmp_path / "a.pdf")},
            {"filename": "b.pdf", "path": str(tmp_path / "b.pdf")},
            {"filename": "c.pdf", "path": str(tmp_path / "c.pdf")},
        ],
    }), encoding="utf-8")
    return proposal_path


def _save_proposed_shelf(tmp_path, proposal_path):
    from eagle_intake_shelf import saved_shelves

    files = []
    for name in ("a.pdf", "b.pdf", "c.pdf"):
        p = tmp_path / name
        p.write_bytes(b"%PDF-1.4 test")
        files.append(str(p))
    shelf = saved_shelves.SavedShelf.create(
        display_name="Pilot PDFs",
        source_paths=files,
        instruction="collection:research-pdfs",
        status="proposed",
    )
    shelf.proposal_path = str(proposal_path)
    saved_shelves.save(shelf)
    return shelf


def test_save_and_reopen_round_trip(store, tmp_path):
    w = _window(store, tmp_path)
    paths = []
    for n in ("a.png", "b.txt"):
        p = tmp_path / n
        p.write_bytes(b"x")
        paths.append(str(p))
    w._on_paths_dropped(paths)
    w._instruction.setPlainText("selfies, approved")
    w._shelf_name = "June batch"

    shelf = w.save_current_shelf(announce=False)
    assert shelf is not None
    sid = shelf.shelf_id

    # New window reopens it.
    w2 = _window(store, tmp_path)
    w2.reopen_shelf(sid)
    assert w2._shelf_name == "June batch"
    assert len(w2._candidate_paths) == 2
    assert w2._instruction.instruction() == "selfies, approved"
    assert w2._status_badge.text() in ("draft", "proposed", "validated")


def test_reopen_proposed_shelf_restores_existing_proposal_review(store, tmp_path):
    proposal_path = _write_existing_proposal(tmp_path)
    shelf = _save_proposed_shelf(tmp_path, proposal_path)

    w = _window(store, tmp_path)
    w.reopen_shelf(shelf.shelf_id)

    assert w._state == "REVIEW"
    assert w._proposal_result is not None
    assert w._proposal_result.proposal["proposal_id"] == "intake_20260525T101628Z"
    assert w._proposal_result.proposal_json_path == str(proposal_path)
    assert w._proposal_path == str(proposal_path)


def test_reopen_proposed_shelf_does_not_generate_new_proposal(monkeypatch, store, tmp_path):
    from eagle_intake_shelf import runner_bridge

    proposal_path = _write_existing_proposal(tmp_path)
    shelf = _save_proposed_shelf(tmp_path, proposal_path)
    monkeypatch.setattr(
        runner_bridge,
        "create_proposal",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not regenerate")),
    )

    w = _window(store, tmp_path)
    w.reopen_shelf(shelf.shelf_id)

    assert w._state == "REVIEW"
    assert w._proposal_result.proposal["proposal_id"] == "intake_20260525T101628Z"


def test_reopen_proposed_shelf_missing_proposal_fails_safely(store, tmp_path):
    missing = tmp_path / "Staging" / "Eagle_Metadata_Workbench" / "missing.json"
    shelf = _save_proposed_shelf(tmp_path, missing)

    w = _window(store, tmp_path)
    w.reopen_shelf(shelf.shelf_id)

    assert w._state == "ERROR"
    assert w._proposal_result is None
    assert "could not restore existing proposal" in w._status_label.text().lower()


def test_reopen_proposed_shelf_invalid_status_fails_safely(store, tmp_path):
    proposal_path = _write_existing_proposal(tmp_path, status="DRAFT")
    shelf = _save_proposed_shelf(tmp_path, proposal_path)

    w = _window(store, tmp_path)
    w.reopen_shelf(shelf.shelf_id)

    assert w._state == "ERROR"
    assert w._proposal_result is None
    assert "proposal status" in w._status_label.text().lower()


def test_close_with_items_autosaves_when_configured(store, tmp_path):
    from eagle_intake_shelf import saved_shelves
    w = _window(store, tmp_path)
    w.config.save_when_closed = True
    p = tmp_path / "c.txt"
    p.write_bytes(b"x")
    w._on_paths_dropped([str(p)])
    assert len(w._candidate_paths) == 1

    w._close_shelf()  # save_when_closed=True -> auto-save, no dialog
    rows = saved_shelves.list_index(include_archived=True)
    assert len(rows) == 1
    # After closing, the working set is reset for a fresh next shelf.
    assert w._candidate_paths == []


def test_status_advances_to_validated_label(store, tmp_path):
    w = _window(store, tmp_path)
    w._set_shelf_status("validated")
    assert w._status_badge.text() == "validated"


def test_window_live_session_defaults_inactive(store, tmp_path):
    w = _window(store, tmp_path)
    assert w.live_session.active is False


def test_persistent_live_config_without_session_still_shows_dry_run(store, tmp_path):
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.main_window import MainWindow

    w = MainWindow(ShelfConfig(live_writes_enabled=True))
    proposal = {
        "scan_summary": {"approved": 1, "deferred": 0, "unsupported": 0},
        "approved_candidates": [{"filename": "smoke.png"}],
    }
    w._review.load(proposal, md_path=None)

    assert w.live_session.active is False
    assert w._review._approve.text().replace("&&", "&") == "Validate Dry Run"


def test_live_approve_runs_preflight_before_apply(monkeypatch, store, tmp_path):
    from dataclasses import dataclass
    from PySide6.QtWidgets import QDialog
    from eagle_intake_shelf import main_window, runner_bridge

    w = _live_window(store, tmp_path)
    proposal = {
        "proposal_id": "proposal_a",
        "scan_summary": {"approved": 1, "deferred": 0, "unsupported": 0},
        "approved_candidates": [{"filename": "smoke.png"}],
    }
    w._proposal_result = runner_bridge.ProposalResult(
        proposal=proposal,
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.md",
    )
    events = []

    @dataclass
    class FakePreflight:
        passed: bool = True
        proposal_id: str = "proposal_a"
        approved_count: int = 1
        expected_count_after: int = 348
        checks: list = None

        def to_dict(self):
            return {"passed": self.passed}

    class FakeDialog:
        def __init__(self, **kwargs):
            events.append((
                "dialog",
                kwargs["proposal_id"],
                kwargs["expected_count_before"],
                kwargs["expected_count_after"],
            ))

        def exec(self):
            return QDialog.Accepted

        def approval_record(self):
            from eagle_intake_shelf.live_gate import ApprovalRecord
            return ApprovalRecord.from_typed_phrase(
                "proposal_a", "ENABLE LIVE IMPORT FOR proposal_a")

    def fake_preflight(*args, **kwargs):
        events.append(("preflight", args[0], args[1]))
        return FakePreflight(checks=[])

    def fake_apply(**kwargs):
        events.append(("apply", kwargs["live"], kwargs["gate_proof"].valid, kwargs["expected_count"]))
        return runner_bridge.ApplyResultView(
            aborted=False,
            abort_reason=None,
            mode="APPLY",
            imported_count=1,
            deferred_count=0,
            errors=[],
            raw={},
            audit_log_path=None,
        )

    monkeypatch.setattr(runner_bridge, "get_current_item_count", lambda runner_dir: 347)
    monkeypatch.setattr(runner_bridge, "run_live_preflight", fake_preflight)
    monkeypatch.setattr(runner_bridge, "apply", fake_apply)
    monkeypatch.setattr(main_window, "LiveApprovalDialog", FakeDialog)
    monkeypatch.setattr(w, "_run_worker", lambda fn, on_success: on_success(fn()))

    w._on_approve()

    assert events == [
        ("preflight", "B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json", 347),
        ("dialog", "proposal_a", 347, 348),
        ("apply", True, True, 347),
    ]


def test_live_pilot_selection_passes_pilot_gate_mode(monkeypatch, store, tmp_path):
    from dataclasses import dataclass
    from PySide6.QtWidgets import QDialog
    from eagle_intake_shelf import main_window, runner_bridge
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import LiveGateMode, LiveSessionState
    from eagle_intake_shelf.main_window import MainWindow

    pytest.importorskip("PySide6")
    _qt_app()
    cfg = ShelfConfig(
        live_writes_enabled=True,
        live_pilot_enabled=True,
        live_pilot_proposal_id="proposal_a",
    )
    w = MainWindow(cfg, live_session=LiveSessionState.from_config(cfg, requested=True))
    proposal = {
        "proposal_id": "proposal_a",
        "scan_summary": {"approved": 3, "deferred": 0, "unsupported": 0},
        "approved_candidates": [{"filename": "a.pdf"}, {"filename": "b.pdf"}, {"filename": "c.pdf"}],
    }
    w._proposal_result = runner_bridge.ProposalResult(
        proposal=proposal,
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.md",
    )
    w._review.load(proposal, md_path=None)
    w._review._live_pilot.setChecked(True)
    events = []

    @dataclass
    class FakePreflight:
        passed: bool = True
        proposal_id: str = "proposal_a"
        approved_count: int = 3
        expected_count_after: int = 352
        expected_returned_id_count: int = 3
        checks: list = None

        def to_dict(self):
            return {"passed": self.passed}

    class FakeDialog:
        def __init__(self, **kwargs):
            events.append(("dialog", kwargs["gate_mode"], kwargs["expected_returned_id_count"]))

        def exec(self):
            return QDialog.Accepted

        def approval_record(self):
            from eagle_intake_shelf.live_gate import ApprovalRecord
            return ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a")

    def fake_preflight(*args, **kwargs):
        events.append((
            "preflight",
            kwargs["gate_mode"],
            kwargs["pilot_enabled"],
            kwargs["pilot_proposal_id"],
        ))
        return FakePreflight(checks=[])

    def fake_apply(**kwargs):
        events.append(("apply", kwargs["gate_proof"].gate_mode, kwargs["gate_proof"].approved_count))
        return runner_bridge.ApplyResultView(
            aborted=False,
            abort_reason=None,
            mode="APPLY",
            imported_count=3,
            deferred_count=0,
            errors=[],
            raw={},
            audit_log_path=None,
        )

    monkeypatch.setattr(runner_bridge, "get_current_item_count", lambda runner_dir: 349)
    monkeypatch.setattr(runner_bridge, "run_live_preflight", fake_preflight)
    monkeypatch.setattr(runner_bridge, "apply", fake_apply)
    monkeypatch.setattr(main_window, "LiveApprovalDialog", FakeDialog)
    monkeypatch.setattr(w, "_run_worker", lambda fn, on_success: on_success(fn()))

    w._on_approve()

    assert events == [
        ("preflight", LiveGateMode.PILOT, True, "proposal_a"),
        ("dialog", LiveGateMode.PILOT, 3),
        ("apply", LiveGateMode.PILOT, 3),
    ]


def test_live_pilot_continuation_selection_passes_continuation_gate_mode(monkeypatch, store, tmp_path):
    from dataclasses import dataclass
    from PySide6.QtWidgets import QDialog
    from eagle_intake_shelf import main_window, runner_bridge
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import LiveGateMode, LiveSessionState
    from eagle_intake_shelf.main_window import MainWindow

    pytest.importorskip("PySide6")
    _qt_app()
    cfg = ShelfConfig(
        live_writes_enabled=True,
        live_pilot_continuation_enabled=True,
        live_pilot_continuation_proposal_id="proposal_cont",
    )
    w = MainWindow(cfg, live_session=LiveSessionState.from_config(cfg, requested=True))
    proposal = {
        "proposal_id": "proposal_cont",
        "scan_summary": {"approved": 2, "deferred": 0, "unsupported": 0},
        "approved_candidates": [{"filename": "b.pdf"}, {"filename": "c.pdf"}],
    }
    w._proposal_result = runner_bridge.ProposalResult(
        proposal=proposal,
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_cont.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_cont.md",
    )
    w._review.load(proposal, md_path=None)
    w._review._live_pilot_continuation.setChecked(True)
    events = []

    @dataclass
    class FakePreflight:
        passed: bool = True
        proposal_id: str = "proposal_cont"
        approved_count: int = 2
        expected_count_after: int = 352
        expected_returned_id_count: int = 2
        checks: list = None

        def to_dict(self):
            return {"passed": self.passed}

    class FakeDialog:
        def __init__(self, **kwargs):
            events.append(("dialog", kwargs["gate_mode"], kwargs["expected_returned_id_count"]))

        def exec(self):
            return QDialog.Accepted

        def approval_record(self):
            from eagle_intake_shelf.live_gate import ApprovalRecord
            return ApprovalRecord.from_typed_phrase(
                "proposal_cont",
                "ENABLE LIVE IMPORT FOR proposal_cont",
            )

    def fake_preflight(*args, **kwargs):
        events.append((
            "preflight",
            kwargs["gate_mode"],
            kwargs["pilot_continuation_enabled"],
            kwargs["pilot_continuation_proposal_id"],
        ))
        return FakePreflight(checks=[{
            "name": "pilot_continuation_dry_run_audit",
            "status": "PASS",
            "detail": "2/2 items processed",
        }])

    def fake_apply(**kwargs):
        proof = kwargs["gate_proof"]
        events.append((
            "apply",
            proof.gate_mode,
            proof.approved_count,
            proof.pilot_continuation_dry_run_audit_valid,
        ))
        return runner_bridge.ApplyResultView(
            aborted=False,
            abort_reason=None,
            mode="APPLY",
            imported_count=2,
            deferred_count=0,
            errors=[],
            raw={},
            audit_log_path=None,
        )

    monkeypatch.setattr(runner_bridge, "get_current_item_count", lambda runner_dir: 350)
    monkeypatch.setattr(runner_bridge, "run_live_preflight", fake_preflight)
    monkeypatch.setattr(runner_bridge, "apply", fake_apply)
    monkeypatch.setattr(main_window, "LiveApprovalDialog", FakeDialog)
    monkeypatch.setattr(w, "_run_worker", lambda fn, on_success: on_success(fn()))

    w._on_approve()

    assert events == [
        ("preflight", LiveGateMode.PILOT_CONTINUATION, True, "proposal_cont"),
        ("dialog", LiveGateMode.PILOT_CONTINUATION, 2),
        ("apply", LiveGateMode.PILOT_CONTINUATION, 2, True),
    ]


def test_live_production_selection_passes_proposal_id_match_to_gate(monkeypatch, store, tmp_path):
    from dataclasses import dataclass
    from PySide6.QtWidgets import QDialog
    from eagle_intake_shelf import main_window, runner_bridge
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import LiveGateMode, LiveSessionState
    from eagle_intake_shelf.main_window import MainWindow

    pytest.importorskip("PySide6")
    _qt_app()
    cfg = ShelfConfig(live_writes_enabled=True)
    w = MainWindow(cfg, live_session=LiveSessionState.from_config(cfg, requested=True))
    proposal = {
        "proposal_id": "proposal_prod",
        "scan_summary": {"approved": 2, "deferred": 0, "unsupported": 0},
        "approved_candidates": [{"filename": "a.png"}, {"filename": "b.png"}],
    }
    w._proposal_result = runner_bridge.ProposalResult(
        proposal=proposal,
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_prod.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_prod.md",
    )
    w._review.load(proposal, md_path=None)
    w._review._live_production.setChecked(True)
    events = []

    @dataclass
    class FakePreflight:
        passed: bool = True
        proposal_id: str = "proposal_prod"
        approved_count: int = 2
        expected_count_after: int = 357
        expected_returned_id_count: int = 2
        checks: list = None

        def to_dict(self):
            return {"passed": self.passed}

    class FakeDialog:
        def __init__(self, **kwargs):
            events.append(("dialog", kwargs["gate_mode"], kwargs["expected_returned_id_count"]))

        def exec(self):
            return QDialog.Accepted

        def approval_record(self):
            from eagle_intake_shelf.live_gate import ApprovalRecord
            return ApprovalRecord.from_typed_phrase("proposal_prod", "ENABLE LIVE IMPORT FOR proposal_prod")

    def fake_preflight(*args, **kwargs):
        events.append((
            "preflight",
            kwargs["gate_mode"],
            kwargs["expected_proposal_id"],
        ))
        return FakePreflight(checks=[
            {"name": "production_proposal_id", "status": "PASS", "detail": "proposal_prod"},
        ])

    def fake_apply(**kwargs):
        proof = kwargs["gate_proof"]
        events.append((
            "apply",
            proof.gate_mode,
            proof.production_proposal_id_match,
            proof.approved_count,
        ))
        return runner_bridge.ApplyResultView(
            aborted=False,
            abort_reason=None,
            mode="APPLY",
            imported_count=2,
            deferred_count=0,
            errors=[],
            raw={},
            audit_log_path=None,
        )

    monkeypatch.setattr(runner_bridge, "get_current_item_count", lambda runner_dir: 355)
    monkeypatch.setattr(runner_bridge, "run_live_preflight", fake_preflight)
    monkeypatch.setattr(runner_bridge, "apply", fake_apply)
    monkeypatch.setattr(main_window, "LiveApprovalDialog", FakeDialog)
    monkeypatch.setattr(w, "_run_worker", lambda fn, on_success: on_success(fn()))

    w._on_approve()

    assert events == [
        ("preflight", LiveGateMode.PRODUCTION, "proposal_prod"),
        ("dialog", LiveGateMode.PRODUCTION, 2),
        ("apply", LiveGateMode.PRODUCTION, True, 2),
    ]


def test_live_pilot_continuation_apply_completion_uses_live_copy_and_imported_status(store, tmp_path):
    from eagle_intake_shelf import runner_bridge
    from eagle_intake_shelf.live_gate import LiveGateMode

    w = _window(store, tmp_path)
    w._on_apply_done(runner_bridge.ApplyResultView(
        aborted=False,
        abort_reason=None,
        mode="APPLY",
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        imported_count=1,
        deferred_count=0,
        errors=[],
        raw={"write_success_count": 1, "write_failure_count": 0},
        audit_log_path="B:/AI/Staging/Eagle_Logs/proposal_apply_audit.json",
    ))

    text = w._status_label.text()
    assert "Live import complete" in text
    assert "Dry-run complete" not in text
    assert "no Eagle writes were performed" not in text
    assert "Live importing is disabled in v1" not in text
    assert "Imported: 1" in text
    assert "Write failures: 0" in text
    assert "Audit log is available" in text
    assert w._status_badge.text() == "imported"


def test_dry_run_apply_completion_keeps_no_write_copy_and_validated_status(store, tmp_path):
    from eagle_intake_shelf import runner_bridge

    w = _window(store, tmp_path)
    w._on_apply_done(runner_bridge.ApplyResultView(
        aborted=False,
        abort_reason=None,
        mode="DRY-RUN",
        imported_count=1,
        deferred_count=0,
        errors=[],
        raw={},
        audit_log_path="B:/AI/Staging/Eagle_Logs/proposal_audit.json",
    ))

    text = w._status_label.text()
    assert "Dry-run complete" in text
    assert "no Eagle writes were performed" in text
    assert "Would import: 1" in text
    assert w._status_badge.text() == "validated"


def test_live_smoke_apply_completion_keeps_smoke_status(store, tmp_path):
    from eagle_intake_shelf import runner_bridge
    from eagle_intake_shelf.live_gate import LiveGateMode

    w = _window(store, tmp_path)
    w._on_apply_done(runner_bridge.ApplyResultView(
        aborted=False,
        abort_reason=None,
        mode="APPLY",
        gate_mode=LiveGateMode.SMOKE,
        imported_count=1,
        deferred_count=0,
        errors=[],
        raw={"write_success_count": 1, "write_failure_count": 0},
        audit_log_path="B:/AI/Staging/Eagle_Logs/proposal_apply_audit.json",
    ))

    assert "Live smoke import complete" in w._status_label.text()
    assert w._status_badge.text() == "live-smoke-complete"


def test_live_apply_completion_resets_live_config_to_safe_defaults(store, tmp_path):
    from eagle_intake_shelf import config, runner_bridge
    from eagle_intake_shelf.live_gate import LiveGateMode

    w = _live_window(store, tmp_path)
    w.config.live_pilot_enabled = True
    w.config.live_pilot_proposal_id = "proposal_a"
    w.config.live_pilot_continuation_enabled = True
    w.config.live_pilot_continuation_proposal_id = "proposal_b"

    w._on_apply_done(runner_bridge.ApplyResultView(
        aborted=False,
        abort_reason=None,
        mode="APPLY",
        gate_mode=LiveGateMode.PRODUCTION,
        imported_count=2,
        deferred_count=0,
        errors=[],
        raw={"write_success_count": 2, "write_failure_count": 0},
        audit_log_path="B:/AI/Staging/Eagle_Logs/proposal_apply_audit.json",
    ))

    saved = json.loads((config._CONFIG_DIR / "shelf_config.json").read_text(encoding="utf-8"))
    assert saved["live_writes_enabled"] is False
    assert saved["live_pilot_enabled"] is False
    assert saved["live_pilot_proposal_id"] == ""
    assert saved["live_pilot_continuation_enabled"] is False
    assert saved["live_pilot_continuation_proposal_id"] == ""
    assert w.live_session.active is False


def test_live_worker_error_resets_live_config_to_safe_defaults(store, tmp_path):
    from eagle_intake_shelf import config

    w = _live_window(store, tmp_path)
    w.config.live_pilot_enabled = True
    w.config.live_pilot_proposal_id = "proposal_a"

    w._on_worker_error("simulated live worker failure")

    saved = json.loads((config._CONFIG_DIR / "shelf_config.json").read_text(encoding="utf-8"))
    assert saved["live_writes_enabled"] is False
    assert saved["live_pilot_enabled"] is False
    assert saved["live_pilot_proposal_id"] == ""
    assert saved["live_pilot_continuation_enabled"] is False
    assert saved["live_pilot_continuation_proposal_id"] == ""
    assert w.live_session.active is False


def test_live_preflight_failure_writes_gate_audit(monkeypatch, store, tmp_path):
    from dataclasses import dataclass
    from eagle_intake_shelf import config
    from eagle_intake_shelf import main_window, runner_bridge

    w = _live_window(store, tmp_path)
    w._proposal_result = runner_bridge.ProposalResult(
        proposal={
            "proposal_id": "proposal_a",
            "scan_summary": {"approved": 1, "deferred": 0, "unsupported": 0},
            "approved_candidates": [{"filename": "smoke.png"}],
        },
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        proposal_md_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.md",
    )
    events = []

    @dataclass
    class FailedPreflight:
        passed: bool = False
        proposal_id: str = "proposal_a"
        approved_count: int = 1
        expected_count_after: int = 347
        checks: list = None

        def to_dict(self):
            return {"passed": self.passed, "checks": self.checks}

    monkeypatch.setattr(runner_bridge, "get_current_item_count", lambda runner_dir: 347)
    monkeypatch.setattr(
        runner_bridge,
        "run_live_preflight",
        lambda *args, **kwargs: (
            events.append(("preflight_baseline", args[1])) or FailedPreflight(
                checks=[{"name": "item_count", "status": "FAIL", "detail": "expected=347, actual=348"}]
            )
        ),
    )
    monkeypatch.setattr(
        runner_bridge,
        "write_live_gate_audit",
        lambda **kwargs: events.append(("audit", kwargs["abort_reason"])),
    )
    monkeypatch.setattr(main_window, "LiveApprovalDialog", lambda **kwargs: events.append(("dialog", None)))

    w._on_approve()

    assert events == [
        ("preflight_baseline", 347),
        ("audit", "Live preflight failed."),
    ]
    saved = json.loads((config._CONFIG_DIR / "shelf_config.json").read_text(encoding="utf-8"))
    assert saved["live_writes_enabled"] is False
    assert w.live_session.active is False
