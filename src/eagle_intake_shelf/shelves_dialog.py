"""Manage saved shelves: reopen, rename, archive, delete (with confirmation)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QVBoxLayout,
)

from . import saved_shelves


class ShelvesManagerDialog(QDialog):
    """Local-only management of saved shelves. Performs no Eagle calls."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Manage saved shelves")
        self.setMinimumSize(420, 320)
        self.reopen_shelf_id: str | None = None

        root = QVBoxLayout(self)
        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(lambda _: self._reopen())
        root.addWidget(self._list, 1)

        row = QHBoxLayout()
        self._reopen_btn = QPushButton("Reopen")
        self._reopen_btn.clicked.connect(self._reopen)
        self._rename_btn = QPushButton("Rename")
        self._rename_btn.clicked.connect(self._rename)
        self._archive_btn = QPushButton("Archive")
        self._archive_btn.clicked.connect(self._archive)
        self._delete_btn = QPushButton("Delete")
        self._delete_btn.clicked.connect(self._delete)
        for b in (self._reopen_btn, self._rename_btn, self._archive_btn, self._delete_btn):
            row.addWidget(b)
        root.addLayout(row)

        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        root.addWidget(close)

        self._reload()

    def _reload(self) -> None:
        self._list.clear()
        for row in saved_shelves.list_index(include_archived=True):
            label = (f"{row['display_name']}  ·  {row['status']} "
                     f"({row['item_count']} items)  ·  {row['updated_at']}")
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, row["shelf_id"])
            self._list.addItem(it)

    def _selected_id(self) -> str | None:
        it = self._list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _reopen(self) -> None:
        sid = self._selected_id()
        if sid:
            self.reopen_shelf_id = sid
            self.accept()

    def _rename(self) -> None:
        sid = self._selected_id()
        if not sid:
            return
        shelf = saved_shelves.load(sid)
        if not shelf:
            return
        name, ok = QInputDialog.getText(self, "Rename shelf", "New name:",
                                        text=shelf.display_name)
        if ok and name.strip():
            shelf.display_name = name.strip()
            saved_shelves.save(shelf)
            self._reload()

    def _archive(self) -> None:
        sid = self._selected_id()
        if not sid:
            return
        if QMessageBox.question(self, "Archive shelf",
                                "Archive this shelf? It will be hidden from the recent "
                                "list but kept on disk.") == QMessageBox.Yes:
            saved_shelves.archive(sid)
            self._reload()

    def _delete(self) -> None:
        sid = self._selected_id()
        if not sid:
            return
        if QMessageBox.warning(
            self, "Delete shelf",
            "Permanently delete this saved shelf record? (Your original files and any "
            "staged copies are NOT touched.)",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) == QMessageBox.Yes:
            saved_shelves.delete(sid)
            self._reload()
