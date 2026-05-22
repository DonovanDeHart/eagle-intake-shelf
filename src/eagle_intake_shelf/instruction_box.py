"""Optional natural-language instruction field."""
from __future__ import annotations

from PySide6.QtWidgets import QPlainTextEdit


class InstructionBox(QPlainTextEdit):
    """A small multi-line box for an optional import instruction."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("InstructionBox")
        self.setPlaceholderText(
            "Optional: e.g. \"selfies into Personal/Selfies, approved\""
        )
        self.setFixedHeight(76)

    def instruction(self) -> str:
        return self.toPlainText().strip()
