"""System tray icon and menu."""
from __future__ import annotations

from PySide6.QtCore import Signal, QObject
from PySide6.QtGui import QAction, QIcon, QPixmap, QColor, QPainter
from PySide6.QtWidgets import QSystemTrayIcon, QMenu

from . import saved_shelves


def _fallback_icon() -> QIcon:
    """A simple programmatic icon so the app needs no asset file in v1."""
    pix = QPixmap(32, 32)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setBrush(QColor("#4c8bf5"))
    p.setPen(QColor("#1f4fa3"))
    p.drawRoundedRect(3, 8, 26, 18, 4, 4)
    p.drawRect(3, 5, 12, 6)
    p.end()
    return QIcon(pix)


class Tray(QObject):
    toggleRequested = Signal()
    showRequested = Signal()
    hideRequested = Signal()
    openAuditRequested = Signal()
    settingsRequested = Signal()
    reopenShelfRequested = Signal(str)     # shelf_id
    openShelvesFolderRequested = Signal()
    manageShelvesRequested = Signal()
    quitRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._icon = QSystemTrayIcon(_fallback_icon(), parent)
        self._icon.setToolTip("Eagle Intake Shelf")

        menu = QMenu()
        self._act_show = QAction("Show", menu)
        self._act_hide = QAction("Hide", menu)
        self._act_settings = QAction("Settings…", menu)
        self._act_audit = QAction("Open last audit log", menu)
        self._act_quit = QAction("Quit", menu)
        self._act_show.triggered.connect(self.showRequested.emit)
        self._act_hide.triggered.connect(self.hideRequested.emit)
        self._act_settings.triggered.connect(self.settingsRequested.emit)
        self._act_audit.triggered.connect(self.openAuditRequested.emit)
        self._act_quit.triggered.connect(self.quitRequested.emit)
        menu.addAction(self._act_show)
        menu.addAction(self._act_hide)
        menu.addSeparator()

        # Saved Shelves submenu (rebuilt each time it is shown).
        self._shelves_menu = QMenu("Saved Shelves", menu)
        self._shelves_menu.aboutToShow.connect(self._rebuild_shelves_menu)
        menu.addMenu(self._shelves_menu)

        menu.addAction(self._act_settings)
        menu.addAction(self._act_audit)
        menu.addSeparator()
        menu.addAction(self._act_quit)
        self._icon.setContextMenu(menu)
        self._icon.activated.connect(self._on_activated)

    def _rebuild_shelves_menu(self) -> None:
        m = self._shelves_menu
        m.clear()
        rows = saved_shelves.list_index()
        if not rows:
            empty = m.addAction("(no saved shelves)")
            empty.setEnabled(False)
        else:
            for row in rows[:10]:  # recent
                label = f"{row['display_name']}  ·  {row['status']} ({row['item_count']})"
                act = m.addAction(label)
                act.triggered.connect(
                    lambda checked=False, sid=row["shelf_id"]:
                    self.reopenShelfRequested.emit(sid)
                )
        m.addSeparator()
        open_folder = m.addAction("Open saved shelves folder")
        open_folder.triggered.connect(self.openShelvesFolderRequested.emit)
        manage = m.addAction("Manage saved shelves…")
        manage.triggered.connect(self.manageShelvesRequested.emit)

    def show(self) -> None:
        self._icon.show()

    def hide(self) -> None:
        self._icon.hide()

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:  # left click
            self.toggleRequested.emit()

    def notify(self, title: str, message: str) -> None:
        self._icon.showMessage(title, message, _fallback_icon())
