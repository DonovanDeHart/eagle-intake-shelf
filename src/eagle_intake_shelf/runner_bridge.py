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
import os
import sys
import threading
from dataclasses import dataclass
from typing import Optional

from .log import get_logger

log = get_logger("runner_bridge")

_import_lock = threading.Lock()
_runner = {}  # cache of imported runner modules/symbols


class RunnerUnavailableError(RuntimeError):
    """Raised when the Eagle Import Runner cannot be imported."""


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


def check_baseline(expected_count: int, runner_dir: str) -> BaselineResult:
    """Read-only: verify the live Eagle item count matches expectation."""
    r = _load_runner(runner_dir)
    client = r["eagle_client"].EagleClient()
    result = r["baseline_checker"].verify_item_count(client, expected_count)
    return BaselineResult(passed=bool(getattr(result, "passed", False)),
                          summary=result.summary())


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
    return ProposalResult(proposal=proposal, proposal_json_path=json_path,
                          proposal_md_path=md_path)


@dataclass
class ApplyResultView:
    aborted: bool
    abort_reason: Optional[str]
    mode: str                 # "DRY-RUN" or "APPLY"
    imported_count: int
    deferred_count: int
    errors: list
    raw: dict


def apply(
    proposal_json_path: str,
    expected_count: int,
    runner_dir: str,
    live: bool = False,
) -> ApplyResultView:
    """
    Execute the runner's apply phase.

    GATED: `live=False` (default) runs dry-run only — no Eagle writes. Passing
    `live=True` would perform real imports; the UI never does this in v1, and enabling
    it requires a separate, explicitly approved change where the exact item_add /
    item_add_tags / item_add_to_folders calls are shown first.
    """
    if live:
        # Hard stop in v1, checked BEFORE loading/touching the runner. This branch is
        # intentionally unreachable from the UI.
        raise RunnerUnavailableError(
            "Live Eagle writes are disabled in v1. Enable only via the separately "
            "approved go-live change."
        )

    r = _load_runner(runner_dir)
    result_obj = r["apply_runner"].apply_proposal(
        proposal_path=proposal_json_path,
        expected_count=expected_count,
        apply=False,  # dry-run; the only value v1 ever passes
    )
    raw = result_obj.to_dict() if hasattr(result_obj, "to_dict") else dict(result_obj)

    # Pull deferred count from the proposal for the audit summary.
    deferred_count = 0
    try:
        with open(proposal_json_path, "r", encoding="utf-8") as f:
            deferred_count = len(json.load(f).get("deferred_candidates", []))
    except OSError:
        pass

    imported = [i for i in raw.get("imported", []) if i.get("status") in ("success", "dry-run")]
    return ApplyResultView(
        aborted=bool(raw.get("aborted")),
        abort_reason=raw.get("abort_reason"),
        mode="DRY-RUN",
        imported_count=len(imported),
        deferred_count=deferred_count,
        errors=raw.get("errors", []),
        raw=raw,
    )
