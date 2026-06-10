"""
The ONLY module that touches the Eagle Import Runner.

Integration strategy (verified against the runner source, not assumed):
  - proposal_generator.generate_proposal(staging_folder, output_prefix,
        stage_name="import", expected_count=None, dry_run=True) -> dict
  - apply_runner.apply_proposal(proposal_path, expected_count, apply=False,
        chunk_size=CHUNK_SIZE) -> ApplyResult
  - baseline_checker.verify_item_count(client, expected_count) -> BaselineCheckResult

These are stable importable callables, so we use direct in-process import. Because the
runner uses bare top-level imports (`from config import ...`), this module is the single
place allowed to mutate sys.path; the runner dir is inserted at sys.path[0]. A subprocess
shim is the documented fallback (ARCHITECTURE.md) if in-process import ever proves
unstable — not needed today.

SAFETY: apply() defaults to dry-run. Live writes are gated behind `live=True`, which the
UI never passes in v1.
"""
from __future__ import annotations

import json
import hashlib
import os
import sys
import threading
from pathlib import Path
from dataclasses import dataclass
from typing import Optional

from .live_gate import GateProof, LiveGateMode, normalize_gate_mode
from .log import get_logger
from .paths import assert_safe_path

log = get_logger("runner_bridge")

_import_lock = threading.Lock()
_runner = {}  # cache of imported runner modules/symbols
_REPO_ROOT = Path(__file__).resolve().parents[2]
_AI_ROOT = _REPO_ROOT.parents[1]
_ALLOWED_PROPOSAL_ROOTS = (
    _AI_ROOT / "Staging" / "Eagle_Metadata_Workbench",
)


class RunnerUnavailableError(RuntimeError):
    """Raised when the Eagle Import Runner cannot be imported."""


class ExistingProposalLoadError(RuntimeError):
    """Raised when a saved shelf cannot restore its exact proposal."""


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(root.resolve(strict=False))
        return True
    except ValueError:
        return False


def _has_library_segment(path: Path) -> bool:
    return any(part.lower().endswith(".library") for part in path.parts)


def _assert_existing_proposal_path_allowed(proposal_json_path: str) -> Path:
    assert_safe_path(proposal_json_path)
    path = Path(proposal_json_path)
    if _has_library_segment(path):
        raise ExistingProposalLoadError(
            f"Proposal path contains a prohibited .library segment: {proposal_json_path}"
        )
    if not any(_is_relative_to(path, root) for root in _ALLOWED_PROPOSAL_ROOTS):
        roots = ", ".join(str(root) for root in _ALLOWED_PROPOSAL_ROOTS)
        raise ExistingProposalLoadError(
            f"Proposal path is outside allowed proposal roots: {proposal_json_path} "
            f"(allowed: {roots})"
        )
    return path


def load_existing_proposal(proposal_json_path: str) -> ProposalResult:
    """Load an already-generated proposal without regenerating or touching Eagle."""
    path = _assert_existing_proposal_path_allowed(proposal_json_path)
    if not path.exists():
        raise ExistingProposalLoadError(f"Proposal JSON does not exist: {proposal_json_path}")
    try:
        with open(path, "r", encoding="utf-8") as f:
            proposal = json.load(f)
    except json.JSONDecodeError as e:
        raise ExistingProposalLoadError(f"Proposal JSON is malformed: {e}") from e
    except OSError as e:
        raise ExistingProposalLoadError(f"Proposal JSON could not be read: {e}") from e
    if not isinstance(proposal, dict):
        raise ExistingProposalLoadError("Proposal JSON must contain an object.")
    proposal_id = proposal.get("proposal_id")
    if not isinstance(proposal_id, str) or not proposal_id.strip():
        raise ExistingProposalLoadError("Proposal ID is missing.")
    status = proposal.get("status")
    if status != "PROPOSED":
        raise ExistingProposalLoadError(f"Proposal status must be PROPOSED, got {status!r}.")
    return ProposalResult(
        proposal=proposal,
        proposal_json_path=str(path),
        proposal_md_path=str(path.with_suffix(".md")),
    )


def _load_runner(runner_dir: str) -> dict:
    """Import the runner modules once, isolating the sys.path mutation here."""
    with _import_lock:
        if _runner:
            return _runner
        if not os.path.isdir(runner_dir):
            raise RunnerUnavailableError(f"Runner dir not found: {runner_dir}")
        if runner_dir not in sys.path:
            sys.path.insert(0, runner_dir)
        try:
            import config as runner_config            # noqa: E402
            import proposal_generator                 # noqa: E402
            import apply_runner                        # noqa: E402
            import baseline_checker                    # noqa: E402
            import eagle_client                        # noqa: E402
            import taxonomy_validator                  # noqa: E402
        except Exception as e:  # pragma: no cover - environment dependent
            raise RunnerUnavailableError(
                f"Failed to import Eagle Import Runner from {runner_dir}: {e}"
            ) from e
        _runner.update({
            "config": runner_config,
            "proposal_generator": proposal_generator,
            "apply_runner": apply_runner,
            "baseline_checker": baseline_checker,
            "eagle_client": eagle_client,
            "taxonomy_validator": taxonomy_validator,
            "workbench_dir": runner_config.WORKBENCH_DIR,
        })
        log.info("Loaded Eagle Import Runner from %s", runner_dir)
        return _runner


