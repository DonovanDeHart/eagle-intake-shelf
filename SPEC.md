# Eagle Intake Shelf v1 — Product Spec

## 1. Purpose

Provide a friction-free, Dropshelf-inspired floating intake UI for importing assets into
the Eagle Canon Library. The user should never have to manually create staging folders,
run CLI commands, manage JSON proposals, compute hashes, or read audit logs. All of that
machinery already exists and is verified in the **Eagle Import Runner**
(`B:\AI\Tools\EagleImportRunner\`); the Shelf is a thin coordinator over it.

This is a **product**, not another import "stage." There are no stage files, no
proposal-cycle documents in the metadata workbench, and no session-handoff artifacts.

## 2. User-facing flow

1. Floating, always-on-top shelf (toggle via tray icon or global hotkey).
2. Drag & drop files or folders.
3. Optional natural-language instruction.
4. **Create Proposal** → review.
5. Review a high-level summary.
6. **Approve & Import** → success/audit report.

## 3. Stack

Python 3.10+ with **PySide6 (Qt6)**. Chosen because the backend runner is already Python,
so the runner is called in-process (no cross-language IPC); Qt provides native drag/drop,
system tray, always-on-top, and frameless windows out of the box.

| Stack | Runner integration | Footprint | v1 effort |
|---|---|---|---|
| **PySide6** (chosen) | in-process import | small | lowest |
| WinUI 3 (C#) | C#↔Python bridge | small | high |
| Electron | child_process → python | large | medium |
| Tauri | Rust sidecar → python | tiny | medium-high |

## 4. Functional requirements

### 4.1 Window
- Frameless, `Qt.WindowStaysOnTopHint | Qt.Tool` (no taskbar button).
- Custom drag handle to move; remembers last position in config.
- Close button hides to tray (does not exit).

### 4.2 Tray
- `QSystemTrayIcon` with menu: Show, Hide, Open last audit log, Quit.
- Left-click toggles the shelf.

### 4.3 Global hotkey
- Configurable; default `Ctrl+Alt+E`. Toggles show/hide and focuses the shelf.
- Implemented via the `keyboard` library, with a pywin32 `RegisterHotKey` fallback. If
  neither is available, the app still works via the tray (hotkey is best-effort).

### 4.4 Drop intake
- Accept `text/uri-list` drops.
- Files: each becomes a candidate.
- Folders: walked one level deep (configurable); each contained file becomes a candidate;
  the folder name is retained as an instruction hint.
- Any path under `*.library` is rejected immediately (path guard).
- A badge shows the collected file count.

### 4.5 Instruction box
- Optional free text. Empty → defaults only.
- Parsed into *hints* only (controlled vocabulary). Never authoritative, never invents
  tag values. Taxonomy mapping always runs through the runner.

### 4.6 Staging
- On Create Proposal, copy (never move) candidates into
  `B:\AI\Staging\Eagle_Inbox\intake_<UTC-timestamp>\`.
- Write `intake_manifest.json` (source, size, dest) and `intake_instruction.txt`.
- Path-guard every source and destination.

### 4.7 Proposal generation
- Call the runner's `generate_proposal(staging_folder, output_prefix, dry_run=...)`.
- Parse the resulting proposal JSON.

### 4.8 Review screen
- Show counts: approved / deferred (duplicates) / unsupported; per-type counts; target
  folders; tag set; expandable file list; button to open the proposal `.md`.

### 4.9 Approve & Import (gated)
- Calls the runner's `apply_proposal(proposal_path, expected_count, apply=False)`.
- **v1: dry-run only.** Live writes are disabled until separately approved.

### 4.10 Audit display
- After apply, show item-count delta, imported count, skipped duplicates, errors; button
  to open the audit JSON in `Eagle_Logs\`.

## 5. Non-functional requirements
- No file outside `B:\AI\` is written (except eventual official Eagle API/MCP writes once
  enabled).
- Long operations run off the UI thread; the window stays responsive.
- Errors are surfaced inline, never silent.

## 6. Safety guardrails
- Path guard on every path (reuses the runner's `assert_safe_path`).
- Additive-only; destructive runner tools are never called.
- Proposal→apply order cannot be bypassed from the UI.
- Baseline `expected_count` verified before apply.
- Live writes gated behind a separate approval that shows exact API/MCP calls first.

## 7. Explicitly deferred from v1
PyInstaller one-file build; true LLM instruction parsing; multi-library support; in-app
proposal editing; new-folder-creation UI; live Eagle writes (until gated approval);
folder recursion deeper than one level; theming.

## 8. Attestation
No Eagle writes were performed during planning or v1 implementation. Live writes remain
disabled by default.
