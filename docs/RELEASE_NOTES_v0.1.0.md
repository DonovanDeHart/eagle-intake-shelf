# Eagle Intake Shelf v0.1.0

Initial public release of Eagle Intake Shelf.

## What It Is

Eagle Intake Shelf is a Windows tray utility for safer Eagle App intake. It provides a
floating drag-and-drop shelf that stages files, creates import proposals, validates dry
runs, and preserves audit evidence before any live import path is considered.

## Highlights

- PySide6 floating shelf with always-on-top behavior.
- System tray icon and global hotkey support.
- Drag-and-drop file and folder intake.
- Grid/list item views with image thumbnails.
- Collapsed stack mode for compact parking.
- Natural-language instruction hints mapped to controlled tags only.
- Saved shelves for resuming work later.
- Proposal-first runner bridge.
- Dry-run validation path.
- Live import gates and approval controls.
- Startup launcher and shortcut helpers.
- Focused test suite covering launchers, lifecycle, saved shelves, live gates, runner
  bridge behavior, settings, staging, and themes.

## Safety Model

- No direct Eagle `.library` access.
- No destructive Eagle operations.
- Additive-only design.
- Live import disabled by default.
- Count-invariant checks before apply.
- Item-level/audit-oriented verification.
- Local runtime state, logs, saved shelves, and staged binaries are git-ignored.

## Known Limitations

- Windows-focused.
- Requires Python and dependencies from `requirements.txt`.
- Expects a compatible Eagle Import Runner configured in `config/shelf_config.json`.
- No packaged installer yet.
- No screenshots or demo GIF in the repository yet.
- No project license has been selected yet.

## Verification

Local test suite:

```text
146 passed
```

## Repository

https://github.com/DonovanDeHart/eagle-intake-shelf