@dataclass
class ProposalResult:
    proposal: dict
    proposal_json_path: str
    proposal_md_path: str


@dataclass
class BaselineResult:
    passed: bool
    summary: str


@dataclass
class LivePreflightResult:
    passed: bool
    checks: list
    proposal_id: Optional[str] = None
    approved_count: int = 0
    expected_count_after: Optional[int] = None
    expected_returned_id_count: Optional[int] = None
    gate_mode: str = LiveGateMode.SMOKE.value

    def add(self, name: str, status: str, detail: str = "") -> None:
        self.checks.append({"name": name, "status": status, "detail": detail})
        if status == "FAIL":
            self.passed = False

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "checks": self.checks,
            "proposal_id": self.proposal_id,
            "approved_count": self.approved_count,
            "expected_count_after": self.expected_count_after,
            "expected_returned_id_count": self.expected_returned_id_count,
            "gate_mode": self.gate_mode,
        }


def check_baseline(expected_count: int, runner_dir: str) -> BaselineResult:
    """Read-only: verify the live Eagle item count matches expectation."""
    r = _load_runner(runner_dir)
    client = r["eagle_client"].EagleClient()
    result = r["baseline_checker"].verify_item_count(client, expected_count)
    return BaselineResult(passed=bool(getattr(result, "passed", False)),
                          summary=result.summary())


def get_current_item_count(runner_dir: str) -> int:
    """Read-only: fetch the current live Eagle item count for a fresh baseline."""
    r = _load_runner(runner_dir)
    client = r["eagle_client"].EagleClient()
    return client.get_item_count()


