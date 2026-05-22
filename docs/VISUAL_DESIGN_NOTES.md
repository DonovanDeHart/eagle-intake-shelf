# Visual Design Notes

Eagle Intake Shelf v1 uses the **Solid Modern** mockup as its default direction: a soft,
rounded, translucent shell with teal accent lines, a larger title/header area, an Eagle
glyph beside the product name, a glass drop zone, a readable file panel, and two bottom
actions styled as primary/secondary controls.

The optional skins keep the same layout and safety affordances:

- **Dark Fire Ice** uses orange as the primary accent and blue as the secondary accent.
- **Swirls Fantasy** uses purple as the primary accent and cyan as the secondary accent.

The redesign is presentation-only. It does not change Import Runner behavior, proposal
generation, dry-run validation, saved shelves, or the live-write gate.

## Manual screenshot checks

For each skin, launch the shelf and visually confirm:

- Header hierarchy: Eagle glyph reads as an accent mark, title remains primary, and the
  top-right controls fit on one row without crowding.
- Drop zone: faint inner ring/glow is visible but does not compete with the drop text.
- Panels: drop zone, item list, instruction box, and review/status views read as layered
  glass surfaces with soft borders.
- Buttons: **Create Proposal** reads as the primary glowing action; **Clear** remains a
  quiet secondary action; hover and pressed states are visible.
- Density: the default empty shelf has less unused vertical space while still preserving
  the existing drag/drop, instruction, saved-shelf, and dry-run review workflow.
