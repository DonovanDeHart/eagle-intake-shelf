# Saved Shelves — Design

> **Status: IMPLEMENTED (v1).** Saved shelves ship in `saved_shelves.py` with UI in
> `main_window.py`, tray support in `tray.py`, and management in `shelves_dialog.py`.
> Nothing here performs Eagle writes — it is purely local bookkeeping.
>
> **Storage note:** v1 uses the repo/app-local path
> `B:/AI/Tools/EagleIntakeShelf/data/shelves/<shelf_id>.json` (git-ignored), rather than
> the `Eagle_Inbox/_saved_shelves/` location originally sketched below. The per-shelf JSON
> record (not a separate index file) is the source of truth; `list_index()` scans the
> directory. The schema and lifecycle below are accurate.

## 1. Why

Today a shelf is ephemeral: drop files, create a proposal, validate, done. If you close
the shelf with items still on it, that working set is lost. Saved shelves let you park a
work-in-progress intake, reopen it later, and keep a light history of what was proposed/
validated — without re-dropping files or re-typing the instruction.

## 2. What a saved shelf preserves

```jsonc
{
  "shelf_id": "shelf_20260522T120601Z",      // stable id (timestamp-based)
  "display_name": "Selfies — June batch",     // user-editable; defaults from first file/folder
  "status": "draft",                          // draft|proposed|validated|imported|archived
  "instruction": "selfies into Personal/Selfies, approved",
  "items": [
    {
      "staged_path": "B:/AI/Staging/Eagle_Inbox/intake_.../files/a.jpg",  // if staged
      "source_path": "C:/Users/.../Pictures/a.jpg",                       // if known
      "name": "a.jpg",
      "size_bytes": 123456,
      "kind": "image"
    }
  ],
  "proposal_path": "B:/AI/Staging/Eagle_Metadata_Workbench/intake_....json", // if generated
  "created_at": "2026-05-22T12:06:01Z",
  "updated_at": "2026-05-22T12:09:44Z"
}
```

Notes:
- `staged_path` is present once files are copied into staging; before staging only
  `source_path` exists. Either may be null if the other is known.
- `proposal_path` is set after Create Proposal; `status` advances accordingly.
- All paths stay under `B:\AI\` (or original source roots for `source_path`). The
  `.library` guard still applies to anything the app reads.

## 3. Status lifecycle

```
draft ──Create Proposal──> proposed ──Validate Dry Run──> validated
  │                                                          │
  └───────────────── archive ◄──────────── (live import, gated) ──> imported
```

- **draft** — items on the shelf, no proposal yet.
- **proposed** — a proposal `.json/.md` exists.
- **validated** — a dry-run validation has been run against the proposal.
- **imported** — reserved for the future gated live-import path (NOT reachable in v1).
- **archived** — user parked it; hidden from the active list but retained.

## 4. Storage

```
B:/AI/Staging/Eagle_Inbox/_saved_shelves/
  index.json                 # [{shelf_id, display_name, status, updated_at}, ...]
  shelf_20260522T120601Z.json
  ...
```

- One JSON per shelf + a small `index.json` for fast tray listing.
- Staged binaries continue to live in their `intake_<ts>/files/` folders; saved shelves
  only reference them by path (never copy binaries into the repo; never commit them).
- A `module saved_shelves.py` will own load/save/list/delete with `assert_safe_path`
  guards, mirroring `staging.py` conventions.

## 5. Closing behavior

- Setting **Save shelf when closed with items** (already in Settings) governs this.
- On hide-to-tray / close with `len(items) > 0` and `save_when_closed=true`:
  - if the shelf has no `shelf_id`, mint one and write a `draft` (or current status);
  - otherwise update the existing record and `updated_at`.
- With `save_when_closed=false`, closing discards the working set (current behavior).

## 6. Tray integration

- A **"Saved shelves"** submenu lists non-archived shelves (display name + status),
  newest first, from `index.json`.
- Selecting one reopens the shelf: rebuilds the item view from `items[].staged_path`
  (falling back to `source_path`), restores the instruction, and restores `status`
  (re-opening a `validated` shelf jumps to its review/audit summary if the proposal
  still exists).
- A **"Manage saved shelves…"** entry (later) for rename/archive/delete.

## 7. Phased implementation plan (follow-up)

1. `saved_shelves.py` — dataclass + `save()/load()/list_index()/delete()` with path
   guards and tests (no UI).
2. Wire **save on close** behind `save_when_closed`; mint/update records.
3. Tray **Saved shelves** submenu → reopen flow (rebuild item view + instruction).
4. Rename/archive/delete management UI.
5. (Far future, separate approval) reflect `imported` status from a live import.

## 8. Out of scope / safety

- No Eagle writes anywhere in saved-shelves handling.
- `imported` status is defined but unreachable until the separately-approved live-import
  go-live.
- Binaries are referenced by path only and never committed to git.