def run_live_preflight(
    proposal_json_path: str,
    expected_count: int,
    runner_dir: str,
    gate_mode: LiveGateMode | str = LiveGateMode.SMOKE,
    expected_proposal_id: str = "",
    pilot_enabled: bool = False,
    pilot_proposal_id: str = "",
    pilot_continuation_enabled: bool = False,
    pilot_continuation_proposal_id: str = "",
) -> LivePreflightResult:
    """Read-only live gate preflight for smoke, pilot, continuation, or production gates."""
    mode = normalize_gate_mode(gate_mode)
    result = LivePreflightResult(passed=True, checks=[], gate_mode=mode.value)
    r = _load_runner(runner_dir)
    cfg = r["config"]

    for name in ("AI_ROOT", "EAGLE_INBOX", "WORKBENCH_DIR", "LOGS_DIR", "TOOLS_DIR", "TEST_BATCHES_DIR"):
        path = getattr(cfg, name, None)
        if path and os.path.isdir(path):
            result.add(f"path:{name}", "PASS", path)
        else:
            result.add(f"path:{name}", "FAIL", f"Missing path: {path}")

    _check_live_proposal_path(result, proposal_json_path, cfg)

    try:
        with open(proposal_json_path, "r", encoding="utf-8") as f:
            proposal = json.load(f)
        result.add("proposal_json", "PASS", proposal_json_path)
    except (OSError, json.JSONDecodeError) as e:
        result.add("proposal_json", "FAIL", str(e))
        return result

    proposal_id = proposal.get("proposal_id")
    result.proposal_id = proposal_id
    status = proposal.get("status")
    result.add("proposal_status", "PASS" if status == "PROPOSED" else "FAIL", str(status))

    candidates = proposal.get("approved_candidates", [])
    result.approved_count = len(candidates)
    result.expected_count_after = expected_count + len(candidates)
    result.expected_returned_id_count = len(candidates)
    if mode == LiveGateMode.SMOKE:
        result.add(
            "smoke_candidate_count",
            "PASS" if len(candidates) == 1 else "FAIL",
            f"approved={len(candidates)}",
        )
    elif mode == LiveGateMode.PILOT:
        result.add(
            "pilot_config_enabled",
            "PASS" if pilot_enabled else "FAIL",
            f"live_pilot_enabled={pilot_enabled}",
        )
        proposal_matches = bool(pilot_proposal_id and pilot_proposal_id == proposal_id)
        result.add(
            "pilot_proposal_id",
            "PASS" if proposal_matches else "FAIL",
            f"configured={pilot_proposal_id or '<empty>'}, active={proposal_id}",
        )
        result.add(
            "pilot_candidate_count",
            "PASS" if len(candidates) == 3 else "FAIL",
            f"approved={len(candidates)}",
        )
    elif mode == LiveGateMode.PILOT_CONTINUATION:
        allowed_continuation_counts = {1, 2}
        result.add(
            "pilot_continuation_config_enabled",
            "PASS" if pilot_continuation_enabled else "FAIL",
            f"live_pilot_continuation_enabled={pilot_continuation_enabled}",
        )
        continuation_matches = bool(
            pilot_continuation_proposal_id and pilot_continuation_proposal_id == proposal_id
        )
        result.add(
            "pilot_continuation_proposal_id",
            "PASS" if continuation_matches else "FAIL",
            f"configured={pilot_continuation_proposal_id or '<empty>'}, active={proposal_id}",
        )
        result.add(
            "pilot_continuation_candidate_count",
            "PASS" if len(candidates) in allowed_continuation_counts else "FAIL",
            f"approved={len(candidates)}",
        )
    elif mode == LiveGateMode.PRODUCTION:
        proposal_matches = bool(expected_proposal_id and expected_proposal_id == proposal_id)
        result.add(
            "production_proposal_id",
            "PASS" if proposal_matches else "FAIL",
            f"expected={expected_proposal_id or '<empty>'}, active={proposal_id}",
        )
        result.add(
            "production_candidate_count",
            "PASS" if len(candidates) > 0 else "FAIL",
            f"approved={len(candidates)}",
        )

    client = r["eagle_client"].EagleClient()
    try:
        client.get_library_info()
        result.add("web api backend", "PASS", "Web API reachable before typed approval.")
    except Exception as e:
        result.add("web api backend", "FAIL", str(e))

    actual_count = None
    try:
        actual_count = client.get_item_count()
        result.add(
            "item_count",
            "PASS" if actual_count == expected_count else "FAIL",
            f"expected={expected_count}, actual={actual_count}",
        )
    except Exception as e:
        result.add("item_count", "FAIL", str(e))

    mcp_required = any(c.get("proposed_tags") or c.get("folder_ids") for c in candidates)
    if mcp_required:
        try:
            client._mcp_post("item_count", {})
            result.add("mcp_backend", "PASS", "MCP reachable before typed approval.")
        except Exception as e:
            result.add("mcp_backend", "FAIL", str(e))

    ai_root = os.path.normcase(os.path.abspath(getattr(cfg, "AI_ROOT", "")))
    test_batches_dir = os.path.normcase(os.path.abspath(getattr(cfg, "TEST_BATCHES_DIR", "")))
    eagle_inbox_dir = os.path.normcase(os.path.abspath(getattr(cfg, "EAGLE_INBOX", "")))
    manifest_entries = _load_intake_manifest_entries(cfg, proposal_id)
    validator = r.get("taxonomy_validator")
    for idx, candidate in enumerate(candidates, 1):
        path = candidate.get("path", "")
        try:
            if hasattr(cfg, "assert_safe_path"):
                cfg.assert_safe_path(path)
            result.add(f"candidate_safe_path:{idx}", "PASS", path)
        except ValueError as e:
            result.add(f"candidate_safe_path:{idx}", "FAIL", str(e))

        if os.path.isfile(path):
            result.add(f"candidate_file_exists:{idx}", "PASS", path)
        else:
            result.add(f"candidate_file_exists:{idx}", "FAIL", path)

        sha = candidate.get("sha256")
        result.add(f"candidate_sha256:{idx}", "PASS" if bool(sha) else "FAIL", str(sha or "missing"))
        if mode == LiveGateMode.SMOKE:
            _check_smoke_source_path(
                result=result,
                idx=idx,
                candidate_path=path,
                candidate_sha256=sha,
                manifest_entries=manifest_entries,
                test_batches_dir=test_batches_dir,
                eagle_inbox_dir=eagle_inbox_dir,
                cfg=cfg,
            )
        elif mode == LiveGateMode.PRODUCTION:
            _check_production_source_path(
                result=result,
                idx=idx,
                candidate_path=path,
                candidate_sha256=sha,
                manifest_entries=manifest_entries,
                ai_root=ai_root,
                eagle_inbox_dir=eagle_inbox_dir,
                cfg=cfg,
            )
        else:
            _check_pilot_source_path(
                result=result,
                idx=idx,
                candidate_path=path,
                candidate_sha256=sha,
                manifest_entries=manifest_entries,
                ai_root=ai_root,
                eagle_inbox_dir=eagle_inbox_dir,
                cfg=cfg,
            )

        tags = list(candidate.get("proposed_tags") or [])
        if validator:
            tax = validator.validate_item_tags(tags)
            result.add(
                f"candidate_taxonomy:{idx}",
                "PASS" if getattr(tax, "valid", False) else "FAIL",
                json.dumps(getattr(tax, "issues", [])),
            )

        status_tags = [tag for tag in tags if tag.startswith("status:")]
        result.add(
            f"candidate_status_tag_count:{idx}",
            "PASS" if len(status_tags) == 1 else "FAIL",
            f"count={len(status_tags)}",
        )

        _check_candidate_folder_assignment(result, idx, candidate, client)

    if mode == LiveGateMode.PILOT_CONTINUATION:
        _check_pilot_continuation_dry_run_audit(
            result=result,
            cfg=cfg,
            proposal_id=str(proposal_id or ""),
            expected_count=expected_count,
            approved_count=len(candidates),
        )

    return result


