# Live Smoke Test Readiness Checklist

Status: readiness materials only. This checklist does not authorize or execute the
live smoke test.

Prepared: 2026-05-24

## Repository State

- Branch: `main`
- Commit: `51eaaa77dde4e127583a78a43f12f4421ac421b7`
- Short commit: `51eaaa7`
- Tag: `eagle-intake-shelf-live-gate-v1`
- Tag target: `51eaaa77dde4e127583a78a43f12f4421ac421b7`
- Tag points to HEAD: yes
- Working tree before readiness material creation: clean

## Test Result

- Command run:
  `B:\AI\Tools\EagleIntakeShelf\.venv\Scripts\python.exe -m pytest B:\AI\Tools\EagleIntakeShelf\tests`
- Note: the literal path `B:\AI\Tools\EagleIntakeShelf.venv\Scripts\python.exe`
  was not present; the verified project-local venv was used instead.
- Result: `69 passed in 0.41s`

## Disposable Test Asset

- Folder: `B:\AI\Staging\Eagle_Test_Batches\live_smoke_001\`
- File:
  `B:\AI\Staging\Eagle_Test_Batches\live_smoke_001\disposable_live_smoke_test_input.png`
- File count in folder: exactly one PNG
- Size: 1332 bytes
- SHA-256:
  `D0CD0C5C47D9087525EA42A55FD9829857978B7113353F1C59B73A170E5E42C8`
- Source: generated from scratch as a harmless disposable smoke-test input
- Import status: not imported

## Safety Confirmations

- `live_writes_enabled` remains `false` in:
  `B:\AI\Tools\EagleIntakeShelf\config\shelf_config.example.json`
- `live_writes_enabled` remains `false` in:
  `B:\AI\Tools\EagleIntakeShelf\config\shelf_config.json`
- No live session launch occurred.
- No command was run with `--live-session`.
- No live approval phrase was typed, simulated, or recorded in this checklist.
- No Eagle writes occurred.
- No imports occurred.
- No Eagle write, import, destructive API, or destructive MCP tool was called.
- No UI automation was used.
- No file or folder under `B:\Eagle\*.library\` was touched, inspected, parsed,
  copied from, or modified.
- Optional Web API and MCP availability checks were not performed during this
  readiness pass to avoid contacting Eagle unnecessarily.

## Manual Operator Steps For Later

These steps are for a future operator-run smoke test only. Stop at each stop point
until explicit approval is given for that exact next action.

1. Review this checklist, the live gate design, and the first live smoke test
   procedure.
2. Confirm the repository is still at the approved commit/tag or explicitly record
   any newer commit.
3. Re-run the Eagle Intake Shelf test suite and record the result.
4. Confirm the disposable PNG still exists and its SHA-256 still matches this
   checklist.
5. Confirm Eagle is running and the official required backend surfaces are
   available by read-only checks only.
6. Confirm `live_writes_enabled` is still `false` before any opt-in.
7. Close every existing Eagle Intake Shelf window and tray instance.
8. Verify no Eagle Intake Shelf process is running.
9. Stop before persistent config opt-in.
10. With separate explicit approval, enable persistent live opt-in through the
   approved audited path for that future run.
11. Stop before live session launch.
12. With separate explicit approval, launch exactly one supervised live smoke session with:
    `B:\AI\Tools\EagleIntakeShelf\scripts\run_live_shelf.ps1`
    The script must report a launcher PID and a single runtime PID. It must not
    modify `live_writes_enabled`.
13. Add only the one disposable PNG from the `live_smoke_001` folder to the Shelf.
14. Create a proposal and verify it has exactly one approved candidate.
15. Confirm the proposal screen button says `Approve & Import`.
16. If the button says `Validate Dry Run`, stop immediately and restore
    `live_writes_enabled=false`; the effective live session is not active.
17. Run dry-run validation first and verify it passes.
18. Start the live smoke-test approval flow.
19. Confirm live preflight passes before approval, including backend availability,
    proposal status, expected count, the active manifest source under
    `B:\AI\Staging\Eagle_Test_Batches`, any Shelf-staged candidate copy under
    `B:\AI\Staging\Eagle_Inbox` hash-matching that source, and exactly one approved
    candidate.
20. Stop before typed approval.
21. With separate explicit approval, enter only the proposal-bound approval phrase
    shown by the app for the active proposal. Do not reuse approval text from any
    other proposal.
22. Stop before import.
23. With separate explicit approval, execute the single-item live smoke test.
24. Verify one returned item ID, one item-count delta, read-only resolution of the
    returned item ID, and the expected audit log.

## Mandatory Stop Points

- Stop before config opt-in: persistent live enablement requires separate explicit
  approval and an audited enablement path.
- Stop before live session launch: normal launchers must remain dry-run only.
- Stop if an existing Eagle Intake Shelf instance is still running; a second
  `--live-session` launch will not activate live mode in the existing window.
- Stop if the supervised live launcher reports an unrelated Shelf process or cannot
  identify exactly one runtime process in its launch group.
- Stop if the proposal screen says `Validate Dry Run`; only `Approve & Import` indicates
  an effective live session.
- Stop before typed approval: approval must be proposal-bound and entered only by
  the operator after preflight passes.
- Stop before import: execution of the single live smoke test requires separate
  explicit approval after all prior gates pass.
- Stop immediately on any failed preflight, count mismatch, unexpected candidate
  count, unsafe path, backend failure, or proposal mismatch.

## Rollback And Recovery Warning

Eagle live imports are not transactional. There is no guaranteed automatic rollback.
If a future live smoke test partially succeeds or fails, preserve returned item IDs
and audit data, stop immediately, and do not attempt cleanup. Any cleanup,
deletion, trash move, tag removal, folder removal, retry, or recovery action
requires separate explicit approval.
