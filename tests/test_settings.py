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
    dlg._theme.setCurrentText("Dark Fire Ice")
    dlg._view.setCurrentText("list")
    dlg._close_empty.setChecked(True)
    dlg._dev_paths.setChecked(True)
    dlg.accept()

    assert cfg.theme == "Dark Fire Ice"
    assert cfg.default_view_mode == "list"
    assert cfg.close_when_empty is True
    assert cfg.show_developer_paths is True
    assert cfg.live_writes_enabled is False  # never enabled here
    assert cfg.live_pilot_enabled is False
    assert saved.get("live_writes_enabled") is False
    assert saved.get("live_pilot_enabled") is False
    assert saved.get("live_pilot_proposal_id") == ""


def test_live_pilot_defaults_are_disabled():
    from eagle_intake_shelf.config import DEFAULTS, ShelfConfig

    cfg = ShelfConfig()
    assert DEFAULTS["live_pilot_enabled"] is False
    assert DEFAULTS["live_pilot_proposal_id"] == ""
    assert cfg.live_pilot_enabled is False
    assert cfg.live_pilot_proposal_id == ""
    assert DEFAULTS["live_pilot_continuation_enabled"] is False
    assert DEFAULTS["live_pilot_continuation_proposal_id"] == ""
    assert cfg.live_pilot_continuation_enabled is False
    assert cfg.live_pilot_continuation_proposal_id == ""


def test_example_config_keeps_live_pilot_disabled():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "config" / "shelf_config.example.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["live_pilot_enabled"] is False
    assert raw["live_pilot_proposal_id"] == ""
    assert raw["live_pilot_continuation_enabled"] is False
    assert raw["live_pilot_continuation_proposal_id"] == ""


def test_live_checkbox_is_disabled_and_unchecked():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf import settings_dialog

    dlg = settings_dialog.SettingsDialog(ShelfConfig())
    assert dlg._live.isEnabled() is False
    assert dlg._live.isChecked() is False