def _check_live_proposal_path(result: LivePreflightResult, proposal_json_path: str, cfg) -> None:
    try:
        if hasattr(cfg, "assert_safe_path"):
            cfg.assert_safe_path(proposal_json_path)
    except ValueError as e:
        result.add("proposal_safe_path", "FAIL", str(e))
        return

    abs_proposal = os.path.normcase(os.path.abspath(proposal_json_path))
    workbench_dir = os.path.normcase(os.path.abspath(getattr(cfg, "WORKBENCH_DIR", "")))
    if not workbench_dir:
        result.add("proposal_workspace_path", "FAIL", "Missing WORKBENCH_DIR.")
        return
    result.add(
        "proposal_workspace_path",
        "PASS" if _is_under(abs_proposal, workbench_dir) else "FAIL",
        proposal_json_path,
    )


def _check_candidate_folder_assignment(
    result: LivePreflightResult,
    idx: int,
    candidate: dict,
    client,
) -> None:
    """Validate executable folder_ids without deriving IDs from display names."""
    proposed_folder = candidate.get("proposed_folder")
    has_folder_ids_field = "folder_ids" in candidate
    folder_ids = candidate.get("folder_ids")

    if not has_folder_ids_field:
        if proposed_folder:
            result.add(
                f"candidate_folder_assignment:{idx}",
                "PASS",
                "proposed_folder present but no folder_ids; folder assignment will not run.",
            )
        return

    if not proposed_folder:
        result.add(
            f"candidate_folder_assignment:{idx}",
            "FAIL",
            "proposed_folder is required when executable folder_ids are present.",
        )
        return

    if (
        not isinstance(folder_ids, list)
        or not folder_ids
        or any(not isinstance(folder_id, str) or not folder_id.strip() for folder_id in folder_ids)
    ):
        result.add(
            f"candidate_folder_assignment:{idx}",
            "FAIL",
            "folder_ids must be a non-empty list of non-empty strings.",
        )
        return

    missing = []
    for folder_id in folder_ids:
        try:
            folder = client.get_folder(folder_id)
        except Exception as e:
            result.add(
                f"candidate_folder_assignment:{idx}",
                "FAIL",
                f"folder ID lookup failed for {folder_id}: {e}",
            )
            return
        if not folder:
            missing.append(folder_id)

    if missing:
        result.add(
            f"candidate_folder_assignment:{idx}",
            "FAIL",
            "folder ID not found by read-only lookup: " + ", ".join(missing),
        )
        return

    result.add(
        f"candidate_folder_assignment:{idx}",
        "PASS",
        f"folder_ids verified by read-only lookup: {folder_ids}",
    )


def _load_intake_manifest_entries(cfg, proposal_id: Optional[str]) -> list[dict]:
    if not proposal_id:
        return []
    manifest_path = os.path.join(getattr(cfg, "EAGLE_INBOX", ""), proposal_id, "intake_manifest.json")
    try:
        if hasattr(cfg, "assert_safe_path"):
            cfg.assert_safe_path(manifest_path)
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError, json.JSONDecodeError):
        return []
    return list(manifest.get("files") or [])


def _check_smoke_source_path(
    *,
    result: LivePreflightResult,
    idx: int,
    candidate_path: str,
    candidate_sha256: Optional[str],
    manifest_entries: list[dict],
    test_batches_dir: str,
    eagle_inbox_dir: str,
    cfg,
) -> None:
    abs_candidate = os.path.normcase(os.path.abspath(candidate_path))
    in_test_batches = bool(test_batches_dir and abs_candidate.startswith(test_batches_dir + os.sep))
    if in_test_batches:
        result.add(f"smoke_test_path:{idx}", "PASS", candidate_path)
        return

    in_eagle_inbox = bool(eagle_inbox_dir and abs_candidate.startswith(eagle_inbox_dir + os.sep))
    if not in_eagle_inbox:
        result.add(f"smoke_test_path:{idx}", "FAIL", candidate_path)
        return

    entry = _manifest_entry_for_dest(manifest_entries, candidate_path)
    if not entry:
        result.add(f"smoke_manifest_source:{idx}", "FAIL", "No active manifest entry for staged candidate.")
        result.add(f"smoke_hash_match:{idx}", "FAIL", "No manifest source to hash-match.")
        return

    source = str(entry.get("source") or "")
    dest = str(entry.get("dest") or "")
    try:
        if hasattr(cfg, "assert_safe_path"):
            cfg.assert_safe_path(source)
            cfg.assert_safe_path(dest)
    except ValueError as e:
        result.add(f"smoke_manifest_source:{idx}", "FAIL", str(e))
        return

    abs_source = os.path.normcase(os.path.abspath(source))
    source_in_test_batches = bool(test_batches_dir and abs_source.startswith(test_batches_dir + os.sep))
    result.add(
        f"smoke_manifest_source:{idx}",
        "PASS" if source_in_test_batches else "FAIL",
        source,
    )

    if not source_in_test_batches:
        result.add(f"smoke_hash_match:{idx}", "FAIL", "Manifest source is outside Test_Batches.")
        return
    if not os.path.isfile(source):
        result.add(f"smoke_hash_match:{idx}", "FAIL", f"Missing manifest source: {source}")
        return
    if not os.path.isfile(candidate_path):
        result.add(f"smoke_hash_match:{idx}", "FAIL", f"Missing staged candidate: {candidate_path}")
        return

    source_hash = _sha256_file(source)
    staged_hash = _sha256_file(candidate_path)
    expected_hash = str(candidate_sha256 or "").lower()
    hashes_match = bool(expected_hash and source_hash == staged_hash == expected_hash)
    result.add(
        f"smoke_hash_match:{idx}",
        "PASS" if hashes_match else "FAIL",
        f"source={source_hash}, staged={staged_hash}, proposal={expected_hash or 'missing'}",
    )


