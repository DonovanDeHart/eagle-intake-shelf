"""Runtime-only live import gate primitives.

This module performs no Eagle calls. It only models local gate state used before
the runner bridge is allowed to consider a live apply.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from .config import ShelfConfig

LIVE_SESSION_FLAG = "--live-session"


class LiveGateMode(str, Enum):
    """Explicit live gate modes; pilot is not a generic production import mode."""

    SMOKE = "smoke"
    PILOT = "pilot"
    PILOT_CONTINUATION = "pilot_continuation"
    PRODUCTION = "production"


def normalize_gate_mode(value: "LiveGateMode | str") -> LiveGateMode:
    if isinstance(value, LiveGateMode):
        return value
    return LiveGateMode(str(value))


def parse_live_session_flag(argv: list[str]) -> tuple[bool, list[str]]:
    """Return whether live session was requested and argv with our flag removed."""
    requested = LIVE_SESSION_FLAG in argv[1:]
    cleaned = [argv[0], *[arg for arg in argv[1:] if arg != LIVE_SESSION_FLAG]]
    return requested, cleaned


def approval_phrase(proposal_id: str) -> str:
    """Return the exact proposal-bound live approval phrase."""
    return f"ENABLE LIVE IMPORT FOR {proposal_id}"


@dataclass(frozen=True)
class LiveSessionState:
    """Effective live session state for the current app process."""

    requested: bool
    persistent_enabled: bool
    active: bool
    block_reason: str = ""

    @classmethod
    def from_config(cls, config: ShelfConfig, requested: bool) -> "LiveSessionState":
        persistent_enabled = bool(config.live_writes_enabled)
        active = bool(requested and persistent_enabled)
        if requested and not persistent_enabled:
            return cls(
                requested=True,
                persistent_enabled=False,
                active=False,
                block_reason="Runtime live session is inert until persistent config opt-in is enabled.",
            )
        return cls(
            requested=bool(requested),
            persistent_enabled=persistent_enabled,
            active=active,
            block_reason="" if active or not requested else "Runtime live session was not requested.",
        )


@dataclass(frozen=True)
class ApprovalRecord:
    """Proposal-bound typed approval result."""

    proposal_id: str
    expected_phrase: str
    matched: bool
    approved_at: str

    @classmethod
    def from_typed_phrase(cls, proposal_id: str, typed_phrase: str) -> "ApprovalRecord":
        expected = approval_phrase(proposal_id)
        return cls(
            proposal_id=proposal_id,
            expected_phrase=expected,
            matched=(typed_phrase == expected),
            approved_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )

    def to_audit_dict(self) -> dict:
        """Serialize approval metadata without storing arbitrary typed input."""
        return {
            "typed_approval_proposal_id": self.proposal_id,
            "typed_approval_phrase_matched": self.matched,
            "typed_approval_at": self.approved_at,
        }


@dataclass(frozen=True)
class GateProof:
    """All local gates required before a live apply may be considered."""

    proposal_id: str
    proposal_json_path: str
    live_session: LiveSessionState
    approval: ApprovalRecord
    preflight_passed: bool
    smoke_test: bool
    gate_mode: LiveGateMode | str = LiveGateMode.SMOKE
    approved_count: int = 1
    expected_count_before: Optional[int] = None
    expected_count_after: Optional[int] = None
    expected_returned_id_count: Optional[int] = None
    pilot_enabled: bool = False
    pilot_proposal_id_match: bool = False
    pilot_continuation_enabled: bool = False
    pilot_continuation_proposal_id_match: bool = False
    pilot_continuation_dry_run_audit_valid: bool = False
    production_proposal_id_match: bool = False

    @property
    def failure_reasons(self) -> list[str]:
        reasons: list[str] = []
        mode = normalize_gate_mode(self.gate_mode)
        if not self.live_session.active:
            reasons.append(self.live_session.block_reason or "Live session is not active.")
        if self.approval.proposal_id != self.proposal_id:
            reasons.append("Typed approval is for a different proposal.")
        if not self.approval.matched:
            reasons.append("Typed approval phrase did not match the proposal-bound phrase.")
        if not self.preflight_passed:
            reasons.append("Live preflight did not pass.")
        if mode == LiveGateMode.SMOKE and (not self.smoke_test or self.approved_count != 1):
            reasons.append("Only the first single-item live smoke-test path is enabled.")
        if mode == LiveGateMode.PILOT:
            if not self.pilot_enabled:
                reasons.append("Pilot live gate is not enabled.")
            if not self.pilot_proposal_id_match:
                reasons.append("Configured pilot proposal id does not match the active proposal.")
            if self.approved_count != 3:
                reasons.append("Pilot live gate requires exactly 3 approved candidates.")
        if mode == LiveGateMode.PILOT_CONTINUATION:
            if not self.pilot_continuation_enabled:
                reasons.append("Continuation live gate is not enabled.")
            if not self.pilot_continuation_proposal_id_match:
                reasons.append("Configured continuation proposal id does not match the active proposal.")
            if self.approved_count not in (1, 2):
                reasons.append("Pilot continuation live gate requires exactly 1 or 2 approved candidates.")
            if not self.pilot_continuation_dry_run_audit_valid:
                reasons.append("Pilot continuation dry-run audit validation did not pass.")
        if mode == LiveGateMode.PRODUCTION:
            if not self.production_proposal_id_match:
                reasons.append("Production live gate active proposal id does not match the loaded proposal.")
            if self.approved_count < 1:
                reasons.append("Production live gate requires at least one approved candidate.")
        return reasons

    @property
    def valid(self) -> bool:
        return not self.failure_reasons

    def to_audit_dict(self) -> dict:
        mode = normalize_gate_mode(self.gate_mode)
        return {
            "proposal_id": self.proposal_id,
            "proposal_json_path": self.proposal_json_path,
            "gate_mode": mode.value,
            "persistent_config_opt_in": self.live_session.persistent_enabled,
            "runtime_session_opt_in": self.live_session.requested,
            "runtime_session_active": self.live_session.active,
            "preflight_passed": self.preflight_passed,
            "smoke_test": self.smoke_test,
            "pilot_live": mode == LiveGateMode.PILOT,
            "pilot_continuation_live": mode == LiveGateMode.PILOT_CONTINUATION,
            "production_live": mode == LiveGateMode.PRODUCTION,
            "persistent_pilot_opt_in": self.pilot_enabled,
            "pilot_proposal_id_match": self.pilot_proposal_id_match,
            "persistent_pilot_continuation_opt_in": self.pilot_continuation_enabled,
            "pilot_continuation_proposal_id_match": self.pilot_continuation_proposal_id_match,
            "pilot_continuation_dry_run_audit_valid": self.pilot_continuation_dry_run_audit_valid,
            "production_proposal_id_match": self.production_proposal_id_match,
            "approved_count": self.approved_count,
            "expected_item_count_before": self.expected_count_before,
            "expected_item_count_after": self.expected_count_after,
            "expected_returned_id_count": self.expected_returned_id_count,
            "valid": self.valid,
            "failure_reasons": self.failure_reasons,
            **self.approval.to_audit_dict(),
        }
