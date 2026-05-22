"""Theme system: all named themes build valid, non-empty QSS."""
from eagle_intake_shelf import theme


def test_required_themes_present():
    names = theme.theme_names()
    for required in ("Midnight Plum", "Graphite Glass", "Minimal Light"):
        assert required in names


def test_default_theme_is_dark():
    assert theme.is_dark(theme.DEFAULT_THEME) is True
    assert theme.DEFAULT_THEME == "Midnight Plum"


def test_minimal_light_is_light():
    assert theme.is_dark("Minimal Light") is False


def test_qss_builds_for_every_theme():
    for name in theme.theme_names():
        qss = theme.qss_for(name)
        assert isinstance(qss, str) and len(qss) > 200
        assert "#Card" in qss
        assert "border-radius" in qss


def test_unknown_theme_falls_back_to_default():
    # qss_for an unknown name should still produce the default theme's QSS.
    assert theme.qss_for("Nonexistent") == theme.qss_for(theme.DEFAULT_THEME)