def _check_pilot_source_path(
    *,
    result: LivePreflightResult,
    idx: int,
    candidate_path: str,
    candidate_sha256: Optional[str],
    manifest_entries: list[dict],
    ai_root: str,
    eagle_inbox_dir: str,
    cfg,
) -> None:
    abs_candidate = os.path.normcase(os.path.abspath(candidate_path))
    if not _is_under(abs_candidate, ai_root):
        result.add(f"pilot_candidate_path:{idx}", "FAIL", candidate_path)
        return
    result.add(f"pilot_candidate_path:{idx}", "PASS", candidate_path)

    if not _is_under(abs_candidate, eagle_inbox_dir):
        result.add(f"pilot_manifest_source:{idx}", "FAIL", "Pilot candidate is not a staged Eagle_Inbox file.")
        result.add(f"pilot_hash_match:{idx}", "FAIL", "No manifest source to hash-match.")
        return

    entry = _manifest_entry_for_dest(manifest_entries, candidate_path)
    if not entry:
        result.add(f"pilot_manifest_source:{idx}", "FAIL", "No active manifest entry for staged candidate.")
        result.add(f"pilot_hash_match:{idx}", "FAIL", "No manifest source to hash-match.")
        return

    source = str(entry.get("source") or "")
    dest = str(entry.get("dest") or "")
    try:
        if hasattr(cfg, "assert_safe_path"):
            cfg.assert_safe_path(source)
            cfg.assert_safe_path(dest)
    except ValueError as e:
        result.add(f"pilot_manifest_source:{idx}", "FAIL", str(e))
        return

    abs_source = os.path.normcase(os.path.abspath(source))
    source_in_ai = _is_under(abs_source, ai_root)
    result.add(
        f"pilot_manifest_source:{idx}",
        "PASS" if source_in_ai else "FAIL",
        source,
    )
    if not source_in_ai:
        result.add(f"pilot_hash_match:{idx}", "FAIL", "Manifest source is outside AI_ROOT.")
        return
    if not os.path.isfile(source):
        result.add(f"pilot_hash_match:{idx}", "FAIL", f"Missing manifest source: {source}")
        return
    if not os.path.isfile(candidate_path):
        result.add(f"pilot_hash_match:{idx}", "FAIL", f"Missing staged candidate: {candidate_path}")
        return

    source_hash = _sha256_file(source)
    staged_hash = _sha256_file(candidate_path)
    expected_hash = str(candidate_sha256 or "").lower()
    hashes_match = bool(expected_hash and source_hash == staged_hash == expected_hash)
    result.add(
        f"pilot_hash_match:{idx}",
        "PASS" if hashes_match else "FAIL",
        f"source={source_hash}, staged={staged_hash}, proposal={expected_hash or 'missing'}",
    )


def _check_production_source_path(
    *,
    result: LivePreflightResult,
    idx: int,
    candidate_path: str,
    candidate_sha256: Optional[str],
    manifest_entries: list[dict],
    ai_root: str,
    eagle_inbox_dir: str,
    cfg,
) -> None:
    abs_candidate = os.path.normcase(os.path.abspath(candidate_path))
    candidate_ok = _is_under(abs_candidate, ai_root) and _is_under(abs_candidate, eagle_inbox_dir)
    result.add(
        f"production_candidate_path:{idx}",
        "PASS" if candidate_ok else "FAIL",
        candidate_path,
    )
    if not candidate_ok:
        result.add(f"production_manifest_source:{idx}", "FAIL", "Production candidate is not a staged AI Eagle_Inbox file.")
        result.add(f"production_hash_match:{idx}", "FAIL", "No manifest source to hash-match.")
        return

    entry = _manifest_entry_for_dest(manifest_entries, candidate_path)
    if not entry:
        result.add(f"production_manifest_source:{idx}", "FAIL", "No active manifest entry for staged candidate.")
        result.add(f"production_hash_match:{idx}", "FAIL", "No manifest source to hash-match.")
        return

    source = str(entry.get("source") or "")
    dest = str(entry.get("dest") or "")
    try:
        if hasattr(cfg, "assert_safe_path"):
            cfg.assert_safe_path(source)
            cfg.assert_safe_path(dest)
    except ValueError as e:
        result.add(f"production_manifest_source:{idx}", "FAIL", str(e))
        return

    abs_source = os.path.normcase(os.path.abspath(source))
    source_in_ai = _is_under(abs_source, ai_root)
    result.add(
        f"production_manifest_source:{idx}",
        "PASS" if source_in_ai else "FAIL",
        source,
    )
    if not source_in_ai:
        result.add(f"production_hash_match:{idx}", "FAIL", "Manifest source is outside AI_ROOT.")
        return
    if not os.path.isfile(source):
        result.add(f"production_hash_match:{idx}", "FAIL", f"Missing manifest source: {source}")
        return
    if not os.path.isfile(candidate_path):
        result.add(f"production_hash_match:{idx}", "FAIL", f"Missing staged candidate: {candidate_path}")
        return

    source_hash = _sha256_file(source)
    staged_hash = _sha256_file(candidate_path)
    expected_hash = str(candidate_sha256 or "").lower()
    hashes_match = bool(expected_hash and source_hash == staged_hash == expected_hash)
    result.add(
        f"production_hash_match:{idx}",
        "PASS" if hashes_match else "FAIL",
        f"source={source_hash}, staged={staged_hash}, proposal={expected_hash or 'missing'}",
    )


