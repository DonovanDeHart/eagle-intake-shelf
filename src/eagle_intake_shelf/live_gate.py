"""Runtime-only live import gate primitives.

This module performs no Eagle calls. It only models local gate state used before
the runner bridge is allowed to consider a live apply.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .config import ShelfConfig

LIVE_SESSION_FLAG = "--live-session"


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
    """All local gates required before a live smoke-test apply may be considered."""

    proposal_id: str
    proposal_json_path: str
    live_session: LiveSessionState
    approval: ApprovalRecord
    preflight_passed: bool
    smoke_test: bool

    @property
    def failure_reasons(self) -> list[str]:
        reasons: list[str] = []
        if not self.live_session.active:
            reasons.append(self.live_session.block_reason or "Live session is not active.")
        if self.approval.proposal_id != self.proposal_id:
            reasons.append("Typed approval is for a different proposal.")
        if not self.approval.matched:
            reasons.append("Typed approval phrase did not match the proposal-bound phrase.")
        if not self.preflight_passed:
            reasons.append("Live preflight did not pass.")
        if not self.smoke_test:
            reasons.append("Only the first single-item live smoke-test path is enabled.")
        return reasons

    @property
    def valid(self) -> bool:
        return not self.failure_reasons

    def to_audit_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "proposal_json_path": self.proposal_json_path,
            "persistent_config_opt_in": self.live_session.persistent_enabled,
            "runtime_session_opt_in": self.live_session.requested,
            "runtime_session_active": self.live_session.active,
            "preflight_passed": self.preflight_passed,
            "smoke_test": self.smoke_test,
            "valid": self.valid,
            "failure_reasons": self.failure_reasons,
            **self.approval.to_audit_dict(),
        }
