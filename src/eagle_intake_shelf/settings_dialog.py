"""Settings dialog: theme, behavior toggles, and a clearly-gated dry-run status."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QLabel,
    QVBoxLayout,
)

from .config import ShelfConfig
from . import theme, startup


class SettingsDialog(QDialog):
    """Edits a ShelfConfig in place on accept. Live import stays disabled + gated."""

    def __init__(self, config: ShelfConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Eagle Intake Shelf — Settings")
        self.setMinimumWidth(360)

        root = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        root.addLayout(form)

        # Theme
        self._theme = QComboBox()
        self._theme.addItems(theme.theme_names())
        if config.theme in theme.theme_names():
            self._theme.setCurrentText(config.theme)
        form.addRow("Theme", self._theme)

        # Default view mode
        self._view = QComboBox()
        self._view.addItems(["grid", "list"])
        self._view.setCurrentText(config.default_view_mode)
        form.addRow("Default view", self._view)

        # Toggles
        self._startup = QCheckBox("Run at startup")
        self._startup.setChecked(config.run_at_startup or startup.is_enabled())
        self._on_top = QCheckBox("Always on top")
        self._on_top.setChecked(bool(config.window.get("always_on_top", True)))
        self._close_empty = QCheckBox("Close shelf when empty")
        self._close_empty.setChecked(config.close_when_empty)
        self._save_closed = QCheckBox("Save shelf when closed with items")
        self._save_closed.setChecked(config.save_when_closed)
        self._dev_paths = QCheckBox("Show developer paths")
        self._dev_paths.setChecked(config.show_developer_paths)
        for cb in (self._startup, self._on_top, self._close_empty,
                   self._save_closed, self._dev_paths):
            root.addWidget(cb)

        # Divider
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        root.addWidget(line)

        # Dry-run / live mode status (read-only, gated)
        status = QLabel(
            "<b>Import mode:</b> Dry-run only — no Eagle writes.<br>"
            "<i>Live import is disabled in v1 and gated behind a separate approval.</i>"
        )
        status.setObjectName("SafetyLabel")
        status.setWordWrap(True)
        root.addWidget(status)

        self._live = QCheckBox("Enable live import (disabled)")
        self._live.setChecked(False)
        self._live.setEnabled(False)  # hard-gated in v1
        self._live.setToolTip("Live import is intentionally disabled in v1.")
        root.addWidget(self._live)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def accept(self) -> None:
        """Write changes into the config and persist. Never enables live writes."""
        self.config.theme = self._theme.currentText()
        self.config.default_view_mode = self._view.currentText()
        self.config.window["always_on_top"] = self._on_top.isChecked()
        self.config.close_when_empty = self._close_empty.isChecked()
        self.config.save_when_closed = self._save_closed.isChecked()
        self.config.show_developer_paths = self._dev_paths.isChecked()

        # Run-at-startup actually manages the Startup launcher.
        want_startup = self._startup.isChecked()
        if want_startup != startup.is_enabled():
            startup.set_enabled(want_startup)
        self.config.run_at_startup = want_startup

        # live_writes_enabled is never modified here — it stays whatever it was (false).
        self.config.save()
        super().accept()
