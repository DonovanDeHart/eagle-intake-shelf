"""
Natural-language instruction -> controlled taxonomy *hints*.

This is deliberately conservative. It NEVER invents tag values: it only emits values
that exist in the controlled vocabulary (mirrored from EagleImportRunner/config.py
CONTROLLED_TAGS). Unrecognized words are ignored. The output is advisory — the runner's
`map_taxonomy` remains the authority during proposal generation.

v1 uses simple keyword/phrase matching, not an LLM (deferred per SPEC §7).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Mirror of EagleImportRunner/config.py CONTROLLED_TAGS (kept in sync intentionally).
CONTROLLED_TAGS = {
    "project": ["dentalpoc", "ktc", "gfl", "youtube", "kindle-the-calm", "none"],
    "source": ["manual", "ai-generated", "comfyui", "screenshot", "camera",
               "web", "scan", "synthetic"],
    "status": ["needs-review", "approved", "rejected", "archive"],
    "style": ["photoreal", "illustration", "3d", "lineart", "minimal",
              "vintage", "dark"],
}

# A few friendly aliases -> controlled value. Only maps to known values.
_ALIASES = {
    "selfie": ("source", "camera"),
    "selfies": ("source", "camera"),
    "photo": ("source", "camera"),
    "photos": ("source", "camera"),
    "screenshot": ("source", "screenshot"),
    "screenshots": ("source", "screenshot"),
    "ai": ("source", "ai-generated"),
    "ai-generated": ("source", "ai-generated"),
    "approve": ("status", "approved"),
    "approved": ("status", "approved"),
    "reference": ("style", None),  # informational only; no controlled style value
}

# Folder phrase hints: "into <Folder/Subfolder>" or "in <Folder>".
_FOLDER_RE = re.compile(r"\b(?:into|in|to)\s+([A-Za-z][\w ]*\/[\w ]+)", re.IGNORECASE)


@dataclass
class InstructionHints:
    tags: list[str] = field(default_factory=list)
    folder: str | None = None
    raw: str = ""
    ignored_terms: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"tags": self.tags, "folder": self.folder, "raw": self.raw,
                "ignored_terms": self.ignored_terms}


def parse_instruction(text: str) -> InstructionHints:
    """Parse free text into controlled hints. Empty/None -> empty hints."""
    hints = InstructionHints(raw=text or "")
    if not text:
        return hints

    lowered = text.lower()
    tags: list[str] = []

    # 1. Direct prefix:value tokens (e.g. "status:approved") if controlled.
    for token in re.findall(r"\b([a-z]+):([a-z0-9\-]+)\b", lowered):
        prefix, value = token
        if prefix in CONTROLLED_TAGS and value in CONTROLLED_TAGS[prefix]:
            _add(tags, f"{prefix}:{value}")

    # 2. Bare controlled values (e.g. "illustration", "gfl").
    words = re.findall(r"[a-z0-9\-]+", lowered)
    for w in words:
        matched = False
        for prefix, values in CONTROLLED_TAGS.items():
            if w in values:
                _add(tags, f"{prefix}:{w}")
                matched = True
        # 3. Aliases.
        if not matched and w in _ALIASES:
            prefix, value = _ALIASES[w]
            if value is not None:
                _add(tags, f"{prefix}:{value}")
                matched = True

    # 4. Folder hint.
    m = _FOLDER_RE.search(text)
    if m:
        hints.folder = m.group(1).strip()

    hints.tags = tags
    return hints


def _add(tags: list[str], tag: str) -> None:
    if tag not in tags:
        tags.append(tag)
