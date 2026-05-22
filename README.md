# Eagle Intake Shelf v1

A small, always-on-top Windows floating shelf that makes importing files into your Eagle
library friction-free. Drop files or folders onto the shelf, optionally type a short
instruction, click **Create Proposal**, review a plain-language summary, then click
**Approve & Import**.

The Shelf is a thin UI over the existing, safety-hardened
[Eagle Import Runner](../EagleImportRunner/README.md). It hides every piece of the old
pipeline — staging folders, SHA-256 hashing, duplicate detection, JSON proposals,
taxonomy validation, count-invariant checks, and audit logs — behind five clicks.

> **Safety first.** This app never touches your Eagle `.library` internals, only ever
> *adds* metadata (never removes), and in v1 the **Approve & Import button runs in
> dry-run mode only**. No real items are written to Eagle until live writes are enabled
> in a separate, explicitly approved step. See [Safety](#safety).

---

## The 6-step flow

1. **Open the shelf** — it floats on top of your other windows. Toggle it any time with
   the global hotkey (default `Ctrl+Alt+E`) or the tray icon.
2. **Drop files or folders** onto the drop zone. A badge shows how many files were
   collected.
3. **(Optional) Type an instruction** — e.g. *"selfies into Personal/Selfies, approved"*.
   This is a hint; the app still maps everything to the controlled taxonomy.
4. **Click Create Proposal.** The app safely copies your files into staging and runs the
   Import Runner in proposal mode.
5. **Review the summary** — how many files will be imported, how many were skipped as
   duplicates, what tags and folders they'll get, anything unsupported.
6. **Click Approve & Import.** In v1 this runs a dry-run and shows you exactly what
   *would* happen, plus an audit summary. (Live importing is enabled separately.)

---

## First-run setup

Requirements: Windows 10/11, Python 3.10+, and the Eagle app running with its Web API
enabled (ports 41595 / 41596).

```powershell
cd B:\AI\Tools\EagleIntakeShelf
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# copy and edit the config
copy config\shelf_config.example.json config\shelf_config.json

# launch
.\scripts\run_shelf.ps1
```

The shelf starts in the system tray. Left-click the tray icon (or press the hotkey) to
show/hide it. The **×** on the shelf hides it to the tray; use **Quit** in the tray menu
to exit fully.

### Autostart (optional)

Put a shortcut to `pythonw.exe -m eagle_intake_shelf` (with the repo `src\` on
`PYTHONPATH`) in your Windows Startup folder. See [packaging/](packaging/) for notes.

---

## Examples

### 1. Importing a folder of selfies
Drag your `Selfies 2026\` folder onto the shelf. Type:
`selfies into Personal/Selfies, approved`. Click **Create Proposal**. The summary shows
the images mapped to `type:image`, `source:camera`/`source:manual`, and the
`Personal/Selfies` folder suggestion with `status:approved`. Review and approve.

### 2. Importing mixed screenshots / references
Drop a folder containing screenshots and reference images. The app auto-detects
`screenshot` in filenames and tags those `source:screenshot` → `Research/Screenshots`,
while the rest map to `Creative/Creative References`. No instruction needed; add one to
override.

### 3. Importing audio / video source files
Drop `.mp3` and `.mp4` files. They import natively as `type:audio` / `type:video` and are
suggested for `Audio/Source Audio` and `Video/Source Clips`. Other formats not on the
supported list are listed under "Unsupported" and skipped.

### 4. Handling duplicate files
If you drop a file already in the library (same name) or two byte-identical copies, they
appear under **Skipped (duplicates)** in the review summary and are never imported twice.
Eagle's own silent de-duplication is also caught by the count invariant.

### 5. Adding a natural-language instruction before proposal generation
Before clicking Create Proposal, type something like
`reference art for the GFL project, illustration style`. The app extracts only
*controlled* hints (`project:gfl`, `style:illustration`) — it never invents new tag
values. Unrecognized words are ignored and the files default to `status:needs-review`.

---

## Safety

- **Never touches `.library` internals.** Every path is checked by the Import Runner's
  path guard; anything under `B:\Eagle\*.library\` is rejected.
- **Additive only.** The app can only add items, tags, and folder assignments. It cannot
  delete, untag, move out of folders, or overwrite metadata.
- **Proposal before apply.** You always see a summary before anything is imported.
- **Live writes are gated.** In v1, Approve & Import runs dry-run only. Enabling real
  imports is a separate, explicitly approved change.
- **Baseline check.** Before any apply, the app verifies the live item count matches the
  expected baseline; a mismatch blocks the import.

---

## How it fits together

```
You ──drop──> Intake Shelf (PySide6 UI)
                  │ safe copy
                  ▼
        B:\AI\Staging\Eagle_Inbox\intake_<timestamp>\
                  │ runner_bridge
                  ▼
        Eagle Import Runner  (proposal → apply → audit)
                  │ official Web API / MCP only
                  ▼
              Eagle library
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for details and [SPEC.md](SPEC.md) for the full
product spec.