def _manifest_entry_for_dest(entries: list[dict], candidate_path: str) -> Optional[dict]:
    candidate = os.path.normcase(os.path.abspath(candidate_path))
    for entry in entries:
        dest = entry.get("dest")
        if dest and os.path.normcase(os.path.abspath(str(dest))) == candidate:
            return entry
    return None


def _is_under(path: str, root: str) -> bool:
    if not root:
        return False
    norm_path = os.path.normcase(os.path.abspath(path))
    norm_root = os.path.normcase(os.path.abspath(root))
    return norm_path == norm_root or norm_path.startswith(norm_root + os.sep)


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_pilot_continuation_dry_run_audit(
    *,
    result: LivePreflightResult,
    cfg,
    proposal_id: str,
    expected_count: int,
    approved_count: int,
) -> None:
    logs_dir = getattr(cfg, "LOGS_DIR", "")
    audit_path = _latest_dry_run_audit_path(logs_dir, proposal_id)
    if not audit_path:
        result.add(
            "pilot_continuation_dry_run_audit",
            "FAIL",
            f"Missing dry-run audit for proposal_id={proposal_id}",
        )
        return
    try:
        if hasattr(cfg, "assert_safe_path"):
            cfg.assert_safe_path(audit_path)
        with open(audit_path, "r", encoding="utf-8") as f:
            audit = json.load(f)
    except json.JSONDecodeError as e:
        result.add(
            "pilot_continuation_dry_run_audit",
            "FAIL",
            f"Malformed dry-run audit JSON: {e}",
        )
        return
    except (OSError, ValueError) as e:
        result.add("pilot_continuation_dry_run_audit", "FAIL", str(e))
        return
    if not isinstance(audit, dict):
        result.add("pilot_continuation_dry_run_audit", "FAIL", "Dry-run audit JSON must be an object.")
        return

    required = (
        "proposal_id",
        "mode",
        "approved_count",
        "item_count_expected",
        "item_count_actual",
        "processed_count",
        "processed_total",
        "processed_summary",
        "aborted",
    )
    missing = [key for key in required if key not in audit]
    if missing:
        result.add(
            "pilot_continuation_dry_run_audit",
            "FAIL",
            "Schema gap: dry-run audit missing " + ", ".join(missing),
        )
        return

    expected_summary = f"{approved_count}/{approved_count} items processed"
    checks = {
        "proposal_id": audit.get("proposal_id") == proposal_id,
        "mode": audit.get("mode") == "DRY-RUN",
        "approved_count": audit.get("approved_count") == approved_count,
        "item_count_expected": audit.get("item_count_expected") == expected_count,
        "item_count_actual": audit.get("item_count_actual") == expected_count,
        "processed_count": audit.get("processed_count") == approved_count,
        "processed_total": audit.get("processed_total") == approved_count,
        "processed_summary": audit.get("processed_summary") == expected_summary,
        "aborted": audit.get("aborted") is False,
    }
    failures = [name for name, passed in checks.items() if not passed]
    if failures:
        result.add(
            "pilot_continuation_dry_run_audit",
            "FAIL",
            "Dry-run audit mismatch: "
            + ", ".join(f"{name}={audit.get(name)!r}" for name in failures),
        )
        return

    result.add(
        "pilot_continuation_dry_run_audit",
        "PASS",
        f"{audit_path}; {expected_summary}; baseline={expected_count}",
    )


def _latest_dry_run_audit_path(logs_dir: str, proposal_id: str) -> Optional[str]:
    if not logs_dir or not proposal_id or not os.path.isdir(logs_dir):
        return None
    prefix = f"{proposal_id}_audit_"
    try:
        candidates = [
            os.path.join(logs_dir, name)
            for name in os.listdir(logs_dir)
            if name.startswith(prefix) and name.endswith(".json")
        ]
    except OSError:
        return None
    if not candidates:
        return None
    return max(candidates, key=os.path.getmtime)


