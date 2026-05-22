"""Live import gate tests: no Eagle calls, runner calls are mocked."""
from __future__ import annotations


def test_runtime_live_session_is_inert_without_persistent_config():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import LiveSessionState

    cfg = ShelfConfig(live_writes_enabled=False)
    state = LiveSessionState.from_config(config=cfg, requested=True)

    assert state.requested is True
    assert state.persistent_enabled is False
    assert state.active is False
    assert "persistent" in state.block_reason.lower()


def test_runtime_live_session_activates_only_with_persistent_config():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import LiveSessionState

    cfg = ShelfConfig(live_writes_enabled=True)
    state = LiveSessionState.from_config(config=cfg, requested=True)

    assert state.requested is True
    assert state.persistent_enabled is True
    assert state.active is True
    assert state.block_reason == ""


def test_parse_live_session_flag_removes_flag_for_qt():
    from eagle_intake_shelf.live_gate import parse_live_session_flag

    requested, cleaned = parse_live_session_flag(["app", "--live-session", "--style", "Fusion"])

    assert requested is True
    assert cleaned == ["app", "--style", "Fusion"]


def test_parse_live_session_flag_defaults_to_false():
    from eagle_intake_shelf.live_gate import parse_live_session_flag

    requested, cleaned = parse_live_session_flag(["app", "--style", "Fusion"])

    assert requested is False
    assert cleaned == ["app", "--style", "Fusion"]


def test_approval_record_requires_exact_proposal_bound_phrase():
    from eagle_intake_shelf.live_gate import ApprovalRecord

    record = ApprovalRecord.from_typed_phrase(
        proposal_id="intake_20260522T010203Z",
        typed_phrase="ENABLE LIVE IMPORT FOR intake_20260522T010203Z",
    )

    assert record.proposal_id == "intake_20260522T010203Z"
    assert record.matched is True
    assert record.expected_phrase == "ENABLE LIVE IMPORT FOR intake_20260522T010203Z"


def test_approval_record_rejects_generic_or_wrong_proposal_phrase():
    from eagle_intake_shelf.live_gate import ApprovalRecord

    generic = ApprovalRecord.from_typed_phrase(
        proposal_id="proposal_a",
        typed_phrase="ENABLE LIVE IMPORT",
    )
    wrong = ApprovalRecord.from_typed_phrase(
        proposal_id="proposal_a",
        typed_phrase="ENABLE LIVE IMPORT FOR proposal_b",
    )

    assert generic.matched is False
    assert wrong.matched is False


def test_gate_proof_requires_active_session_and_matching_approval():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    approval = ApprovalRecord.from_typed_phrase(
        proposal_id="proposal_a",
        typed_phrase="ENABLE LIVE IMPORT FOR proposal_a",
    )
    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=session,
        approval=approval,
        preflight_passed=True,
        smoke_test=True,
    )

    assert proof.valid is True
    assert proof.failure_reasons == []


def test_gate_proof_rejects_inactive_session_or_failed_preflight():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=False), requested=True)
    approval = ApprovalRecord.from_typed_phrase(
        proposal_id="proposal_a",
        typed_phrase="ENABLE LIVE IMPORT FOR proposal_a",
    )
    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=session,
        approval=approval,
        preflight_passed=False,
        smoke_test=True,
    )

    assert proof.valid is False
    assert any("session" in reason.lower() for reason in proof.failure_reasons)
    assert any("preflight" in reason.lower() for reason in proof.failure_reasons)
