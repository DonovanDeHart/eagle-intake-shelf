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
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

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
        gate_mode=LiveGateMode.SMOKE,
        approved_count=1,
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


def test_smoke_gate_proof_still_rejects_three_candidates():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=session,
        approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
        preflight_passed=True,
        smoke_test=False,
        gate_mode=LiveGateMode.SMOKE,
        approved_count=3,
    )

    assert proof.valid is False
    assert any("single-item" in reason for reason in proof.failure_reasons)


def test_production_gate_proof_accepts_multi_item_proposal_with_matching_memory_id():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    proof = GateProof(
        proposal_id="intake_20260606T120000Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260606T120000Z.json",
        live_session=session,
        approval=ApprovalRecord.from_typed_phrase(
            "intake_20260606T120000Z",
            "ENABLE LIVE IMPORT FOR intake_20260606T120000Z",
        ),
        preflight_passed=True,
        smoke_test=False,
        gate_mode=LiveGateMode.PRODUCTION,
        approved_count=5,
        expected_count_before=355,
        expected_count_after=360,
        expected_returned_id_count=5,
        production_proposal_id_match=True,
    )

    assert proof.valid is True
    audit = proof.to_audit_dict()
    assert audit["gate_mode"] == "production"
    assert audit["production_live"] is True
    assert audit["production_proposal_id_match"] is True
    assert audit["approved_count"] == 5
    assert audit["expected_item_count_after"] == 360


def test_production_gate_proof_rejects_missing_runtime_persistent_or_memory_match():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    inactive = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=False)
    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=inactive,
        approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
        preflight_passed=True,
        smoke_test=False,
        gate_mode=LiveGateMode.PRODUCTION,
        approved_count=2,
        production_proposal_id_match=False,
    )

    assert proof.valid is False
    assert any("session" in reason.lower() for reason in proof.failure_reasons)
    assert any("active proposal" in reason.lower() for reason in proof.failure_reasons)


def test_pilot_gate_proof_requires_exact_scope_and_proposal_match():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    proof = GateProof(
        proposal_id="intake_20260525T101628Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260525T101628Z.json",
        live_session=session,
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

    assert proof.valid is True
    audit = proof.to_audit_dict()
    assert audit["gate_mode"] == "pilot"
    assert audit["approved_count"] == 3
    assert audit["expected_item_count_before"] == 349
    assert audit["expected_item_count_after"] == 352
    assert audit["expected_returned_id_count"] == 3


def test_pilot_gate_proof_rejects_non_three_candidate_counts():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    for count in (1, 2, 4, 5):
        proof = GateProof(
            proposal_id="proposal_a",
            proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
            live_session=session,
            approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
            preflight_passed=True,
            smoke_test=False,
            gate_mode=LiveGateMode.PILOT,
            approved_count=count,
            pilot_enabled=True,
            pilot_proposal_id_match=True,
        )

        assert proof.valid is False
        assert any("exactly 3" in reason for reason in proof.failure_reasons)


def test_pilot_gate_proof_requires_pilot_config_and_proposal_id_match():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=session,
        approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
        preflight_passed=True,
        smoke_test=False,
        gate_mode=LiveGateMode.PILOT,
        approved_count=3,
        pilot_enabled=False,
        pilot_proposal_id_match=False,
    )

    assert proof.valid is False
    assert any("Pilot live gate is not enabled" in reason for reason in proof.failure_reasons)
    assert any("pilot proposal id" in reason.lower() for reason in proof.failure_reasons)


def test_pilot_continuation_gate_proof_requires_exact_scope_and_dry_run_audit():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    proof = GateProof(
        proposal_id="intake_20260526T030201Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260526T030201Z.json",
        live_session=session,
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

    assert proof.valid is True
    audit = proof.to_audit_dict()
    assert audit["gate_mode"] == "pilot_continuation"
    assert audit["pilot_continuation_live"] is True
    assert audit["persistent_pilot_continuation_opt_in"] is True
    assert audit["pilot_continuation_proposal_id_match"] is True
    assert audit["pilot_continuation_dry_run_audit_valid"] is True
    assert audit["approved_count"] == 2
    assert audit["expected_item_count_before"] == 350
    assert audit["expected_item_count_after"] == 352
    assert audit["expected_returned_id_count"] == 2


def test_pilot_continuation_gate_proof_accepts_final_one_item_continuation():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    proof = GateProof(
        proposal_id="intake_20260528T100123Z",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/intake_20260528T100123Z.json",
        live_session=session,
        approval=ApprovalRecord.from_typed_phrase(
            "intake_20260528T100123Z",
            "ENABLE LIVE IMPORT FOR intake_20260528T100123Z",
        ),
        preflight_passed=True,
        smoke_test=False,
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        approved_count=1,
        expected_count_before=354,
        expected_count_after=355,
        expected_returned_id_count=1,
        pilot_continuation_enabled=True,
        pilot_continuation_proposal_id_match=True,
        pilot_continuation_dry_run_audit_valid=True,
    )

    assert proof.valid is True
    audit = proof.to_audit_dict()
    assert audit["gate_mode"] == "pilot_continuation"
    assert audit["approved_count"] == 1
    assert audit["expected_item_count_before"] == 354
    assert audit["expected_item_count_after"] == 355
    assert audit["expected_returned_id_count"] == 1


def test_pilot_continuation_gate_proof_rejects_counts_outside_one_or_two():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    for count in (0, 3, 4, 5):
        proof = GateProof(
            proposal_id="proposal_a",
            proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
            live_session=session,
            approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
            preflight_passed=True,
            smoke_test=False,
            gate_mode=LiveGateMode.PILOT_CONTINUATION,
            approved_count=count,
            pilot_continuation_enabled=True,
            pilot_continuation_proposal_id_match=True,
            pilot_continuation_dry_run_audit_valid=True,
        )

        assert proof.valid is False
        assert any("exactly 1 or 2" in reason for reason in proof.failure_reasons)


def test_pilot_continuation_gate_proof_rejects_missing_scope_requirements():
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.live_gate import ApprovalRecord, GateProof, LiveGateMode, LiveSessionState

    session = LiveSessionState.from_config(ShelfConfig(live_writes_enabled=True), requested=True)
    proof = GateProof(
        proposal_id="proposal_a",
        proposal_json_path="B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        live_session=session,
        approval=ApprovalRecord.from_typed_phrase("proposal_a", "ENABLE LIVE IMPORT FOR proposal_a"),
        preflight_passed=True,
        smoke_test=False,
        gate_mode=LiveGateMode.PILOT_CONTINUATION,
        approved_count=3,
        pilot_continuation_enabled=False,
        pilot_continuation_proposal_id_match=False,
        pilot_continuation_dry_run_audit_valid=False,
    )

    assert proof.valid is False
    assert any("Continuation live gate is not enabled" in reason for reason in proof.failure_reasons)
    assert any("continuation proposal id" in reason.lower() for reason in proof.failure_reasons)
    assert any("exactly 1 or 2" in reason for reason in proof.failure_reasons)
    assert any("dry-run audit" in reason.lower() for reason in proof.failure_reasons)