def create_proposal(
    staging_folder: str,
    output_prefix: str,
    runner_dir: str,
    expected_count: Optional[int] = None,
    live_dupe_check: bool = True,
) -> ProposalResult:
    """
    Run the runner's proposal generator over a staged folder and read the result.

    `live_dupe_check=True` makes the runner query the live library for filename
    duplicates (requires Eagle running). On any connection failure we retry offline.
    No Eagle writes occur in this phase.
    """
    r = _load_runner(runner_dir)
    gen = r["proposal_generator"].generate_proposal

    def _run(dry_run: bool) -> dict:
        return gen(
            staging_folder=staging_folder,
            output_prefix=output_prefix,
            stage_name="intake_shelf",
            expected_count=expected_count,
            dry_run=dry_run,
        )

    try:
        proposal = _run(dry_run=not live_dupe_check)
    except Exception as e:
        if live_dupe_check:
            log.warning("Live dup-check failed (%s); retrying offline.", e)
            proposal = _run(dry_run=True)
        else:
            raise

    workbench = r["workbench_dir"]
    json_path = os.path.join(workbench, f"{output_prefix}.json")
    md_path = os.path.join(workbench, f"{output_prefix}.md")
    _augment_proposal_md(md_path, proposal)
    return ProposalResult(proposal=proposal, proposal_json_path=json_path,
                          proposal_md_path=md_path)


def _augment_proposal_md(md_path: str, proposal: dict) -> None:
    """
    Append a clear 'Batch Item Count' section to the generated proposal Markdown.

    The runner's MD has a scan-summary table but no single explicit batch count, which
    can read as incomplete. This is additive (Shelf-side) and does not modify the runner.
    """
    scan = proposal.get("scan_summary", {})
    approved = scan.get("approved", len(proposal.get("approved_candidates", [])))
    deferred = scan.get("deferred", len(proposal.get("deferred_candidates", [])))
    unsupported = scan.get("unsupported", len(proposal.get("unsupported_files", [])))
    total = scan.get("total_files", approved + deferred + unsupported)
    block = (
        "\n---\n\n## Batch Item Count\n\n"
        f"- **Approved to import**: {approved}\n"
        f"- **Skipped (duplicates)**: {deferred}\n"
        f"- **Unsupported**: {unsupported}\n"
        f"- **Total candidates scanned**: {total}\n"
    )
    try:
        if "## Batch Item Count" in open(md_path, encoding="utf-8").read():
            return  # idempotent
        with open(md_path, "a", encoding="utf-8") as f:
            f.write(block)
    except OSError as e:
        log.warning("Could not augment proposal MD %s: %s", md_path, e)


@dataclass
class ApplyResultView:
    aborted: bool
    abort_reason: Optional[str]
    mode: str                 # "DRY-RUN" or "APPLY"
    imported_count: int
    deferred_count: int
    errors: list
    raw: dict
    audit_log_path: Optional[str] = None
    gate_mode: Optional[str] = None


def _folder_assignment_metadata(proposal_json_path: str) -> dict:
    """Return audit metadata for executable folder assignment without resolving names."""
    try:
        with open(proposal_json_path, "r", encoding="utf-8") as f:
            proposal = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {
            "folder_assignment_enabled": False,
            "folder_assignment_note": "proposal unavailable; folder assignment will not run.",
        }

    candidates = proposal.get("approved_candidates", [])
    has_folder_ids = any(
        isinstance(candidate.get("folder_ids"), list) and bool(candidate.get("folder_ids"))
        for candidate in candidates
        if isinstance(candidate, dict)
    )
    has_display_only_folder = any(
        candidate.get("proposed_folder")
        and not (isinstance(candidate.get("folder_ids"), list) and bool(candidate.get("folder_ids")))
        for candidate in candidates
        if isinstance(candidate, dict)
    )
    if has_folder_ids:
        note = "folder_ids present; additive folder assignment may run."
    elif has_display_only_folder:
        note = "proposed_folder present without folder_ids; folder assignment will not run."
    else:
        note = "no folder assignment requested."
    return {
        "folder_assignment_enabled": has_folder_ids,
        "folder_assignment_note": note,
    }


