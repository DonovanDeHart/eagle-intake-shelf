# Real 3-PDF Pilot Result

Status: completed through supervised live pilot plus continuation recovery.

Date: 2026-05-28

## Final Outcome

- Final Eagle item count baseline: `355`
- All three real pilot PDFs imported.
- Required tags verified present on all imported PDFs:
  - `status:needs-review`
  - `project:none`
  - `format:pdf`
  - `type:pdf`
  - `source:manual`
- Folder assignment: not performed. Proposals carried folder text only; no resolved
  `folder_ids` were present and audited.
- Automatic cleanup: not attempted.
- Destructive tools: not used.
- UI automation: not used.
- Direct `B:\Eagle\*.library` access: not performed.

## Imported Items

| File | Eagle item ID | Result |
| --- | --- | --- |
| `37202415-Egyptian-Magic.pdf` | `MPM14BVTHR805` | imported, tags verified |
| `45500958-KEYS-TO-SUCCESS-WITH-THE-VIOLET-FLAME.pdf` | `MPM5E6YIEJ43C` | imported, tags verified |
| `45906351-Fragments-of-a-Faith-Forgotten.pdf` | `MPPD646D4ROFS` | imported, tags verified |

## Partial-Success Sequence

The pilot completed through three separate proposal-bound live attempts. The original
proposal was not retried after partial success.

1. Initial 3-PDF pilot
   - Proposal ID: `intake_20260526T023341Z`
   - Expected count transition: `349 -> 352`
   - Result: imported `1/3`
   - Imported item: `37202415-Egyptian-Magic.pdf -> MPM14BVTHR805`
   - Stop condition: post-import tag apply timed out after `item_add`.
   - Forensic result: tags were present by read-only item verification.

2. Two-PDF continuation
   - Proposal ID: `intake_20260526T030201Z`
   - Expected count transition: `350 -> 352`
   - Result: imported `1/2`
   - Imported item:
     `45500958-KEYS-TO-SUCCESS-WITH-THE-VIOLET-FLAME.pdf -> MPM5E6YIEJ43C`
   - Stop condition: post-import tag apply timed out after `item_add`.
   - Forensic result: tags were present by read-only item verification.

3. Final one-PDF continuation
   - Proposal ID: `intake_20260528T100123Z`
   - Proposal JSON:
     `B:\AI\Staging\Eagle_Metadata_Workbench\intake_20260528T100123Z.json`
   - Dry-run audit:
     `B:\AI\Staging\Eagle_Logs\intake_20260528T100123Z_audit_20260528.json`
   - Expected count transition: `354 -> 355`
   - Expected returned IDs: `1`
   - Result: imported `1/1`
   - Imported item:
     `45906351-Fragments-of-a-Faith-Forgotten.pdf -> MPPD646D4ROFS`
   - APPLY audit:
     `B:\AI\Staging\Eagle_Logs\intake_20260528T100123Z_apply_audit_20260528.json`

## Tag-Apply Timeout Recovery Patch

The initial pilot and first continuation exposed a controlled partial-success class:

- `item_add` succeeded and returned an Eagle item ID.
- Post-import `item_add_tags` timed out or returned an ambiguous timeout.
- Read-only `item_get` verification showed that the required tags were already present.
- The runner previously treated the timeout as fatal and stopped before continuing.

The recovery patch keeps the stop-on-true-failure behavior but handles ambiguous tag
timeouts safely:

1. Preserve the returned item ID from `item_add`.
2. On tag-apply timeout, perform read-only item verification by explicit item ID.
3. Compare the item tags against the required proposal tags.
4. If all required tags are present, record the timeout as recovered by read-only
   verification and continue.
5. If any required tag is missing, abort as before, preserve returned IDs, write the
   APPLY audit, and do not retry `item_add` or perform cleanup.

## Live Gate Behavior

Current live gate modes remain exact-scope:

- `smoke`: exactly one approved candidate; smoke provenance rules apply.
- `pilot`: exactly three approved candidates; proposal-bound pilot config required.
- `pilot_continuation`: exactly one or two approved candidates; proposal-bound
  continuation config required.

Pilot continuation requires exact dry-run audit proof for the active proposal:

- same `proposal_id`
- `mode == "DRY-RUN"`
- same approved count
- same `item_count_expected`
- same `item_count_actual`
- matching `processed_count`
- matching `processed_total`
- matching `processed_summary`
- `aborted == false`

Expected after count and expected returned ID count are derived from the current
baseline and approved count, not hardcoded.

## Final Audit State

- Final successful APPLY audit:
  `B:\AI\Staging\Eagle_Logs\intake_20260528T100123Z_apply_audit_20260528.json`
- Final baseline refresh audit:
  `B:\AI\Staging\Eagle_Logs\expected_count_refresh_20260528T104819Z.json`
- Final config baseline: `expected_count=355`
- Final live flags:
  - `live_writes_enabled=false`
  - `live_pilot_enabled=false`
  - `live_pilot_proposal_id=""`
  - `live_pilot_continuation_enabled=false`
  - `live_pilot_continuation_proposal_id=""`

## Operational Notes

- The NAS-origin proposal was rejected correctly by Live Gate v2 because live pilot
  provenance requires source paths under `B:\AI`.
- Clean AI-rooted proposals were created under `B:\AI\Staging\Eagle_Test_Batches`.
- Continuation proposals contained only remaining files after each partial success.
- No original partially successful proposal was retried unchanged.
- The final UI completion messaging bug was fixed after the successful import so live
  APPLY results no longer display dry-run/no-write wording.
