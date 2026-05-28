# Live Import Gate Design

## 1. Purpose

This document designs the operational go-live gate for Eagle Intake Shelf live imports.
It is not a new import stage and does not authorize live import by itself.

The current Shelf remains dry-run only. This design describes the future conditions that
must all pass before the Shelf may call the Import Runner with live apply semantics.

Out of scope:

- Implementing live import.
- Enabling live writes.
- Performing Eagle writes.
- Importing files.
- Reading, writing, copying from, parsing, or inspecting anything inside
  `B:\Eagle\*.library\`.
- Modifying Eagle library internals.

## 2. Current Flow Summary

### Dry-run proposal flow

The current Eagle Intake Shelf flow is:

1. The operator drops files or folders onto the Shelf.
2. `main_window.py` expands the candidate list and calls `staging.stage_candidates(...)`.
3. Staged payloads are copied under `B:\AI\Staging\Eagle_Inbox\intake_<timestamp>\`.
4. `runner_bridge.create_proposal(...)` imports the Eagle Import Runner and calls
   `proposal_generator.generate_proposal(...)`.
5. The Import Runner writes proposal JSON and Markdown files under
   `B:\AI\Staging\Eagle_Metadata_Workbench\`.
6. `runner_bridge._augment_proposal_md(...)` appends a Shelf-side batch count section to
   the generated Markdown.
7. `review_view.py` renders approved, deferred, unsupported, folder, and tag summaries.
8. The review action runs `runner_bridge.apply(...)` as a dry-run validation.
9. The Shelf displays the dry-run result and links to the audit log when available.

### `live_writes_enabled=false` enforcement

`live_writes_enabled` is currently false by default and is treated as a display/config
state, not an enablement mechanism:

- `src/eagle_intake_shelf/config.py` sets `DEFAULTS["live_writes_enabled"] = False`.
- `config/shelf_config.example.json` sets `"live_writes_enabled": false`.
- The local `config/shelf_config.json`, when present, is expected to remain false unless
  a separately approved implementation changes the gate.
- `settings_dialog.py` shows live import as disabled, keeps the checkbox disabled, and
  does not modify `config.live_writes_enabled` on save.
- `review_view.py` uses this value only to choose dry-run safety text and button labels.

### `live=False` and `apply=False` enforcement

The executable live-write block is currently in the Shelf bridge:

- `main_window.py` calls `runner_bridge.apply(..., live=False)`.
- `runner_bridge.apply(...)` defaults `live=False`.
- If `live=True` is passed, `runner_bridge.apply(...)` raises
  `RunnerUnavailableError` before loading or touching the Import Runner.
- When dry-run proceeds, `runner_bridge.apply(...)` calls
  `apply_runner.apply_proposal(..., apply=False)`.

This means the Shelf cannot currently request Import Runner live mode through the UI.

### Proposal Markdown, validation, and audit flow

The Import Runner is the source of proposal, validation, and audit behavior:

- `proposal_generator.py` scans staged files, computes SHA-256 hashes, detects duplicate
  risks, maps controlled taxonomy tags, validates proposal tags, and writes proposal JSON
  plus Markdown.
- Proposal Markdown contains scan summary, approved candidates, deferred candidates,
  unsupported files, and safety attestations. The Shelf adds a `Batch Item Count`
  section for operator readability.
- `apply_runner.py` performs preflight checks before dry-run or apply:
  proposal status, expected item count, and staged candidate file existence.
- Dry-run apply writes no Eagle data and records dry-run item operations in an audit log.
- Audit logs are written under `B:\AI\Staging\Eagle_Logs\`.
- `runner_bridge._resolve_audit_log_path(...)` locates the audit log by proposal ID and
  date, then the Shelf exposes open/copy audit-log actions.

## 3. Live Import Enablement Model

Live import must require a triple gate. All gates must pass in the same session before
the Shelf can pass live apply semantics to the Import Runner.

### Gate 1: Persistent config opt-in

Persistent config must explicitly opt in to live import.

Required behavior:

- Default remains `"live_writes_enabled": false`.
- Example config remains false.
- Settings must not silently enable live import.
- Any future persistent opt-in must be visible in the UI and audit logs.
- A missing config key, malformed config, or config fallback must resolve to dry-run only.

### Gate 2: Runtime/session opt-in

Runtime or session opt-in must be inert unless persistent config opt-in is already
enabled.

Required behavior:

- If persistent config says `live_writes_enabled=false`, runtime/session live controls
  must be disabled or ignored.
- A command-line flag, environment variable, launcher switch, or in-app session toggle
  must never enable live mode by itself.
- Startup launch must never carry live mode implicitly.
- Runtime/session opt-in must expire when the app exits or after one live attempt,
  whichever comes first.
- Runtime/session opt-in must be logged with the live attempt audit metadata.

### Gate 3: Proposal-bound typed approval

Typed approval must be bound to one proposal ID and must not be reusable.

Required approval phrase:

```text
ENABLE LIVE IMPORT FOR <proposal_id>
```

Required behavior:

- The phrase must use the exact proposal ID from the loaded proposal JSON.
- Generic phrases such as `ENABLE LIVE IMPORT`, `APPROVE`, or `IMPORT` must fail.
- Approval for proposal `A` must not apply to proposal `B`.
- Approval must expire after one live attempt, after proposal regeneration, or after app
  restart.
- The audit log must record the proposal ID, approval timestamp, and whether typed
  approval matched. It must not store unrelated user input.

## 4. Operator Approval Gate

Before accepting typed approval, the UI must display a live-import confirmation view with:

- Proposal JSON path.
- Proposal Markdown path.
- Proposal ID.
- Approved import count.
- Deferred and unsupported counts.
- Expected pre-apply item count.
- Expected post-apply item count.
- Exact mode: `LIVE APPLY`.
- Audit log destination.
- Statement that Eagle does not provide transactional rollback.
- Statement that no automatic delete or cleanup will be attempted on failure.

The approval button must remain disabled until:

- Persistent config opt-in is true.
- Runtime/session opt-in is active.
- The loaded proposal is still the active proposal.
- Preflight has passed.
- The typed phrase exactly equals `ENABLE LIVE IMPORT FOR <proposal_id>`.

## 5. Preflight Checks

Live preflight must run immediately before any live apply attempt. A stale successful
dry-run is not enough.

Required checks:

- Canonical paths exist:
  - `B:\AI`
  - `B:\AI\Staging\Eagle_Inbox`
  - `B:\AI\Staging\Eagle_Metadata_Workbench`
  - `B:\AI\Staging\Eagle_Logs`
  - `B:\AI\Tools\EagleImportRunner`
- No input, staging, proposal, audit, or config path matches `B:\Eagle\*.library\`.
- Eagle Web API is reachable on `127.0.0.1:41595`.
- MCP proxy is reachable on `127.0.0.1:41596` when tag or folder MCP tools are required.
- Proposal JSON exists and has status `PROPOSED`.
- Proposal ID in memory matches proposal ID on disk.
- Proposal approved candidate count is greater than zero.
- For the first smoke test, approved candidate count is exactly one.
- Every approved candidate file still exists under an allowed staging path.
- SHA-256 values are present in the proposal for every approved candidate.
- Taxonomy validation has no errors.
- Tag count is at or below the configured maximum.
- Exactly one `status:` tag is proposed for every approved candidate.
- The live item count equals configured `expected_count` immediately before apply.
- Expected post-apply count equals `expected_count + approved_count`.

Any failed preflight must stop before calling Import Runner live apply.

## 6. Official MCP/Web API Write Path

The Shelf must not write to Eagle directly. It may only coordinate the existing Import
Runner.

Allowed future live path:

1. Shelf validates all gates.
2. Shelf calls a live-capable bridge method with gate proof.
3. Bridge calls Import Runner `apply_runner.apply_proposal(..., apply=True)`.
4. Import Runner uses official Web API/MCP write paths only.

Allowed write operations:

- `item_add` / Web API `addFromPath` for importing staged files.
- `item_add_tags` for additive tags.
- `item_add_to_folders` for additive folder assignment, only after explicit folder ID
  resolution exists.
- `folder_create` only with separate explicit approval.

Forbidden during normal live import:

- Direct `.library` file access.
- `item_update`.
- `item_move_to_trash`.
- `item_remove_tags`.
- `item_remove_from_folders`.
- `item_remove_comment`.
- `tag_update`.
- `tag_merge`.
- `tag_group_delete`.
- UI automation for writes.

Folder assignment limitation:

The current proposals carry folder suggestions by name. Live folder assignment must not
be enabled from those suggestions until the implementation resolves approved folder IDs
through official APIs and records exact folder payloads in the proposal or gate proof.

## 7. Audit Logging

Live attempts must produce an audit log under `B:\AI\Staging\Eagle_Logs\` even when they
abort before writes.

Required live audit fields:

- `timestamp_start`
- `timestamp_end`
- `mode`
- `proposal_id`
- `proposal_json_path`
- `proposal_md_path`
- `mcp_surface`
- `gate_results`
- `persistent_config_opt_in`
- `runtime_session_opt_in`
- `typed_approval_phrase_matched`
- `typed_approval_proposal_id`
- `item_count_before`
- `expected_item_count_after`
- `item_count_after`
- `approved_count`
- `item_ids_targeted`
- `write_payloads`
- `write_success_count`
- `write_failure_count`
- `imported_items`
- `tag_operations`
- `folder_operations`
- `item_get_verification_results`
- `ai_search_status`
- `aborted`
- `abort_reason`
- `rollback_limitation`

The log must make it clear whether no writes occurred, partial writes occurred, or the
count invariant passed.

## 8. Rollback and Recovery Limitations

Eagle live imports are not transactional.

Required failure behavior:

- Stop immediately on first write failure or count invariant mismatch.
- Preserve all returned item IDs.
- Preserve exact payloads already sent.
- Report partial item IDs to the operator.
- Do not attempt automatic deletion.
- Do not call destructive tools without separate explicit approval.
- Recommend manual Eagle UI inspection for cleanup.
- On retry, regenerate or revalidate the proposal with live duplicate checks so already
  imported files can be deferred or skipped.

The UI must not present rollback as automatic or guaranteed.

## 9. First Single-item Live Smoke Test

The first live run must be a smoke test, not a production batch import.

Rules:

- Use exactly one operator-selected staged test file.
- The file must be under `B:\AI\Staging\Eagle_Test_Batches`.
- The file must not come from an active production batch.
- The proposal must have exactly one approved candidate.
- The same triple gate applies.
- The UI must label the run as `Live smoke test`.
- After the run, verify:
  - returned item ID count is one
  - item count delta is one
  - returned item ID resolves through official read APIs
  - audit log exists
  - no synthetic/test control item was modified
- No larger live batch may be enabled until the smoke test audit passes and the operator
  explicitly approves moving beyond smoke-test mode.

## 10. UI Behavior

Default UI behavior remains dry-run.

Required UI states:

- Dry-run default:
  - Button label remains `Validate Dry Run`.
  - Safety text states no Eagle writes will occur.
  - Settings show live import disabled unless persistent config opt-in is true.
- Live eligible:
  - UI shows a distinct live warning state.
  - Button label changes only after all gates except typed approval are satisfied.
  - Operator must review proposal details before typing approval.
- Live blocked:
  - UI shows the failed gate reason.
  - No hidden fallback to dry-run when the operator requested live; instead, the UI must
    stop and explain the blocker.
- Saved shelves:
  - Saved shelf records may keep proposal and audit paths.
  - Saved shelves must not preserve typed approval.
  - Reopened shelves must require fresh preflight and fresh proposal-bound approval.
- Completion:
  - Successful dry-run sets status `validated`.
  - Successful live smoke test may set a distinct local status such as
    `live-smoke-complete`.
  - Production `imported` status remains unavailable until separately implemented and
    approved.

## 11. Config and Launcher Behavior

Persistent config:

- Default and example values remain dry-run only.
- `live_writes_enabled` must be false unless an operator intentionally edits or enables
  the future persistent gate.
- Manual config editing may be acceptable for the first implementation, but it is not the
  intended long-term operator path.
- The long-term path should be a dedicated audited enablement script such as
  `enable_live_import.ps1` or `go_live.ps1`, which makes the persistent opt-in explicit
  and reviewable without changing normal launchers or Settings.
- Config fallback must never enable live import.

Runtime/session control:

- Runtime/session opt-in is inert unless persistent config opt-in is already enabled.
- A launcher flag must not override persistent config.
- Startup shortcuts must launch dry-run unless persistent config and explicit session
  opt-in are both present.
- Runtime/session live state must be visible in the app.
- Runtime/session live state must expire after one live attempt or app exit.

Launcher behavior:

- Existing launchers must continue to start normal dry-run Shelf behavior.
- Any future live launcher switch must be explicit, documented, and logged.
- No shortcut creation script may create a live-enabled shortcut by default.

## 12. Tests Required Before Implementation Approval

Dry-run default tests:

- Loading defaults yields `live_writes_enabled is False`.
- Loading example config yields `live_writes_enabled is False`.
- Missing config falls back to dry-run.
- Settings save does not enable live import.
- Review button text remains `Validate Dry Run` when live is disabled.
- `runner_bridge.apply(...)` defaults `live=False`.
- Current UI path calls `runner_bridge.apply(..., live=False)`.
- Bridge dry-run path passes `apply=False` to Import Runner.

Gate tests:

- `live=True` fails when persistent config opt-in is false.
- Runtime/session opt-in is ignored when persistent config opt-in is false.
- `apply=True` is impossible without persistent config opt-in.
- `apply=True` is impossible without runtime/session opt-in.
- `apply=True` is impossible without exact proposal-bound typed approval.
- Typed approval for proposal `A` fails for proposal `B`.
- Generic typed approval phrases fail.
- Approval expires after one attempted live run.
- Approval is not restored from saved shelves.

Preflight tests:

- Missing candidate file blocks live apply.
- Unsafe `.library` path blocks live apply.
- Proposal status other than `PROPOSED` blocks live apply.
- Expected count mismatch blocks live apply.
- Taxonomy validation errors block live apply.
- Multiple `status:` tags block live apply.
- First smoke test blocks proposals with zero or more than one approved candidate.
- First smoke test blocks files outside `B:\AI\Staging\Eagle_Test_Batches`.

Audit tests:

- Aborted live attempt writes or returns audit data showing no writes occurred.
- Successful live smoke test audit includes proposal ID, gate results, item count before,
  expected count after, returned item ID, and verification result.
- Partial failure audit includes processed item IDs and does not attempt cleanup.

## 13. Implementation Boundary for Future Work

The future implementation should be small and explicit:

- Add a gate-proof object or equivalent bridge input.
- Keep all live decision logic in the Shelf/bridge layer.
- Keep all Eagle writes inside the Import Runner.
- Do not add new Eagle write clients in UI code.
- Do not broaden supported file formats as part of live-gate work.
- Do not add destructive recovery automation.
- Do not enable folder assignment until folder IDs are explicit and audited.

Approval of this design document is not approval to implement live import.

## 14. Live Gate v2 Small-batch Pilot

Live Gate v2 adds one narrow pilot path beside the existing smoke gate. It is not a
generic production import mode.

Smoke gate behavior remains unchanged:

- Gate mode is `smoke`.
- The proposal must have exactly one approved candidate.
- The smoke source/manifest/hash checks continue to require the approved smoke-source
  provenance rules.

Pilot gate behavior is exact-scope:

- Gate mode is `pilot`.
- `live_writes_enabled` must be true.
- `live_pilot_enabled` must be true.
- `live_pilot_proposal_id` must exactly match the active proposal ID.
- The proposal must have exactly three approved candidates.
- Expected post-apply count is derived as
  `expected_count + approved_count`; it is not hardcoded.
- For the current pilot proposal, the expected count transition is `349 -> 352`.
- Each staged candidate must map through the intake manifest to a safe `B:\AI` source
  path, and source/staged/proposal SHA-256 values must match.
- Folder assignment remains disabled unless explicit resolved `folder_ids` are present
  and audited.

Pilot approval still requires the exact proposal-bound phrase:

```text
ENABLE LIVE IMPORT FOR <proposal_id>
```

Pilot audits must distinguish `gate_mode: pilot` from `gate_mode: smoke`, record the
pilot config opt-in and proposal ID match, record expected returned item ID count, and
preserve the no-rollback/no-cleanup posture.

## 15. Live Gate v2 Pilot Continuation

Pilot continuation is a narrow partial-success recovery gate for a reviewed pilot where
one item has already imported and the original proposal must not be retried unchanged.
It is not a generic batch-size expansion.

Continuation gate behavior is exact-scope:

- Gate mode is `pilot_continuation`.
- `live_writes_enabled` must be true.
- `live_pilot_continuation_enabled` must be true.
- `live_pilot_continuation_proposal_id` must exactly match the active proposal ID.
- The proposal must have exactly one or two approved candidates.
- Expected post-apply count is derived as `expected_count + approved_count`.
- For the first continuation proposal, the expected count transition was `350 -> 352`.
- For the final one-item continuation proposal, the expected count transition is `354 -> 355`.
- Expected returned item ID count is derived from the approved candidate count.
- Each staged candidate must map through the intake manifest to a safe `B:\AI` source
  path, and source/staged/proposal SHA-256 values must match.
- Folder assignment remains disabled unless explicit resolved `folder_ids` are present
  and audited.

Continuation preflight must validate the exact dry-run audit for the active proposal and
current baseline before approval. The dry-run audit must expose and match:

- `proposal_id` equal to the active continuation proposal ID.
- `mode: DRY-RUN`.
- `approved_count` equal to the active continuation proposal's approved candidate count.
- `item_count_expected` and `item_count_actual` equal to the current expected baseline.
- `processed_count` equal to the approved candidate count.
- `processed_total` equal to the approved candidate count.
- `processed_summary` equal to `<approved_count>/<approved_count> items processed`.
- `aborted: false`.

If the audit is missing, malformed, for a different proposal, stale for the current
baseline, aborted, or missing any required schema field, live preflight must fail before
typed approval. This preserves the rule that stale or ambiguous dry-run evidence cannot
authorize a live write.

Continuation approval still requires the exact proposal-bound phrase:

```text
ENABLE LIVE IMPORT FOR <proposal_id>
```

Live Gate v2 non-goals:

- No production import mode.
- No broad small-batch import mode.
- No automatic config reset workflow.
- No folder-name-to-folder-ID inference.
- No destructive tools or automatic rollback.
- No direct `.library` access.
