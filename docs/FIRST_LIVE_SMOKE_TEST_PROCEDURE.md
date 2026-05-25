# First Live Smoke Test Procedure

Status: procedure only. Do not execute during implementation.

This document describes the first operator-run live smoke test after the live import gate
has been implemented, reviewed, and explicitly approved. It does not authorize an import
by itself.

## Preconditions

- Eagle Intake Shelf tests pass.
- Persistent live opt-in has been enabled by an explicit audited enablement path.
- The app is launched with the runtime/session live flag for this session only.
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
2. Launch Eagle Intake Shelf with the explicit live-session runtime flag.
3. Drop the single staged test file onto the Shelf.
4. Create a proposal.
5. Review the proposal Markdown and confirm it has exactly one approved candidate.
6. Run the dry-run validation first.
7. Start the live smoke-test approval flow.
8. Confirm live preflight passes:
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
9. In the approval modal, type exactly:

```text
ENABLE LIVE IMPORT FOR <proposal_id>
```

10. Execute the live smoke test.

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

Do not proceed to production live imports after this procedure. Larger live batches require
a separate approval after the smoke-test audit passes.
