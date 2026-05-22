"""Theme system: all named themes build valid, non-empty QSS."""
from eagle_intake_shelf import theme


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
        assert "border-radius" in qss


def test_unknown_theme_falls_back_to_default():
    # qss_for an unknown name should still produce the default theme's QSS.
    assert theme.qss_for("Nonexistent") == theme.qss_for(theme.DEFAULT_THEME)
