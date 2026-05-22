"""Settings dialog writes config and never enables live import."""
import pytest


def _qt_app():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_settings_accept_persists_and_keeps_live_disabled(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf import settings_dialog, startup

    # Don't actually touch the real Startup folder during tests.
    monkeypatch.setattr(startup, "is_enabled", lambda: False)
    monkeypatch.setattr(startup, "set_enabled", lambda enabled: True)

    saved = {}
    cfg = ShelfConfig()
    monkeypatch.setattr(cfg, "save", lambda: saved.update(cfg.to_dict()))

    dlg = settings_dialog.SettingsDialog(cfg)
    dlg._theme.setCurrentText("Minimal Light")
    dlg._view.setCurrentText("list")
    dlg._close_empty.setChecked(True)
    dlg._dev_paths.setChecked(True)
    dlg.accept()

    assert cfg.theme == "Minimal Light"
    assert cfg.default_view_mode == "list"
    assert cfg.close_when_empty is True
    assert cfg.show_developer_paths is True
    assert cfg.live_writes_enabled is False  # never enabled here
    assert saved.get("live_writes_enabled") is False


def test_live_checkbox_is_disabled_and_unchecked():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf import settings_dialog

    dlg = settings_dialog.SettingsDialog(ShelfConfig())
    assert dlg._live.isEnabled() is False
    assert dlg._live.isChecked() is False
