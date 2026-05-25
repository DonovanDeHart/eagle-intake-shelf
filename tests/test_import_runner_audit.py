"""Import Runner audit unit tests with no Eagle calls."""
from __future__ import annotations

import sys
from pathlib import Path


def test_apply_runner_audit_merges_gate_metadata(monkeypatch, tmp_path):
    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    result = apply_runner.ApplyResult()
    proposal = {
        "proposal_id": "proposal_a",
        "approved_candidates": [{"filename": "smoke.png"}],
    }

    audit = apply_runner._generate_audit_log(
        proposal=proposal,
        result=result,
        count_before=346,
        mode="APPLY",
        timestamp="2026-05-22T00:00:00Z",
        audit_metadata={
            "gate_results": {"valid": True},
            "proposal_json_path": "B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
            "expected_item_count_after": 347,
        },
    )

    assert audit["gate_results"] == {"valid": True}
    assert audit["proposal_json_path"].endswith("proposal_a.json")
    assert audit["expected_item_count_after"] == 347


def test_live_apply_writes_apply_audit_when_tag_apply_raises_non_eagle_error(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source = tmp_path / "smoke.png"
    source.write_bytes(b"smoke")
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [{
            "filename": "smoke.png",
            "path": str(source),
            "proposed_tags": ["status:needs-review"],
            "proposed_folder": "Creative/Creative References",
        }],
    }), encoding="utf-8")

    class FakeClient:
        cleanup_attempted = False
        folder_by_name_attempted = False

        def get_item_count(self):
            return 346

        def item_add(self, **kwargs):
            return {"data": {"id": "ITEM1"}}

        def item_add_tags(self, item_id, tags):
            raise RuntimeError("mcp parse failed")

        def item_add_to_folders(self, item_id, folder_ids):
            self.folder_by_name_attempted = True
            raise AssertionError("folder-by-name must not be attempted")

        def item_move_to_trash(self, item_id):
            self.cleanup_attempted = True
            raise AssertionError("cleanup must not be attempted")

    fake_client = FakeClient()
    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: fake_client)

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=346,
        apply=True,
        audit_metadata={
            "gate_results": {"valid": True},
            "proposal_json_path": str(proposal_path),
            "expected_item_count_after": 347,
        },
    )

    assert result.aborted is True
    assert result.imported == [{"filename": "smoke.png", "item_id": "ITEM1", "status": "success"}]
    assert result.errors[0]["operation"] == "tag_apply"
    assert result.errors[0]["exception_class"] == "RuntimeError"
    assert fake_client.cleanup_attempted is False
    assert fake_client.folder_by_name_attempted is False

    audits = list(tmp_path.glob("proposal_a_apply_audit_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["mode"] == "APPLY"
    assert audit["proposal_json_path"].endswith("proposal_a.json")
    assert audit["gate_results"] == {"valid": True}
    assert audit["imported_items"][0]["item_id"] == "ITEM1"
    assert audit["errors"][0]["operation"] == "tag_apply"
    assert audit["errors"][0]["exception_class"] == "RuntimeError"
    assert audit["cleanup_attempted"] is False
    assert audit["rollback_limitation"]


def test_dry_run_audit_filename_and_behavior_remain_unchanged(monkeypatch, tmp_path):
    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    result = apply_runner.ApplyResult()
    proposal = {
        "proposal_id": "proposal_a",
        "approved_candidates": [{"filename": "smoke.png"}],
    }

    audit = apply_runner._generate_audit_log(
        proposal=proposal,
        result=result,
        count_before=346,
        mode="DRY-RUN",
        timestamp="2026-05-22T00:00:00Z",
    )

    assert audit["mode"] == "DRY-RUN"
    assert (tmp_path / "proposal_a_audit_20260522.json").exists()
    assert not (tmp_path / "proposal_a_apply_audit_20260522.json").exists()