def apply(
    proposal_json_path: str,
    expected_count: int,
    runner_dir: str,
    live: bool = False,
    gate_proof: Optional[GateProof] = None,
) -> ApplyResultView:
    """
    Execute the runner's apply phase.

    GATED: `live=False` (default) runs dry-run only — no Eagle writes. Passing
    `live=True` would perform real imports; the UI never does this in v1, and enabling
    it requires a separate, explicitly approved change where the exact item_add /
    item_add_tags / item_add_to_folders calls are shown first.
    """
    if live and gate_proof is None:
        raise RunnerUnavailableError(
            "Live Eagle writes require a proposal-bound gate proof."
        )
    if live and gate_proof is not None:
        if gate_proof.proposal_json_path != proposal_json_path:
            raise RunnerUnavailableError("Live gate proof does not match proposal path.")
        if not gate_proof.valid:
            raise RunnerUnavailableError(
                "Live gate proof failed: " + "; ".join(gate_proof.failure_reasons)
            )

    r = _load_runner(runner_dir)
    kwargs = {
        "proposal_path": proposal_json_path,
        "expected_count": expected_count,
        "apply": bool(live),
    }
    if live and gate_proof is not None:
        expected_after = (
            gate_proof.expected_count_after
            if gate_proof.expected_count_after is not None
            else expected_count + gate_proof.approved_count
        )
        kwargs["audit_metadata"] = {
            "gate_results": gate_proof.to_audit_dict(),
            "proposal_json_path": proposal_json_path,
            "expected_item_count_after": expected_after,
            "expected_returned_id_count": gate_proof.expected_returned_id_count,
            **_folder_assignment_metadata(proposal_json_path),
            "rollback_limitation": "No transactional rollback; no cleanup attempted.",
        }
    result_obj = r["apply_runner"].apply_proposal(**kwargs)
    raw = result_obj.to_dict() if hasattr(result_obj, "to_dict") else dict(result_obj)

    # Pull deferred count + proposal_id from the proposal for the audit summary.
    deferred_count = 0
    proposal_id = None
    try:
        with open(proposal_json_path, "r", encoding="utf-8") as f:
            proposal = json.load(f)
        deferred_count = len(proposal.get("deferred_candidates", []))
        proposal_id = proposal.get("proposal_id")
    except OSError:
        pass

    audit_log_path = _resolve_audit_log_path(r, proposal_id)

    imported = [
        i for i in raw.get("imported", [])
        if isinstance(i, dict) and i.get("status") in ("success", "dry-run")
    ]
    return ApplyResultView(
        aborted=bool(raw.get("aborted")),
        abort_reason=raw.get("abort_reason"),
        mode="APPLY" if live else "DRY-RUN",
        imported_count=len(imported),
        deferred_count=deferred_count,
        errors=raw.get("errors", []),
        raw=raw,
        audit_log_path=audit_log_path,
        gate_mode=normalize_gate_mode(gate_proof.gate_mode).value if live and gate_proof else None,
    )


def _resolve_audit_log_path(runner: dict, proposal_id: Optional[str]) -> Optional[str]:
    """
    Locate the audit log the runner just wrote for this dry-run.

    The runner names it `<proposal_id>_audit_<YYYYMMDD>.json` under LOGS_DIR. We compute
    that exact path; if it isn't there, fall back to the newest matching log.
    """
    import datetime as _dt
    logs_dir = getattr(runner["config"], "LOGS_DIR", None)
    if not logs_dir or not proposal_id:
        return None
    today = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d")
    apply_expected = os.path.join(logs_dir, f"{proposal_id}_apply_audit_{today}.json")
    if os.path.exists(apply_expected):
        return apply_expected
    expected = os.path.join(logs_dir, f"{proposal_id}_audit_{today}.json")
    if os.path.exists(expected):
        return expected
    try:
        candidates = [os.path.join(logs_dir, f) for f in os.listdir(logs_dir)
                      if f.startswith(f"{proposal_id}_apply_audit_") and f.endswith(".json")]
        if candidates:
            return max(candidates, key=os.path.getmtime)
        candidates = [os.path.join(logs_dir, f) for f in os.listdir(logs_dir)
                      if f.startswith(f"{proposal_id}_audit_") and f.endswith(".json")]
        if candidates:
            return max(candidates, key=os.path.getmtime)
    except OSError:
        pass
    return None


def write_live_gate_audit(
    *,
    logs_dir: str,
    gate_proof: GateProof,
    preflight: dict,
    aborted: bool,
    abort_reason: str,
) -> Path:
    """Write an audit record for a live attempt blocked before runner apply."""
    import datetime as _dt
    now = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stamp = now[:10].replace("-", "")
    path = Path(logs_dir) / f"{gate_proof.proposal_id}_live_gate_{stamp}.json"
    audit = {
        "timestamp_start": now,
        "timestamp_end": now,
        "mode": "LIVE-GATE",
        "proposal_id": gate_proof.proposal_id,
        "proposal_json_path": gate_proof.proposal_json_path,
        "mcp_surface": "pre-apply live gate",
        "gate_results": gate_proof.to_audit_dict(),
        "preflight": preflight,
        "item_count_before": None,
        "expected_item_count_after": None,
        "item_count_after": None,
        "approved_count": 0,
        "item_ids_targeted": [],
        "write_payloads": [],
        "write_success_count": 0,
        "write_failure_count": 0,
        "imported_items": [],
        "tag_operations": [],
        "folder_operations": [],
        "item_get_verification_results": [],
        "ai_search_status": None,
        "aborted": aborted,
        "abort_reason": abort_reason,
        "rollback_limitation": "No transactional rollback; no cleanup attempted.",
    }
    os.makedirs(path.parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2, ensure_ascii=False)
    return path
