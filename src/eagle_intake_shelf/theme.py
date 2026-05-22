"""
Theme system for Eagle Intake Shelf.

Each theme is a palette dict turned into a single Qt stylesheet (QSS). Themes are tuned
to sit harmoniously on a purple/pink desktop wallpaper. "Midnight Plum" is the default
dark theme; "Graphite Glass" is a neutral dark; "Minimal Light" is the light option.

Apply a theme with `apply_theme(app_or_widget, name)`. The QSS targets stable object
names used across the UI: #Card, #TitleBar, #DropArea, plus the standard widgets.
"""
from __future__ import annotations

# Each theme defines a small token palette; _build_qss() expands it into QSS.
THEMES: dict[str, dict] = {
    "Midnight Plum": {
        "dark": True,
        "window": "transparent",
        "card": "#241a2e",
        "card_border": "#3b2c49",
        "panel": "#2e2239",
        "text": "#f1e9f5",
        "muted": "#b9a8c7",
        "accent": "#c879d6",
        "accent_hover": "#d98fe2",
        "accent_text": "#1b1322",
        "drop_border": "#5a4470",
        "drop_active": "#c879d6",
        "safe": "#7ed39a",
    },
    "Graphite Glass": {
        "dark": True,
        "window": "transparent",
        "card": "#22252b",
        "card_border": "#343943",
        "panel": "#2b2f37",
        "text": "#eef1f5",
        "muted": "#a7b0bd",
        "accent": "#9b8cff",
        "accent_hover": "#b1a4ff",
        "accent_text": "#16181d",
        "drop_border": "#48505d",
        "drop_active": "#9b8cff",
        "safe": "#7ed39a",
    },
    "Minimal Light": {
        "dark": False,
        "window": "transparent",
        "card": "#f7f5fb",
        "card_border": "#e2dcee",
        "panel": "#ffffff",
        "text": "#2a2433",
        "muted": "#6f6580",
        "accent": "#7c4dff",
        "accent_hover": "#9168ff",
        "accent_text": "#ffffff",
        "drop_border": "#c9bce6",
        "drop_active": "#7c4dff",
        "safe": "#2e7d32",
    },
}

DEFAULT_THEME = "Midnight Plum"


def theme_names() -> list[str]:
    return list(THEMES.keys())


def is_dark(name: str) -> bool:
    return THEMES.get(name, THEMES[DEFAULT_THEME])["dark"]


def palette(name: str) -> dict:
    return THEMES.get(name, THEMES[DEFAULT_THEME])


def qss_for(name: str) -> str:
    return _build_qss(palette(name))


def apply_theme(target, name: str) -> None:
    """Apply a theme stylesheet to a QApplication or QWidget."""
    target.setStyleSheet(qss_for(name))


def _build_qss(p: dict) -> str:
    return f"""
    QWidget {{
        color: {p['text']};
        font-family: "Segoe UI", "Inter", sans-serif;
        font-size: 13px;
    }}
    #Card {{
        background: {p['card']};
        border: 1px solid {p['card_border']};
        border-radius: 16px;
    }}
    #TitleBar {{
        background: transparent;
    }}
    #TitleLabel {{
        font-weight: 600;
        font-size: 14px;
        color: {p['text']};
    }}
    QLabel {{
        background: transparent;
    }}
    #MutedLabel, #SectionLabel {{
        color: {p['muted']};
    }}
    #SafetyLabel {{
        color: {p['safe']};
        font-weight: 600;
    }}
    #StatusBadge {{
        background: {p['panel']};
        color: {p['muted']};
        border: 1px solid {p['card_border']};
        border-radius: 8px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}
    #ShelfName {{
        font-weight: 600;
        color: {p['text']};
    }}
    QPushButton {{
        background: {p['panel']};
        color: {p['text']};
        border: 1px solid {p['card_border']};
        border-radius: 9px;
        padding: 7px 12px;
    }}
    QPushButton:hover {{
        border-color: {p['accent']};
    }}
    QPushButton:disabled {{
        color: {p['muted']};
        border-color: {p['card_border']};
    }}
    QPushButton#Primary {{
        background: {p['accent']};
        color: {p['accent_text']};
        border: none;
        font-weight: 600;
    }}
    QPushButton#Primary:hover {{
        background: {p['accent_hover']};
    }}
    QPushButton#Primary:disabled {{
        background: {p['panel']};
        color: {p['muted']};
    }}
    QPushButton#IconButton {{
        background: transparent;
        border: none;
        border-radius: 8px;
        padding: 4px 8px;
        font-size: 14px;
    }}
    QPushButton#IconButton:hover {{
        background: {p['panel']};
    }}
    QPushButton#IconButton:checked {{
        background: {p['accent']};
        color: {p['accent_text']};
    }}
    QPlainTextEdit, QLineEdit {{
        background: {p['panel']};
        border: 1px solid {p['card_border']};
        border-radius: 9px;
        padding: 6px;
        selection-background-color: {p['accent']};
    }}
    QPlainTextEdit:focus, QLineEdit:focus {{
        border-color: {p['accent']};
    }}
    #DropArea {{
        border: 2px dashed {p['drop_border']};
        border-radius: 14px;
        background: transparent;
    }}
    #DropArea[active="true"] {{
        border-color: {p['drop_active']};
        background: rgba(200, 121, 214, 0.08);
    }}
    QScrollArea {{ border: none; background: transparent; }}
    QListWidget {{
        background: {p['panel']};
        border: 1px solid {p['card_border']};
        border-radius: 10px;
        padding: 4px;
    }}
    QListWidget::item {{ border-radius: 8px; padding: 4px; }}
    QListWidget::item:selected {{
        background: {p['accent']};
        color: {p['accent_text']};
    }}
    QComboBox, QCheckBox {{ padding: 4px; }}
    QComboBox {{
        background: {p['panel']};
        border: 1px solid {p['card_border']};
        border-radius: 8px;
        padding: 5px 8px;
    }}
    """
