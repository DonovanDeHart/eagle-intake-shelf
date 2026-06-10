"""Application bootstrap: wires the window, tray, and global hotkey together."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from .config import ShelfConfig
from .main_window import MainWindow
from .tray import Tray
from .hotkey import GlobalHotkey
from .settings_dialog import SettingsDialog
from .shelves_dialog import ShelvesManagerDialog
from . import approval_preview, theme, saved_shelves
from .live_gate import LiveSessionState, parse_live_session_flag
from .single_instance import SingleInstanceGuard
from .log import get_logger

log = get_logger("app")
PREVIEW_PRODUCTION_APPROVAL_FLAG = "--preview-production-approval"


class _HotkeyBridge(QObject):
    """Marshals the hotkey's background-thread callback onto the Qt thread."""
    fired = Signal()


def run() -> int:
    if PREVIEW_PRODUCTION_APPROVAL_FLAG in sys.argv[1:]:
        return approval_preview.run_preview(sys.argv)
    live_requested, qt_argv = parse_live_session_flag(sys.argv)
    instance_guard = SingleInstanceGuard()
    if not instance_guard.acquire():
        if live_requested:
            log.info(
                "Another Eagle Intake Shelf instance is already running; --live-session was not applied."
            )
            return 0
        log.info("Another Eagle Intake Shelf instance is already running; exiting.")
        return 0

    app = QApplication(qt_argv)
    tray = None
    try:
        app.setApplicationName("Eagle Intake Shelf")
        app.setQuitOnLastWindowClosed(False)  # live in the tray

        config = ShelfConfig.load()
        live_session = LiveSessionState.from_config(config, live_requested)
        theme.apply_theme(app, config.theme)
        window = MainWindow(config, live_session=live_session)
        tray = Tray(parent=app)

        if not QSystemTrayIcon.isSystemTrayAvailable():
            log.warning("System tray not available; showing window directly.")
        tray.show()

        # Tray wiring
        tray.toggleRequested.connect(window.toggle_visibility)
        tray.showRequested.connect(lambda: (window.show(), window.raise_(), window.activateWindow()))
        tray.hideRequested.connect(window.hide)
        tray.openAuditRequested.connect(window.open_last_audit)
        tray.quitRequested.connect(app.quit)

        # Settings (from tray menu or the title-bar gear)
        def open_settings():
            dlg = SettingsDialog(config, parent=window)
            if dlg.exec():
                theme.apply_theme(app, config.theme)
                # Sync always-on-top with the pin control (its toggle handles the flags).
                window.set_always_on_top(bool(config.window.get("always_on_top", True)))
                window.apply_view_mode(config.default_view_mode)
                log.info("Settings applied (theme=%s, view=%s)",
                         config.theme, config.default_view_mode)

        tray.settingsRequested.connect(open_settings)
        window.settingsRequested.connect(open_settings)

        # Saved shelves (tray)
        def open_shelves_folder():
            import os
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            folder = saved_shelves.store_dir()
            os.makedirs(folder, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

        def manage_shelves():
            dlg = ShelvesManagerDialog(parent=window)
            if dlg.exec() and dlg.reopen_shelf_id:
                window.reopen_shelf(dlg.reopen_shelf_id)

        tray.reopenShelfRequested.connect(window.reopen_shelf)
        tray.openShelvesFolderRequested.connect(open_shelves_folder)
        tray.manageShelvesRequested.connect(manage_shelves)
        window.closedToTray.connect(
            lambda: tray.notify("Eagle Intake Shelf", "Still running in the tray.")
        )

        # Global hotkey (queued onto the UI thread)
        bridge = _HotkeyBridge()
        bridge.fired.connect(window.toggle_visibility, Qt.QueuedConnection)
        hk = GlobalHotkey(config.hotkey, bridge.fired.emit)
        hk.start()

        def cleanup():
            hk.stop()
            if tray is not None:
                tray.hide()
            instance_guard.release()

        app.aboutToQuit.connect(cleanup)

        window.show()
        window.raise_()
        window.activateWindow()

        log.info(
            "Eagle Intake Shelf started (live_writes_enabled=%s, live_session_requested=%s, live_session_active=%s)",
            config.live_writes_enabled,
            live_session.requested,
            live_session.active,
        )
        return app.exec()
    finally:
        if tray is not None:
            tray.hide()
        instance_guard.release()


if __name__ == "__main__":
    raise SystemExit(run())
