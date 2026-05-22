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
