"""Tests for the runner bridge gating and proposal-summary shaping."""
import pytest

from eagle_intake_shelf import runner_bridge


def test_apply_live_is_gated():
    """Live writes must be refused in v1, before any runner is touched."""
    with pytest.raises(runner_bridge.RunnerUnavailableError):
        runner_bridge.apply(
            proposal_json_path="nonexistent.json",
            expected_count=346,
            runner_dir="does/not/matter",
            live=True,
        )


def test_apply_live_requires_gate_proof_before_loading_runner(monkeypatch):
    called = False

    def fail_load(_runner_dir):
        nonlocal called
        called = True
        raise AssertionError("runner should not load")

    monkeypatch.setattr(runner_bridge, "_load_runner", fail_load)

    with pytest.raises(runner_bridge.RunnerUnavailableError):
        runner_bridge.apply(
            proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
            expected_count=346,
            runner_dir="fake",
            live=True,
            gate_proof=None,
        )

    assert called is False


def test_apply_live_rejects_invalid_gate_proof_before_loading_runner(monkeypatch):
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveSessionState

    called = False

    def fail_load(_runner_dir):
        nonlocal called
        called = True
        raise AssertionError("runner should not load")

    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=LiveSessionState.from_config(ShelfConfig(live_writes_enabled=False), requested=True),
        approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
        preflight_passed=True,
        smoke_test=True,
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", fail_load)

    with pytest.raises(runner_bridge.RunnerUnavailableError):
        runner_bridge.apply(
            proposal_json_path=proof.proposal_json_path,
            expected_count=346,
            runner_dir="fake",
            live=True,
            gate_proof=proof,
        )

    assert called is False


def test_apply_live_valid_smoke_proof_passes_apply_true_to_runner(monkeypatch):
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveSessionState

    calls = {}

    class Result:
        def to_dict(self):
            return {
                "imported": [{"filename": "smoke.png", "item_id": "ITEM1", "status": "success"}],
                "tagged": [],
                "foldered": [],
                "errors": [],
                "aborted": False,
                "abort_reason": None,
            }

    class ApplyRunner:
        @staticmethod
        def apply_proposal(**kwargs):
            calls.update(kwargs)
            return Result()

    class Config:
        LOGS_DIR = "B:/AI/Staging/Eagle_Logs"

    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True),
        approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
        preflight_passed=True,
        smoke_test=True,
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: {
        "apply_runner": ApplyRunner,
        "config": Config,
    })
    monkeypatch.setattr(runner_bridge, "_resolve_audit_log_path", lambda runner, proposal_id: None)

    view = runner_bridge.apply(
        proposal_json_path=proof.proposal_json_path,
        expected_count=346,
        runner_dir="fake",
        live=True,
        gate_proof=proof,
    )

    assert calls["proposal_path"] == proof.proposal_json_path
    assert calls["expected_count"] == 346
    assert calls["apply"] is True
    assert calls["audit_metadata"]["gate_results"]["valid"] is True
    assert calls["audit_metadata"]["proposal_json_path"] == proof.proposal_json_path
    assert view.mode == "APPLY"
    assert view.imported_count == 1


def test_apply_live_metadata_enables_folder_assignment_only_with_folder_ids(monkeypatch, tmp_path):
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveSessionState

    calls = []

    class Result:
        def to_dict(self):
            return {
                "imported": [{"filename": "smoke.png", "item_id": "ITEM1", "status": "success"}],
                "tagged": [],
                "foldered": [],
                "errors": [],
                "aborted": False,
                "abort_reason": None,
            }

    class ApplyRunner:
        @staticmethod
        def apply_proposal(**kwargs):
            calls.append(kwargs)
            return Result()

    class Config:
        LOGS_DIR = "B:/AI/Staging/Eagle_Logs"

    proposal_id = "proposal_a"
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=[{
        "filename": "smoke.png",
        "path": str(tmp_path / "smoke.png"),
        "proposed_folder": "Creative/Creative References",
        "folder_ids": ["FOLDER1"],
    }])
    proof = GateProof(
        proposal_id=proposal_id,
        proposal_json_path=str(proposal_path),
        live_session=LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True),
        approval=ApprovalRecord.from_typed_phrase(proposal_id, f"ENABLE LIVE IMPORT FOR {proposal_id}"),
        preflight_passed=True,
        smoke_test=True,
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: {
        "apply_runner": ApplyRunner,
        "config": Config,
    })
    monkeypatch.setattr(runner_bridge, "_resolve_audit_log_path", lambda runner, proposal_id: None)

    runner_bridge.apply(
        proposal_json_path=str(proposal_path),
        expected_count=346,
        runner_dir="fake",
        live=True,
        gate_proof=proof,
    )

    metadata = calls[0]["audit_metadata"]
    assert metadata["folder_assignment_enabled"] is True
    assert metadata["folder_assignment_note"] == "folder_ids present; additive folder assignment may run."


def test_apply_live_metadata_keeps_display_only_folder_non_executable(monkeypatch, tmp_path):
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveSessionState

    calls = []

    class Result:
        def to_dict(self):
            return {
                "imported": [{"filename": "smoke.png", "item_id": "ITEM1", "status": "success"}],
                "tagged": [],
                "foldered": [],
                "errors": [],
                "aborted": False,
                "abort_reason": None,
            }

    class ApplyRunner:
        @staticmethod
        def apply_proposal(**kwargs):
            calls.append(kwargs)
            return Result()

    class Config:
        LOGS_DIR = "B:/AI/Staging/Eagle_Logs"

    proposal_id = "proposal_a"
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=[{
        "filename": "smoke.png",
        "path": str(tmp_path / "smoke.png"),
        "proposed_folder": "Creative/Creative References",
    }])
    proof = GateProof(
        proposal_id=proposal_id,
        proposal_json_path=str(proposal_path),
        live_session=LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True),
        approval=ApprovalRecord.from_typed_phrase(proposal_id, f"ENABLE LIVE IMPORT FOR {proposal_id}"),
        preflight_passed=True,
        smoke_test=True,
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: {
        "apply_runner": ApplyRunner,
        "config": Config,
    })
    monkeypatch.setattr(runner_bridge, "_resolve_audit_log_path", lambda runner, proposal_id: None)

    runner_bridge.apply(
        proposal_json_path=str(proposal_path),
        expected_count=346,
        runner_dir="fake",
        live=True,
        gate_proof=proof,
    )

    metadata = calls[0]["audit_metadata"]
    assert metadata["folder_assignment_enabled"] is False
    assert metadata["folder_assignment_note"] == (
        "proposed_folder present without folder_ids; folder assignment will not run."
    )


