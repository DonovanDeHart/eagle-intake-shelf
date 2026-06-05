# Eagle Intake Shelf Announcement Kit

## Short Post

I released Eagle Intake Shelf, a small Windows tray app for Eagle App users who want a
safer drag-and-drop intake workflow.

Instead of dropping files directly into a library and hoping the metadata is right, the
Shelf stages files, creates an import proposal, checks duplicates, validates controlled
tags, preserves count invariants, and keeps audit logs. It is dry-run first and never
touches Eagle `.library` internals.

Repo: https://github.com/DonovanDeHart/eagle-intake-shelf

I built it for my own Eagle automation workflow, but I think other designers, AI image
workers, researchers, YouTube asset collectors, and digital asset hoarders may find it
useful. The current release is Windows/Python/PySide6 and still expects a compatible
import runner, so contributors are welcome.

## Longer Post

I have been building a safer intake workflow for Eagle App and published the first public
version: Eagle Intake Shelf.

It is a small always-on-top Windows shelf. You drag files or folders onto it, optionally
type a short instruction, create a proposal, and validate the result before anything is
allowed near the real Eagle library.

The main idea is safety:

- no direct `.library` access
- dry-run first
- additive-only metadata behavior
- duplicate detection
- controlled tags
- count-invariant checks
- audit logs
- saved shelves for parking working sets

It is not trying to replace Eagle. It is an intake layer for people who collect lots of
screenshots, AI images, thumbnails, channel graphics, PDFs, references, and media assets
and want a more deliberate import workflow.

Repo: https://github.com/DonovanDeHart/eagle-intake-shelf

The current release is public and usable for Windows/Python users, but it is still early.
It needs contributors for packaging, screenshots/demo videos, path generalization, and a
cleaner standalone runner setup.

## Suggested Communities

- Eagle App forum or Discord, if available.
- GitHub topic pages through repository topics.
- Reddit communities around digital asset management, AI art workflows, Windows
  automation, and productivity tools.
- Hacker News Show HN once screenshots and a demo GIF are ready.
- Indie Hackers or personal dev communities for a build-in-public post.

## Suggested Screenshots

- Shelf idle state.
- Dragged files in grid view.
- Collapsed stack view.
- Proposal review screen.
- Settings dialog showing dry-run/live safety.
- Saved shelves manager.

## Suggested Demo Script

1. Start the Shelf from `scripts\run_shelf.cmd`.
2. Drop a small folder of sample images.
3. Type: `reference images for a project, needs review`.
4. Click Create Proposal.
5. Show the proposal summary.
6. Validate dry run.
7. Open the audit log.

