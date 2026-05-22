# Eagle Intake Shelf v1 — Implementation Plan

This is the in-repo implementation plan. The product repo is the center of gravity; no
planning artifacts are written to `B:\AI\Staging\Eagle_Metadata_Workbench\`.

## Phases

| Phase | Scope | Commit |
|---|---|---|
| 1 | Scaffold repo + 4 canonical docs + requirements + config example + .gitignore | `Scaffold Eagle Intake Shelf v1 (repo + docs)` |
| 2 | Floating always-on-top frameless window, drag-move, close-to-tray, position persistence | `Implement floating window + tray` |
| 3 | Tray icon menu + global show/hide hotkey (pywin32 fallback) | (with phase 2) |
| 4 | File + folder drag/drop, path-guard rejection, candidate list, count badge, instruction box | `Implement drop intake + staging` |
| 5 | `staging.py` safe copy + manifest; `runner_bridge` proposal call (dry-run); parse JSON | `Wire Import Runner bridge (dry-run)` |
| 6 | Review screen: approved/deferred/unsupported summary, open proposal `.md` | `Add review + gated import flow` |
| 7 | Approve & Import gated to `apply_proposal(apply=False)` + audit display | (with phase 6) |
| 8 | pytest unit tests + manual end-to-end dry-run verification | `Add tests` |

## Runner integration (verified)

- `generate_proposal(staging_folder, output_prefix, stage_name="import",
  expected_count=None, dry_run=True) -> dict` — `proposal_generator.py`
- `apply_proposal(proposal_path, expected_count, apply=False, chunk_size=CHUNK_SIZE) ->
  ApplyResult` — `apply_runner.py`
- `verify_item_count(client, expected_count) -> BaselineCheckResult` — `baseline_checker.py`

Direct in-process import via `runner_bridge.py` (only place that touches `sys.path`).
Subprocess-shim fallback documented in [ARCHITECTURE.md](ARCHITECTURE.md) if needed.

## Gating

Approve & Import always passes `apply=False` in v1. The single line that would flip it to
`apply=True` is isolated and commented; enabling it is a separate approval where the exact
`item_add` / `item_add_tags` / `item_add_to_folders` payloads are shown first.

## Verification

- **Unit (pytest):** staging copy + manifest; path guard rejects a fake
  `B:\Eagle\x.library\...` path; instruction parser only emits controlled tags; bridge
  parses a known proposal JSON fixture.
- **Manual end-to-end (dry-run, no Eagle writes):** launch `run_shelf.ps1`; drop a
  disposable folder from `Eagle_Test_Batches\`; type an instruction; Create Proposal;
  confirm proposal `.json`/`.md` exist and the summary matches; Approve & Import (dry-run);
  confirm audit panel shows dry-run and **no item_count change**.
- Confirm nothing under `B:\Eagle\*.library\` is read or written.

## Git rules

- Commit: code, the four docs, configs, tests, `.gitignore`.
- Never commit: staged binaries (`intake_*`), candidate assets, `__pycache__`, app logs,
  anything under `B:\Eagle\`.

## Open items / blockers

- **Live-write go-live:** separate approval session required.
- **Folder-ID mapping:** runner currently applies tags on apply; folder assignment by
  name needs folder-ID resolution. v1 proposals carry folder *suggestions*; wiring actual
  folder assignment is a small bridge addition deferred to go-live.
- **Hotkey:** `keyboard` may require admin on some setups; pywin32 fallback planned.