def test_apply_live_valid_pilot_proof_uses_derived_expected_after(monkeypatch):
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    calls = {}

    class Result:
        def to_dict(self):
            return {
                "imported": [
                    {"filename": "a.pdf", "item_id": "ITEM1", "status": "success"},
                    {"filename": "b.pdf", "item_id": "ITEM2", "status": "success"},
                    {"filename": "c.pdf", "item_id": "ITEM3", "status": "success"},
                ],
                "tagged": [],
                "foldered": [],
                "errors": [],
                "aborted": False,
                "abort_reason": None,
            }

    class ApplyRunner:
        @staticmethod
        def apply_proposal(**kwargs):
            calls.update(kwargs)
            return Result()

    class Config:
        LOGS_DIR = "B:/AI/Staging/Eagle_Logs"

    proof = GateProof(
        proposal_id="intake_20260525T101628Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260525T101628Z.json",
        live_session=LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True),
        approval=ApprovalRecord.from_typed_phrase(
            "intake_20260525T101628Z",
            "ENABLE LIVE IMPORT FOR intake_20260525T101628Z",
        ),
        preflight_passed=True,
        smoke_test=False,
        gate_mode=LiveGateMode.PILOT,
        approved_count=3,
        expected_count_before=349,
        expected_count_after=352,
        expected_returned_id_count=3,
        pilot_enabled=True,
        pilot_proposal_id_match=True,
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: {
        "apply_runner": ApplyRunner,
        "config": Config,
    })
    monkeypatch.setattr(runner_bridge, "_resolve_audit_log_path", lambda runner, proposal_id: None)

    view = runner_bridge.apply(
        proposal_json_path=proof.proposal_json_path,
        expected_count=349,
        runner_dir="fake",
        live=True,
        gate_proof=proof,
    )

    assert calls["apply"] is True
    assert calls["audit_metadata"]["gate_results"]["gate_mode"] == "pilot"
    assert calls["audit_metadata"]["expected_item_count_after"] == 352
    assert calls["audit_metadata"]["expected_returned_id_count"] == 3
    assert view.mode == "APPLY"
    assert view.imported_count == 3


def test_apply_live_valid_pilot_continuation_proof_records_continuation_gate_metadata(monkeypatch):
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    calls = {}

    class Result:
        def to_dict(self):
            return {
                "imported": [
                    {"filename": "b.pdf", "item_id": "ITEM2", "status": "success"},
                    {"filename": "c.pdf", "item_id": "ITEM3", "status": "success"},
                ],
                "tagged": [],
                "foldered": [],
                "errors": [],
                "aborted": False,
                "abort_reason": None,
            }

    class ApplyRunner:
        @staticmethod
        def apply_proposal(**kwargs):
            calls.update(kwargs)
            return Result()

    class Config:
        LOGS_DIR = "B:/AI/Staging/Eagle_Logs"

    proof = GateProof(
        proposal_id="intake_20260526T030201Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260526T030201Z.json",
        live_session=LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True),
        approval=ApprovalRecord.from_typed_phrase(
            "intake_20260526T030201Z",
            "ENABLE LIVE IMPORT FOR intake_20260526T030201Z",
        ),
        preflight_passed=True,
        smoke_test=False,
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        approved_count=2,
        expected_count_before=350,
        expected_count_after=352,
        expected_returned_id_count=2,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id_match=True,
        pilot_continuation_dry_run_audit_valid=True,
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: {
        "apply_runner": ApplyRunner,
        "config": Config,
    })
    monkeypatch.setattr(runner_bridge, "_resolve_audit_log_path", lambda runner, proposal_id: None)

    view = runner_bridge.apply(
        proposal_json_path=proof.proposal_json_path,
        expected_count=350,
        runner_dir="fake",
        live=True,
        gate_proof=proof,
    )

    assert calls["apply"] is True
    assert calls["audit_metadata"]["gate_results"]["gate_mode"] == "pilot_continuation"
    assert calls["audit_metadata"]["expected_item_count_after"] == 352
    assert calls["audit_metadata"]["expected_returned_id_count"] == 2
    assert view.mode == "APPLY"
    assert view.imported_count == 2


def test_apply_ignores_malformed_import_entries_without_attribute_error(monkeypatch):
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveSessionState

    class Result:
        def to_dict(self):
            return {
                "imported": ["ITEM1"],
                "tagged": [],
                "foldered": [],
                "errors": [{"operation": "tag_apply", "message": "structured"}],
                "aborted": True,
                "abort_reason": "structured failure",
            }

    class ApplyRunner:
        @staticmethod
        def apply_proposal(**kwargs):
            return Result()

    class Config:
        LOGS_DIR = "B:/AI/Staging/Eagle_Logs"

    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True),
        approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
        preflight_passed=True,
        smoke_test=True,
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: {
        "apply_runner": ApplyRunner,
        "config": Config,
    })
    monkeypatch.setattr(runner_bridge, "_resolve_audit_log_path", lambda runner, proposal_id: None)

    view = runner_bridge.apply(
        proposal_json_path=proof.proposal_json_path,
        expected_count=346,
        runner_dir="fake",
        live=True,
        gate_proof=proof,
    )

    assert view.aborted is True
    assert view.imported_count == 0
    assert view.abort_reason == "structured failure"
    assert view.errors == [{"operation": "tag_apply", "message": "structured"}]


