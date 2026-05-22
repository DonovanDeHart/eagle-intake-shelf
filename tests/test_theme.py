"""Theme system: all named themes build valid, non-empty QSS."""
from eagle_intake_shelf import theme


def _qt_app():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_required_themes_present():
    names = theme.theme_names()
    for required in ("Solid Modern", "Dark Fire Ice", "Swirls Fantasy"):
        assert required in names


def test_default_theme_is_dark():
    assert theme.is_dark(theme.DEFAULT_THEME) is True
    assert theme.DEFAULT_THEME == "Solid Modern"


def test_legacy_theme_names_resolve_to_supported_presets():
    assert theme.palette("Midnight Plum") == theme.palette("Swirls Fantasy")
    assert theme.palette("Graphite Glass") == theme.palette("Solid Modern")
    assert theme.palette("Minimal Light") == theme.palette("Solid Modern")


def test_qss_builds_for_every_theme():
    for name in theme.theme_names():
        qss = theme.qss_for(name)
        assert isinstance(qss, str) and len(qss) > 200
        assert "#Card" in qss
        assert "#DropArea" in qss
        assert "#AppIcon" in qss
        assert "#InstructionBox" in qss
        assert "#DropText" in qss
        assert "#DropRing" in qss
        assert "qradialgradient" in qss
        assert "QPushButton#Primary:pressed" in qss
        assert "border-radius" in qss


def test_unknown_theme_falls_back_to_default():
    # qss_for an unknown name should still produce the default theme's QSS.
    assert theme.qss_for("Nonexistent") == theme.qss_for(theme.DEFAULT_THEME)


def test_main_window_constructs_with_every_skin():
    import pytest
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.main_window import MainWindow

    for name in theme.theme_names():
        cfg = ShelfConfig(theme=name)
        window = MainWindow(cfg)
        theme.apply_theme(window, name)
        assert window._drop._label.wordWrap() is True
        assert window._drop._ring.objectName() == "DropRing"
        assert window._instruction.objectName() == "InstructionBox"
        assert window._pin.width() == 28
        window.hide()
        window.deleteLater()
