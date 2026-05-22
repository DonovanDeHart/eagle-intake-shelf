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


def test_summarize_reduces_proposal():
    # review_view imports PySide6; skip cleanly if the GUI lib is unavailable.
    pytest.importorskip("PySide6")
    from eagle_intake_shelf.review_view import summarize

    proposal = {
        "status": "PROPOSED",
        "scan_summary": {"approved": 2, "deferred": 1, "unsupported": 1},
        "approved_candidates": [
            {"filename": "a.png", "proposed_tags": ["type:image", "status:needs-review"],
             "proposed_folder": "Creative/Creative References"},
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
    assert "type:image" in s["tags"]
    assert s["approved_files"] == ["a.png", "b.jpg"]


def _write_proposal(tmp_path, *, proposal_id="proposal_a", candidates=None, status="PROPOSED"):
    import json
    proposal = {
        "proposal_id": proposal_id,
        "status": status,
        "approved_candidates": candidates or [],
        "scan_summary": {"approved": len(candidates or [])},
    }
    path = tmp_path / f"{proposal_id}.json"
    path.write_text(json.dumps(proposal), encoding="utf-8")
    return path


class _FakeClient:
    def __init__(self, *, count=346, web_ok=True, mcp_ok=True):
        self.count = count
        self.web_ok = web_ok
        self.mcp_ok = mcp_ok
        self.web_checked = False
        self.mcp_checked = False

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
