# First Live Smoke Test Procedure

Status: procedure only. Do not execute during implementation.

This document describes the first operator-run live smoke test after the live import gate
has been implemented, reviewed, and explicitly approved. It does not authorize an import
by itself.

## Preconditions

- Eagle Intake Shelf tests pass.
- All existing Eagle Intake Shelf windows and tray instances are closed before live
  enablement.
- No Eagle Intake Shelf process is running.
- Persistent live opt-in has been enabled by an explicit audited enablement path.
- Exactly one supervised live smoke launch group is started with
  `B:\AI\Tools\EagleIntakeShelf\scripts\run_live_shelf.ps1`.
- Normal launchers and Settings remain unable to enable live import.
- Eagle is running with the official Web API enabled.
- The MCP backend is reachable if tags or folder writes are required.
- No files under `B:\Eagle\*.library\` are inspected or touched.

## Test Batch

Use exactly one disposable file staged under:

```text
B:\AI\Staging\Eagle_Test_Batches\live_smoke_001\
```

Do not use an active production batch item. Do not use files under
`B:\Eagle\*.library\`.

## Procedure

1. Place one disposable supported-format file in the test batch folder.
2. Close every existing Eagle Intake Shelf window and tray instance.
3. Verify no Eagle Intake Shelf process is running.
4. Enable persistent live opt-in for this supervised run.
5. Launch exactly one supervised live smoke session with:

```powershell
& 'B:\AI\Tools\EagleIntakeShelf\scripts\run_live_shelf.ps1'
```

   The script sets `PYTHONPATH`, uses the project venv `python.exe`, refuses to
   start if any existing Shelf process is present, passes `--live-session`, and
   prints the launcher/runtime PIDs. It does not modify `live_writes_enabled`.
6. Drop the single staged test file onto the Shelf.
7. Create a proposal.
8. Review the proposal Markdown and confirm it has exactly one approved candidate.
9. Confirm the proposal screen button says `Approve & Import`.
   - If the button says `Validate Dry Run`, stop immediately and restore
     `live_writes_enabled=false`; the effective live session is not active.
10. Run the dry-run validation first.
11. Start the live smoke-test approval flow.
12. Confirm live preflight passes:
   - Web API reachable.
   - MCP reachable when tags/folders require MCP.
   - Proposal status is `PROPOSED`.
   - Expected live item count matches.
   - The operator-selected source or intake manifest source is under
     `B:\AI\Staging\Eagle_Test_Batches`.
   - If the proposal candidate is the Shelf-staged copy under
     `B:\AI\Staging\Eagle_Inbox\<proposal_id>\files\`, it is tied to the active
     proposal manifest and hash-matches the original smoke source.
   - Candidate count is exactly one.
13. In the approval modal, type exactly:

```text
ENABLE LIVE IMPORT FOR <proposal_id>
```

14. Execute the live smoke test.

## Required Verification

After the single live attempt, verify:

- Returned item ID count is one.
- Live item count delta is one.
- Returned item ID resolves through official read APIs.
- Audit log exists under `B:\AI\Staging\Eagle_Logs`.
- Audit log includes gate results and proposal-bound approval metadata.
- No automatic cleanup was attempted.
- Synthetic/test control item count remains unchanged.

## Stop Conditions

Stop immediately on:

- Any failed preflight check.
- Any proposal with zero or more than one approved candidate.
- Any candidate path outside `B:\AI\Staging\Eagle_Test_Batches`.
- Any backend availability failure.
- Any count invariant mismatch.
- Any write failure or partial import.
- The proposal screen says `Validate Dry Run` instead of `Approve & Import`.
- A second `--live-session` launch reports that another Eagle Intake Shelf instance is
  already running.

Do not proceed to production live imports after this procedure. Larger live batches require
a separate approval after the smoke-test audit passes.