def test_apply_default_is_dry_run_signature():
    """apply() defaults to live=False (dry-run) — verified via signature default."""
    import inspect
    sig = inspect.signature(runner_bridge.apply)
    assert sig.parameters["live"].default is False


def test_augment_proposal_md_adds_batch_count(tmp_path):
    md = tmp_path / "p.md"
    md.write_text("# Proposal\n\nbody\n", encoding="utf-8")
    proposal = {"scan_summary": {"approved": 10, "deferred": 0, "unsupported": 0,
                                 "total_files": 10}}
    runner_bridge._augment_proposal_md(str(md), proposal)
    text = md.read_text(encoding="utf-8")
    assert "## Batch Item Count" in text
    assert "**Approved to import**: 10" in text
    assert "incomplete" not in text.lower()
    # Idempotent: running again does not duplicate the section.
    runner_bridge._augment_proposal_md(str(md), proposal)
    assert text.count("## Batch Item Count") == md.read_text(encoding="utf-8").count("## Batch Item Count")


def _qt_app():
    """Return a QApplication singleton for widget tests (offscreen)."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_review_button_label_is_dry_run_when_live_disabled():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.review_view import ReviewView

    base = {
        "status": "PROPOSED",
        "scan_summary": {"approved": 3, "deferred": 1, "unsupported": 1},
        "approved_candidates": [{"filename": "a.png", "proposed_tags": ["type:image"],
                                 "proposed_folder": "Creative/Creative References"}],
        "deferred_candidates": [{"filename": "pendulumhalfchartgreen.jpg"}],
        "unsupported_files": [{"filename": "MR_Reference_Config.rewasd"}],
    }
    rv = ReviewView(live_writes_enabled=False)

    # Every review path funnels through load(); exercise the reported scenarios.
    for proposal in (
        base,  # mixed: approved + duplicate + unsupported (folder-drop case)
        {**base, "deferred_candidates": [], "unsupported_files": []},  # file-drop, clean
        {**base, "scan_summary": {"approved": 0, "deferred": 1, "unsupported": 1}},
    ):
        rv.load(proposal, md_path=None)
        # Qt collapses "&&" to "&" for display.
        assert rv._approve.text().replace("&&", "&") == "Validate Dry Run"
        # Parent window isn't shown in tests, so check the explicit hidden flag.
        assert rv._safety.isHidden() is False
        assert rv._safety.text() == "Dry-run mode: no Eagle writes will occur."


def test_review_button_label_when_live_enabled():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.review_view import ReviewView
    rv = ReviewView(live_writes_enabled=True)
    rv.load({"scan_summary": {"approved": 1}, "approved_candidates": [{"filename": "x"}]},
            md_path=None)
    assert "Approve" in rv._approve.text()
    assert rv._safety.isHidden() is True


def test_review_live_pilot_mode_requires_explicit_selection_and_config():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.live_gate import LiveGateMode
    from eagle_intake_shelf.review_view import ReviewView

    disabled = ReviewView(live_writes_enabled=True, live_pilot_enabled=False)
    disabled.load({"scan_summary": {"approved": 3}, "approved_candidates": [{"filename": "x.pdf"}]}, md_path=None)
    assert disabled.selected_live_gate_mode() == LiveGateMode.SMOKE
    assert disabled._live_pilot.isEnabled() is False

    enabled = ReviewView(live_writes_enabled=True, live_pilot_enabled=True)
    enabled.load({"scan_summary": {"approved": 3}, "approved_candidates": [{"filename": "x.pdf"}]}, md_path=None)
    assert enabled.selected_live_gate_mode() == LiveGateMode.SMOKE
    enabled._live_pilot.setChecked(True)
    assert enabled.selected_live_gate_mode() == LiveGateMode.PILOT


def test_review_live_pilot_continuation_mode_requires_explicit_selection_and_config():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.live_gate import LiveGateMode
    from eagle_intake_shelf.review_view import ReviewView

    disabled = ReviewView(
        live_writes_enabled=True,
        live_pilot_enabled=True,
        live_pilot_continuation_enabled=False,
    )
    disabled.load({"scan_summary": {"approved": 2}, "approved_candidates": [{"filename": "x.pdf"}]}, md_path=None)
    assert disabled._live_pilot_continuation.isEnabled() is False

    enabled = ReviewView(
        live_writes_enabled=True,
        live_pilot_enabled=True,
        live_pilot_continuation_enabled=True,
    )
    enabled.load({"scan_summary": {"approved": 2}, "approved_candidates": [{"filename": "x.pdf"}]}, md_path=None)
    assert enabled.selected_live_gate_mode() == LiveGateMode.SMOKE
    enabled._live_pilot_continuation.setChecked(True)
    assert enabled.selected_live_gate_mode() == LiveGateMode.PILOT_CONTINUATION


def test_review_live_production_mode_requires_active_live_review():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.live_gate import LiveGateMode
    from eagle_intake_shelf.review_view import ReviewView

    dry = ReviewView(live_writes_enabled=False)
    dry.load({"scan_summary": {"approved": 2}, "approved_candidates": [{"filename": "x.png"}]}, md_path=None)
    assert dry.selected_live_gate_mode() == LiveGateMode.SMOKE

    live = ReviewView(live_writes_enabled=True)
    live.load({"scan_summary": {"approved": 2}, "approved_candidates": [{"filename": "x.png"}]}, md_path=None)
    assert live.selected_live_gate_mode() == LiveGateMode.SMOKE
    assert live._live_production.isEnabled() is True
    live._live_production.setChecked(True)
    assert live.selected_live_gate_mode() == LiveGateMode.PRODUCTION


def test_summarize_reduces_proposal():
    # review_view imports PySide6; skip cleanly if the GUI lib is unavailable.
    pytest.importorskip("PySide6")
    from eagle_intake_shelf.review_view import summarize

    proposal = {
        "status": "PROPOSED",
        "scan_summary": {"approved": 2, "deferred": 1, "unsupported": 1},
        "approved_candidates": [
            {"filename": "a.png", "proposed_tags": ["type:image", "status:needs-review"],
                                 "proposed_folder": "Creative/Creative References",
                                 "folder_ids": ["MPF80K9FF6KH5"]},
            {"filename": "b.jpg", "proposed_tags": ["type:image"],
                                 "proposed_folder": "Creative/Creative References"},
        ],
        "deferred_candidates": [{"filename": "dup.png"}],
        "unsupported_files": [{"filename": "weird.xyz"}],
    }
    s = summarize(proposal)
    assert s["approved"] == 2
    assert s["deferred"] == 1
    assert s["unsupported"] == 1
    assert s["folders"] == ["Creative/Creative References"]
    assert s["folder_assignment"] == "Executable folder assignment: 1 candidate(s); display-only skipped: 1."
    assert "type:image" in s["tags"]
    assert s["approved_files"] == ["a.png", "b.jpg"]


def test_summarize_reports_unavailable_display_only_folder_assignment():
    pytest.importorskip("PySide6")
    from eagle_intake_shelf.review_view import summarize

    proposal = {
        "status": "PROPOSED",
        "scan_summary": {"approved": 1, "deferred": 0, "unsupported": 0},
        "approved_candidates": [{
            "filename": "a.png",
            "proposed_tags": ["type:image", "status:needs-review"],
            "proposed_folder": "Creative/Creative References",
            "folder_resolution_status": "unavailable",
        }],
    }

    s = summarize(proposal)

    assert s["folder_assignment"] == (
        "Display-only folder assignment; will be skipped: 1 candidate(s) (unavailable)."
    )


def _write_proposal(tmp_path, *, proposal_id="proposal_a", candidates=None, status="PROPOSED"):
    import json
    proposal = {
        "proposal_id": proposal_id,
        "status": status,
        "approved_candidates": candidates or [],
        "scan_summary": {"approved": len(candidates or [])},
    }
    path = tmp_path / "AI" / "Staging" / "Eagle_Metadata_Workbench" / f"{proposal_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(proposal), encoding="utf-8")
    return path


class _FakeClient:
    def __init__(self, *, count=346, web_ok=True, mcp_ok=True, folders=None):
        self.count = count
        self.web_ok = web_ok
        self.mcp_ok = mcp_ok
        self.folders = folders or {}
        self.web_checked = False
        self.mcp_checked = False
        self.folder_checks = []

    def get_library_info(self):
        self.web_checked = True
        if not self.web_ok:
            raise RuntimeError("web down")
        return {"status": "success"}

    def get_item_count(self):
        return self.count

    def _mcp_post(self, tool_name, arguments):
        self.mcp_checked = True
        if not self.mcp_ok:
            raise RuntimeError("mcp down")
        return {"ok": True, "tool": tool_name, "arguments": arguments}

    def get_folder(self, folder_id):
        self.folder_checks.append(folder_id)
        return self.folders.get(folder_id)


def _fake_runner(tmp_path, client):
    class ClientFactory:
        def __call__(self):
            return client

    class Config:
        AI_ROOT = str(tmp_path / "AI")
        EAGLE_INBOX = str(tmp_path / "AI" / "Staging" / "Eagle_Inbox")
        WORKBENCH_DIR = str(tmp_path / "AI" / "Staging" / "Eagle_Metadata_Workbench")
        LOGS_DIR = str(tmp_path / "AI" / "Staging" / "Eagle_Logs")
        TOOLS_DIR = str(tmp_path / "AI" / "Tools" / "EagleImportRunner")
        TEST_BATCHES_DIR = str(tmp_path / "AI" / "Staging" / "Eagle_Test_Batches")

        @staticmethod
        def assert_safe_path(path):
            if ".library" in str(path).lower():
                raise ValueError(f"Unsafe .library path: {path}")

    class Taxonomy:
        @staticmethod
        def validate_item_tags(tags):
            class Result:
                valid = "bad:tag" not in tags
                issues = [{"tag": "bad:tag"}] if "bad:tag" in tags else []
            return Result()

    for folder in (
        Config.AI_ROOT, Config.EAGLE_INBOX, Config.WORKBENCH_DIR,
        Config.LOGS_DIR, Config.TOOLS_DIR, Config.TEST_BATCHES_DIR,
    ):
        import os
        os.makedirs(folder, exist_ok=True)

    return {
        "config": Config,
        "eagle_client": type("EagleClientModule", (), {"EagleClient": ClientFactory()}),
        "taxonomy_validator": Taxonomy,
    }


def _write_manifest(tmp_path, proposal_id, *, source, dest):
    import json
    manifest_path = tmp_path / "AI" / "Staging" / "Eagle_Inbox" / proposal_id / "intake_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "intake_id": proposal_id,
        "files": [{
            "source": str(source).replace("\\", "/"),
            "dest": str(dest).replace("\\", "/"),
            "filename": dest.name,
            "size_bytes": dest.stat().st_size if dest.exists() else 0,
        }],
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest_path


def _write_manifest_entries(tmp_path, proposal_id, entries):
    import json
    manifest_path = tmp_path / "AI" / "Staging" / "Eagle_Inbox" / proposal_id / "intake_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = {"intake_id": proposal_id, "files": entries}
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return manifest_path


def _smoke_candidate(tmp_path, *, proposal_id="proposal_a", source_bytes=b"smoke", staged_bytes=None):
    import hashlib
    source = tmp_path / "AI" / "Staging" / "Eagle_Test_Batches" / "live_smoke_001" / "smoke.png"
    staged = tmp_path / "AI" / "Staging" / "Eagle_Inbox" / proposal_id / "files" / "smoke.png"
    source.parent.mkdir(parents=True, exist_ok=True)
    staged.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(source_bytes)
    staged.write_bytes(source_bytes if staged_bytes is None else staged_bytes)
    _write_manifest(tmp_path, proposal_id, source=source, dest=staged)
    return {
        "filename": "smoke.png",
        "path": str(staged),
        "sha256": hashlib.sha256(source_bytes).hexdigest(),
        "proposed_tags": ["status:needs-review", "project:none"],
    }


def _pilot_candidates(tmp_path, *, proposal_id="proposal_a", count=3, mismatch_idx=None, outside_source_idx=None):
    import hashlib
    candidates = []
    entries = []
    for idx in range(1, count + 1):
        payload = f"pilot-{idx}".encode("utf-8")
        source_root = tmp_path / "AI" / "Pilot_Source"
        if outside_source_idx == idx:
            source_root = tmp_path / "Outside_Source"
        source = source_root / f"doc{idx}.pdf"
        staged = tmp_path / "AI" / "Staging" / "Eagle_Inbox" / proposal_id / "files" / f"doc{idx}.pdf"
        source.parent.mkdir(parents=True, exist_ok=True)
        staged.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(payload)
        staged.write_bytes(b"changed" if mismatch_idx == idx else payload)
        entries.append({
            "source": str(source).replace("\\", "/"),
            "dest": str(staged).replace("\\", "/"),
            "filename": staged.name,
            "size_bytes": staged.stat().st_size,
        })
        candidates.append({
            "filename": staged.name,
            "path": str(staged),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "proposed_tags": ["status:needs-review", "project:none", "format:pdf"],
        })
    _write_manifest_entries(tmp_path, proposal_id, entries)
    return candidates


def _write_dry_run_audit(
    tmp_path,
    proposal_id,
    *,
    approved_count=2,
    item_count_expected=350,
    item_count_actual=350,
    processed_count=2,
    processed_total=2,
    processed_summary="2/2 items processed",
    mode="DRY-RUN",
    aborted=False,
):
    import json
    logs_dir = tmp_path / "AI" / "Staging" / "Eagle_Logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    path = logs_dir / f"{proposal_id}_audit_20260526.json"
    audit = {
        "mode": mode,
        "proposal_id": proposal_id,
        "approved_count": approved_count,
        "item_count_expected": item_count_expected,
        "item_count_actual": item_count_actual,
        "processed_count": processed_count,
        "processed_total": processed_total,
        "processed_summary": processed_summary,
        "aborted": aborted,
    }
    path.write_text(json.dumps(audit), encoding="utf-8")
    return path


def test_get_current_item_count_uses_live_read_client(monkeypatch, tmp_path):
    client = _FakeClient(count=347)
    runner = _fake_runner(tmp_path, client)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    assert runner_bridge.get_current_item_count("fake") == 347


def test_live_preflight_passes_one_item_smoke_and_checks_web_and_mcp(monkeypatch, tmp_path):
    client = _FakeClient(count=346)
    runner = _fake_runner(tmp_path, client)
    test_file = tmp_path / "AI" / "Staging" / "Eagle_Test_Batches" / "smoke.png"
    test_file.write_bytes(b"smoke")
    proposal_path = _write_proposal(tmp_path, candidates=[{
        "filename": "smoke.png",
        "path": str(test_file),
        "sha256": "a" * 64,
        "proposed_tags": ["status:needs-review", "project:none"],
    }])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        proposal_json_path=str(proposal_path),
        expected_count=346,
        runner_dir="fake",
    )

    assert result.passed is True
    assert result.approved_count == 1
    assert result.expected_count_after == 347
    assert client.web_checked is True
    assert client.mcp_checked is True


def test_live_preflight_accepts_staged_copy_when_manifest_source_is_smoke_batch_and_hash_matches(monkeypatch, tmp_path):
    client = _FakeClient(count=346)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    candidate = _smoke_candidate(tmp_path, proposal_id=proposal_id, source_bytes=b"smoke")
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=[candidate])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(str(proposal_path), 346, "fake")

    assert result.passed is True
    assert any(check["name"] == "smoke_manifest_source:1" and check["status"] == "PASS"
               for check in result.checks)
    assert any(check["name"] == "smoke_hash_match:1" and check["status"] == "PASS"
               for check in result.checks)


def test_live_preflight_rejects_staged_copy_without_test_batches_manifest_source(monkeypatch, tmp_path):
    client = _FakeClient(count=346)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    staged = tmp_path / "AI" / "Staging" / "Eagle_Inbox" / proposal_id / "files" / "smoke.png"
    source = tmp_path / "AI" / "Staging" / "Other_Source" / "smoke.png"
    staged.parent.mkdir(parents=True, exist_ok=True)
    source.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(b"smoke")
    source.write_bytes(b"smoke")
    _write_manifest(tmp_path, proposal_id, source=source, dest=staged)
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=[{
        "filename": "smoke.png",
        "path": str(staged),
        "sha256": "a" * 64,
        "proposed_tags": ["status:needs-review"],
    }])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(str(proposal_path), 346, "fake")

    assert result.passed is False
    assert any(check["name"] == "smoke_manifest_source:1" and check["status"] == "FAIL"
               for check in result.checks)


def test_live_preflight_rejects_staged_copy_hash_mismatch(monkeypatch, tmp_path):
    client = _FakeClient(count=346)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    candidate = _smoke_candidate(
        tmp_path,
        proposal_id=proposal_id,
        source_bytes=b"smoke",
        staged_bytes=b"changed",
    )
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=[candidate])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(str(proposal_path), 346, "fake")

    assert result.passed is False
    assert any(check["name"] == "smoke_hash_match:1" and check["status"] == "FAIL"
               for check in result.checks)


def test_live_preflight_still_blocks_multiple_smoke_candidates(monkeypatch, tmp_path):
    client = _FakeClient(count=346)
    runner = _fake_runner(tmp_path, client)
    file_a = tmp_path / "AI" / "Staging" / "Eagle_Test_Batches" / "a.png"
    file_b = tmp_path / "AI" / "Staging" / "Eagle_Test_Batches" / "b.png"
    file_a.write_bytes(b"a")
    file_b.write_bytes(b"b")
    proposal_path = _write_proposal(tmp_path, candidates=[
        {"filename": "a.png", "path": str(file_a), "sha256": "a" * 64, "proposed_tags": ["status:needs-review"]},
        {"filename": "b.png", "path": str(file_b), "sha256": "b" * 64, "proposed_tags": ["status:needs-review"]},
    ])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(str(proposal_path), 346, "fake")

    assert result.passed is False
    assert any(check["name"] == "smoke_candidate_count" and check["status"] == "FAIL"
               for check in result.checks)


def test_live_preflight_still_blocks_library_paths(monkeypatch, tmp_path):
    client = _FakeClient(count=346)
    runner = _fake_runner(tmp_path, client)
    library_file = tmp_path / "AI" / "Staging" / "Eagle_Test_Batches" / "bad.library" / "smoke.png"
    library_file.parent.mkdir(parents=True, exist_ok=True)
    library_file.write_bytes(b"smoke")
    proposal_path = _write_proposal(tmp_path, candidates=[{
        "filename": "smoke.png",
        "path": str(library_file),
        "sha256": "a" * 64,
        "proposed_tags": ["status:needs-review"],
    }])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(str(proposal_path), 346, "fake")

    assert result.passed is False
    assert any(check["name"] == "candidate_safe_path:1" and check["status"] == "FAIL"
               for check in result.checks)


def test_live_preflight_blocks_before_approval_when_web_backend_unavailable(monkeypatch, tmp_path):
    client = _FakeClient(count=346, web_ok=False)
    runner = _fake_runner(tmp_path, client)
    test_file = tmp_path / "AI" / "Staging" / "Eagle_Test_Batches" / "smoke.png"
    test_file.write_bytes(b"smoke")
    proposal_path = _write_proposal(tmp_path, candidates=[{
        "filename": "smoke.png",
        "path": str(test_file),
        "sha256": "a" * 64,
        "proposed_tags": ["status:needs-review"],
    }])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(str(proposal_path), 346, "fake")

    assert result.passed is False
    assert any("web api" in check["name"].lower() and check["status"] == "FAIL"
               for check in result.checks)


def test_live_preflight_blocks_non_smoke_batch_path(monkeypatch, tmp_path):
    client = _FakeClient(count=346)
    runner = _fake_runner(tmp_path, client)
    inbox_file = tmp_path / "AI" / "Staging" / "Eagle_Inbox" / "candidate.png"
    inbox_file.write_bytes(b"candidate")
    proposal_path = _write_proposal(tmp_path, candidates=[{
        "filename": "candidate.png",
        "path": str(inbox_file),
        "sha256": "a" * 64,
        "proposed_tags": ["status:needs-review"],
    }])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(str(proposal_path), 346, "fake")

    assert result.passed is False
    assert any("smoke" in check["name"].lower() and check["status"] == "FAIL"
               for check in result.checks)


def test_pilot_preflight_accepts_exact_three_with_manifest_hash_match(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=349)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260525T101628Z"
    candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=3)
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is True
    assert result.approved_count == 3
    assert result.expected_count_after == 352
    assert result.expected_returned_id_count == 3
    assert any(check["name"] == "pilot_candidate_count" and check["status"] == "PASS"
               for check in result.checks)


def test_pilot_preflight_rejects_non_three_counts(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=349)
    runner = _fake_runner(tmp_path, client)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)
    for count in (1, 2, 4, 5):
        proposal_id = f"proposal_{count}"
        candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=count)
        proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)

        result = runner_bridge.run_live_preflight(
            str(proposal_path),
            349,
            "fake",
            gate_mode=LiveGateMode.PILOT,
            pilot_enabled=True,
            pilot_proposal_id=proposal_id,
        )

        assert result.passed is False
        assert any(check["name"] == "pilot_candidate_count" and check["status"] == "FAIL"
                   for check in result.checks)


def test_pilot_preflight_requires_enabled_config_and_matching_proposal_id(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=349)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=3),
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=False,
        pilot_proposal_id="proposal_b",
    )

    assert result.passed is False
    assert any(check["name"] == "pilot_config_enabled" and check["status"] == "FAIL"
               for check in result.checks)
    assert any(check["name"] == "pilot_proposal_id" and check["status"] == "FAIL"
               for check in result.checks)


def test_pilot_preflight_rejects_manifest_hash_mismatch(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=349)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=3, mismatch_idx=2),
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert any(check["name"] == "pilot_hash_match:2" and check["status"] == "FAIL"
               for check in result.checks)


def test_pilot_preflight_rejects_source_outside_ai_root(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=349)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=3, outside_source_idx=1),
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert any(check["name"] == "pilot_manifest_source:1" and check["status"] == "FAIL"
               for check in result.checks)


def test_pilot_preflight_rejects_stale_count_and_derives_expected_after(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=350)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=3),
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert result.expected_count_after == 352
    assert any(check["name"] == "item_count" and check["status"] == "FAIL"
               for check in result.checks)


def test_production_preflight_accepts_staged_ai_assets_with_matching_proposal_id(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=355)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260606T120000Z"
    candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=4)
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        355,
        "fake",
        gate_mode=LiveGateMode.PRODUCTION,
        expected_proposal_id=proposal_id,
    )

    assert result.passed is True
    assert result.approved_count == 4
    assert result.expected_count_after == 359
    assert result.expected_returned_id_count == 4
    assert any(check["name"] == "production_proposal_id" and check["status"] == "PASS"
               for check in result.checks)
    assert any(check["name"] == "production_candidate_path:1" and check["status"] == "PASS"
               for check in result.checks)
    assert any(check["name"] == "production_hash_match:4" and check["status"] == "PASS"
               for check in result.checks)


def test_production_preflight_rejects_wrong_memory_proposal_id(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=355)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260606T120000Z"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=2),
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        355,
        "fake",
        gate_mode=LiveGateMode.PRODUCTION,
        expected_proposal_id="different_proposal",
    )

    assert result.passed is False
    assert any(check["name"] == "production_proposal_id" and check["status"] == "FAIL"
               for check in result.checks)


def test_production_preflight_rejects_missing_sha_status_and_stale_count(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=356)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260606T120000Z"
    candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=1)
    candidates[0]["sha256"] = ""
    candidates[0]["proposed_tags"] = ["project:none"]
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        355,
        "fake",
        gate_mode=LiveGateMode.PRODUCTION,
        expected_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert any(check["name"] == "item_count" and check["status"] == "FAIL"
               for check in result.checks)
    assert any(check["name"] == "candidate_sha256:1" and check["status"] == "FAIL"
               for check in result.checks)
    assert any(check["name"] == "candidate_status_tag_count:1" and check["status"] == "FAIL"
               for check in result.checks)


def test_production_preflight_rejects_unstaged_or_library_candidate(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=355)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260606T120000Z"
    unsafe = tmp_path / "AI" / "Staging" / "Eagle_Inbox" / proposal_id / "bad.library" / "bad.png"
    unsafe.parent.mkdir(parents=True, exist_ok=True)
    unsafe.write_bytes(b"bad")
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=[{
        "filename": "bad.png",
        "path": str(unsafe),
        "sha256": "a" * 64,
        "proposed_tags": ["status:needs-review", "project:none"],
    }])
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        355,
        "fake",
        gate_mode=LiveGateMode.PRODUCTION,
        expected_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert any(check["name"] in {"candidate_safe_path:1", "production_candidate_path:1"}
               and check["status"] == "FAIL"
               for check in result.checks)


def test_pilot_preflight_blocks_folder_assignment_without_folder_ids(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=349)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=3)
    candidates[0]["proposed_folder"] = "Research/Research"
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is True
    assert any(check["name"] == "candidate_folder_assignment:1" and check["status"] == "PASS"
               and "no folder_ids" in check["detail"]
               for check in result.checks)


def test_pilot_preflight_accepts_valid_explicit_folder_ids(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(
        count=349,
        folders={"MPF80K9FF6KH5": {"id": "MPF80K9FF6KH5", "name": "Creative References"}},
    )
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=3)
    candidates[0]["proposed_folder"] = "Creative/Creative References"
    candidates[0]["folder_ids"] = ["MPF80K9FF6KH5"]
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is True
    assert client.folder_checks == ["MPF80K9FF6KH5"]
    assert any(check["name"] == "candidate_folder_assignment:1" and check["status"] == "PASS"
               and "MPF80K9FF6KH5" in check["detail"]
               for check in result.checks)


def test_pilot_preflight_rejects_folder_ids_without_proposed_folder(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(
        count=349,
        folders={"MPF80K9FF6KH5": {"id": "MPF80K9FF6KH5", "name": "Creative References"}},
    )
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=3)
    candidates[0]["folder_ids"] = ["MPF80K9FF6KH5"]
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert client.folder_checks == []
    assert any(check["name"] == "candidate_folder_assignment:1" and check["status"] == "FAIL"
               and "proposed_folder is required" in check["detail"]
               for check in result.checks)


@pytest.mark.parametrize("bad_folder_ids", ["MPF80K9FF6KH5", [], ["MPF80K9FF6KH5", ""]])
def test_pilot_preflight_rejects_malformed_folder_ids(monkeypatch, tmp_path, bad_folder_ids):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(
        count=349,
        folders={"MPF80K9FF6KH5": {"id": "MPF80K9FF6KH5", "name": "Creative References"}},
    )
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=3)
    candidates[0]["proposed_folder"] = "Creative/Creative References"
    candidates[0]["folder_ids"] = bad_folder_ids
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert client.folder_checks == []
    assert any(check["name"] == "candidate_folder_assignment:1" and check["status"] == "FAIL"
               and "folder_ids must be a non-empty list of non-empty strings" in check["detail"]
               for check in result.checks)


def test_pilot_preflight_rejects_folder_ids_not_found_by_read_only_lookup(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=349, folders={})
    runner = _fake_runner(tmp_path, client)
    proposal_id = "proposal_a"
    candidates = _pilot_candidates(tmp_path, proposal_id=proposal_id, count=3)
    candidates[0]["proposed_folder"] = "Creative/Creative References"
    candidates[0]["folder_ids"] = ["MPF80K9FF6KH5"]
    proposal_path = _write_proposal(tmp_path, proposal_id=proposal_id, candidates=candidates)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        349,
        "fake",
        gate_mode=LiveGateMode.PILOT,
        pilot_enabled=True,
        pilot_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert client.folder_checks == ["MPF80K9FF6KH5"]
    assert any(check["name"] == "candidate_folder_assignment:1" and check["status"] == "FAIL"
               and "folder ID not found" in check["detail"]
               for check in result.checks)


def test_pilot_continuation_preflight_accepts_exact_two_with_exact_dry_run_audit(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=350)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260526T030201Z"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=2),
    )
    _write_dry_run_audit(tmp_path, proposal_id)
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        350,
        "fake",
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id=proposal_id,
    )

    assert result.passed is True
    assert result.approved_count == 2
    assert result.expected_count_after == 352
    assert result.expected_returned_id_count == 2
    assert any(check["name"] == "pilot_continuation_candidate_count" and check["status"] == "PASS"
               for check in result.checks)
    assert any(check["name"] == "pilot_continuation_dry_run_audit" and check["status"] == "PASS"
               for check in result.checks)


def test_pilot_continuation_preflight_accepts_exact_one_with_exact_dry_run_audit(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=354)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260528T100123Z"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=1),
    )
    _write_dry_run_audit(
        tmp_path,
        proposal_id,
        approved_count=1,
        item_count_expected=354,
        item_count_actual=354,
        processed_count=1,
        processed_total=1,
        processed_summary="1/1 items processed",
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        354,
        "fake",
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id=proposal_id,
    )

    assert result.passed is True
    assert result.approved_count == 1
    assert result.expected_count_after == 355
    assert result.expected_returned_id_count == 1
    assert any(check["name"] == "pilot_continuation_candidate_count" and check["status"] == "PASS"
               for check in result.checks)
    assert any(check["name"] == "pilot_continuation_dry_run_audit" and check["status"] == "PASS"
               for check in result.checks)


@pytest.mark.parametrize("count", [0, 3, 4, 5])
def test_pilot_continuation_preflight_rejects_counts_outside_one_or_two(monkeypatch, tmp_path, count):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=354)
    runner = _fake_runner(tmp_path, client)
    proposal_id = f"proposal_{count}"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=count),
    )
    _write_dry_run_audit(
        tmp_path,
        proposal_id,
        approved_count=count,
        item_count_expected=354,
        item_count_actual=354,
        processed_count=count,
        processed_total=count,
        processed_summary=f"{count}/{count} items processed",
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        354,
        "fake",
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert any(
        check["name"] == "pilot_continuation_candidate_count"
        and check["status"] == "FAIL"
        and f"approved={count}" in check["detail"]
        for check in result.checks
    )


@pytest.mark.parametrize(
    "audit_overrides, expected_detail",
    [
        ({"proposal_id": "wrong"}, "proposal_id"),
        ({"mode": "APPLY"}, "mode"),
        ({"approved_count": 3}, "approved_count"),
        ({"item_count_actual": 349}, "item_count_actual"),
        ({"processed_summary": "1/2 items processed"}, "processed_summary"),
        ({"aborted": True}, "aborted"),
    ],
)
def test_pilot_continuation_preflight_rejects_wrong_dry_run_audit(
    monkeypatch,
    tmp_path,
    audit_overrides,
    expected_detail,
):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=350)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260526T030201Z"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=2),
    )
    audit_path = _write_dry_run_audit(tmp_path, proposal_id)
    import json
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    audit.update(audit_overrides)
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        350,
        "fake",
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert any(
        check["name"] == "pilot_continuation_dry_run_audit"
        and check["status"] == "FAIL"
        and expected_detail in check["detail"]
        for check in result.checks
    )


def test_pilot_continuation_preflight_rejects_missing_or_schema_gap_dry_run_audit(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=350)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260526T030201Z"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=2),
    )
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    missing = runner_bridge.run_live_preflight(
        str(proposal_path),
        350,
        "fake",
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id=proposal_id,
    )
    assert missing.passed is False
    assert any(check["name"] == "pilot_continuation_dry_run_audit" and "Missing" in check["detail"]
               for check in missing.checks)

    audit_path = _write_dry_run_audit(tmp_path, proposal_id)
    import json
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    audit.pop("item_count_expected")
    audit_path.write_text(json.dumps(audit), encoding="utf-8")

    schema_gap = runner_bridge.run_live_preflight(
        str(proposal_path),
        350,
        "fake",
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id=proposal_id,
    )
    assert schema_gap.passed is False
    assert any(
        check["name"] == "pilot_continuation_dry_run_audit"
        and "Schema gap" in check["detail"]
        and "item_count_expected" in check["detail"]
        for check in schema_gap.checks
    )


def test_pilot_continuation_preflight_rejects_malformed_dry_run_audit(monkeypatch, tmp_path):
    from eagle_intake_shelf.live_gate import LiveGateMode

    client = _FakeClient(count=350)
    runner = _fake_runner(tmp_path, client)
    proposal_id = "intake_20260526T030201Z"
    proposal_path = _write_proposal(
        tmp_path,
        proposal_id=proposal_id,
        candidates=_pilot_candidates(tmp_path, proposal_id=proposal_id, count=2),
    )
    logs_dir = tmp_path / "AI" / "Staging" / "Eagle_Logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    (logs_dir / f"{proposal_id}_audit_20260526.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(runner_bridge, "_load_runner", lambda runner_dir: runner)

    result = runner_bridge.run_live_preflight(
        str(proposal_path),
        350,
        "fake",
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id=proposal_id,
    )

    assert result.passed is False
    assert any(check["name"] == "pilot_continuation_dry_run_audit" and "malformed" in check["detail"].lower()
               for check in result.checks)


def test_write_live_gate_audit_records_blocked_attempt(tmp_path):
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveSessionState

    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=LiveSessionState.from_config(ShelfConfig(live_writes_enabled=False), requested=True),
        approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
        preflight_passed=False,
        smoke_test=True,
    )
    log_path = runner_bridge.write_live_gate_audit(
        logs_dir=str(tmp_path),
        gate_proof=proof,
        preflight={"passed": False, "checks": [{"name": "web api backend", "status": "FAIL"}]},
        aborted=True,
        abort_reason="preflight failed",
    )

    import json
    data = json.loads(log_path.read_text(encoding="utf-8"))
    assert data["mode"] == "LIVE-GATE"
    assert data["proposal_id"] == "proposal_a"
    assert data["aborted"] is True
    assert data["write_success_count"] == 0
    assert data["gate_results"]["preflight_passed"] is False
