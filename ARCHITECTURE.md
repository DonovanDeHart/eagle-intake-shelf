# Eagle Intake Shelf v1 — Architecture

## 1. Principle: the UI is a dumb coordinator

The Shelf makes **zero** direct modifications to Eagle. It only:
1. collects dropped paths,
2. copies them into a staging folder,
3. invokes the existing **Eagle Import Runner**,
4. presents the runner's proposal and (gated) apply results.

Every interaction with Eagle happens *inside* the runner, through the official Web API
(port 41595) and MCP proxy (port 41596). The runner already enforces additive-only
writes, the count invariant, and the `.library` path guard.

## 2. Components

```
src/eagle_intake_shelf/
  app.py              QApplication bootstrap; owns tray, hotkey, window lifecycle
  main_window.py      Floating frameless always-on-top shelf; state machine
  drop_area.py        QWidget accepting file/folder drag-drop; emits candidate paths
  instruction_box.py  Optional NL instruction field
  review_view.py      Proposal summary screen
  runner_bridge.py    THE ONLY module that imports EagleImportRunner
  instruction_parser.py  NL text -> controlled tag/folder hints (never invents values)
  staging.py          Safe copy into Eagle_Inbox\intake_<ts>\ + manifest
  tray.py             QSystemTrayIcon wrapper
  hotkey.py           Global hotkey (keyboard lib, pywin32 fallback)
  paths.py            Path guard (re-exports the runner's assert_safe_path)
  config.py           Load shelf_config.json (window/hotkey/inbox/expected_count)
  log.py              Local app log (distinct from Eagle audit logs)
```

## 3. UI state machine (main_window.py)

```
IDLE ──drop──> COLLECTED ──Create Proposal──> PROPOSING (busy)
                                                   │
                                                   ▼
                                              REVIEW ──Approve & Import──> APPLYING (busy)
                                                   │                            │
                                                 Back                           ▼
                                                   ▼                          DONE (audit)
                                                IDLE
ERROR can be entered from any busy state; "Back"/"Dismiss" returns to the prior state.
```

## 4. Runner integration (runner_bridge.py)

Verified against the actual runner source (not assumed):

| Runner function | Module | Signature |
|---|---|---|
| `generate_proposal` | `proposal_generator.py` | `(staging_folder, output_prefix, stage_name="import", expected_count=None, dry_run=True) -> dict` |
| `apply_proposal` | `apply_runner.py` | `(proposal_path, expected_count, apply=False, chunk_size=CHUNK_SIZE) -> ApplyResult` |
| `verify_item_count` | `baseline_checker.py` | `(client, expected_count) -> BaselineCheckResult` |

These are stable, importable callables, so the bridge uses **direct in-process import**.
Because the runner uses bare top-level imports (`from config import ...`,
`from eagle_client import ...`) — and `config` is a collision-prone module name —
`runner_bridge.py` is the **only** place that mutates `sys.path`:

```python
RUNNER_DIR = r"B:\AI\Tools\EagleImportRunner"
# inserted at sys.path[0] inside a guarded import helper, imports done lazily
```

All runner calls run on a Qt worker thread (`QThread`/`QRunnable`) so the UI stays
responsive; results are delivered back via signals.

**Fallback (documented, not used unless needed):** if in-process import proves unstable
inside the running Qt app (namespace clash, working-directory assumptions), the bridge
switches to a thin subprocess shim — a tiny script that imports the same runner functions
and prints structured JSON to stdout. This adds an adapter only; it does **not** rewrite
EagleImportRunner.

## 5. Data flow

```
dropped paths
   → drop_area validates (path guard) → candidate list
   → staging.copy_candidates() → Eagle_Inbox\intake_<ts>\ + intake_manifest.json
                                                            + intake_instruction.txt
   → instruction_parser.parse(text) → hints (controlled tags/folder)
   → runner_bridge.create_proposal(staging_folder, output_prefix, hints)
        → generate_proposal(...) writes proposal .json/.md to the workbench
        → returns proposal dict
   → review_view renders proposal["scan_summary"], approved/deferred/unsupported
   → runner_bridge.apply(proposal_path, expected_count, apply=False)   # dry-run in v1
        → apply_proposal(...) returns ApplyResult (+ audit log in Eagle_Logs)
   → main_window shows audit summary
```

## 6. Where outputs live

- Staged candidates: `B:\AI\Staging\Eagle_Inbox\intake_<ts>\` (binaries; git-ignored).
- Proposal `.json` / `.md`: written by the runner to its workbench dir (runner's choice;
  the Shelf only reads them back).
- Audit log JSON: `B:\AI\Staging\Eagle_Logs\` (written by the runner).
- App log: `Tools\EagleIntakeShelf\logs\shelf.log` (git-ignored).

## 7. Threading & errors

- Runner calls never block the UI thread.
- Any runner exception, an unreachable Eagle API, an empty drop, or an unsupported-only
  batch is caught and rendered in an inline error panel. Aborts surface the runner's
  `abort_reason`. Partial writes are never hidden.

## 8. Safety boundaries (inherited + enforced)

- `paths.assert_safe_path` rejects any `.library` path before copy or proposal.
- Only the runner's allowed read/write tools are reachable; destructive tools are never
  invoked.
- Apply is dry-run by default; the live-write switch is a separate, approved change.
