"""
Theme system for Eagle Intake Shelf.

Each theme is a palette dict turned into a single Qt stylesheet (QSS). Themes are based
on the v1 visual-redesign mockups: a premium translucent shelf with soft rounded panels.
"Solid Modern" is the default direction; the other presets keep the same structure with
more expressive accent palettes.

Apply a theme with `apply_theme(app_or_widget, name)`. The QSS targets stable object
names used across the UI: #Card, #TitleBar, #DropArea, plus the standard widgets.
"""
from __future__ import annotations

# Each theme defines a small token palette; _build_qss() expands it into QSS.
THEMES: dict[str, dict] = {
    "Solid Modern": {
        "dark": True,
        "window": "transparent",
        "card": "rgba(16, 28, 38, 0.92)",
        "card_border": "#5fe1dd",
        "panel": "rgba(32, 64, 70, 0.42)",
        "panel_strong": "rgba(45, 84, 90, 0.54)",
        "button": "rgba(13, 34, 39, 0.66)",
        "text": "#f4fbfb",
        "muted": "#b7d5d4",
        "accent": "#5ff0e6",
        "accent_hover": "#7ffbf4",
        "accent_text": "#062225",
        "secondary": "#ef9b45",
        "drop_border": "#65deda",
        "drop_active": "#7ffbf4",
        "safe": "#87e8b1",
    },
    "Dark Fire Ice": {
        "dark": True,
        "window": "transparent",
        "card": "rgba(17, 23, 31, 0.94)",
        "card_border": "#f08a32",
        "panel": "rgba(54, 42, 32, 0.50)",
        "panel_strong": "rgba(76, 50, 28, 0.58)",
        "button": "rgba(20, 28, 34, 0.70)",
        "text": "#fff8ef",
        "muted": "#d9c6b1",
        "accent": "#ff9b35",
        "accent_hover": "#ffb65e",
        "accent_text": "#241003",
        "secondary": "#48c9ff",
        "drop_border": "#db7a2d",
        "drop_active": "#4fd5ff",
        "safe": "#7ed39a",
    },
    "Swirls Fantasy": {
        "dark": True,
        "window": "transparent",
        "card": "rgba(28, 22, 48, 0.93)",
        "card_border": "#d774ee",
        "panel": "rgba(62, 43, 91, 0.48)",
        "panel_strong": "rgba(82, 50, 116, 0.58)",
        "button": "rgba(36, 28, 58, 0.70)",
        "text": "#fff7ff",
        "muted": "#dcc2ec",
        "accent": "#f07bf4",
        "accent_hover": "#ff9dff",
        "accent_text": "#27112f",
        "secondary": "#5cc8ff",
        "drop_border": "#d06be8",
        "drop_active": "#ff9dff",
        "safe": "#88e7b1",
    },
}

THEME_ALIASES = {
    "Midnight Plum": "Swirls Fantasy",
    "Graphite Glass": "Solid Modern",
    "Minimal Light": "Solid Modern",
}

DEFAULT_THEME = "Solid Modern"


def theme_names() -> list[str]:
    return list(THEMES.keys())


def is_dark(name: str) -> bool:
    return palette(name)["dark"]


def palette(name: str) -> dict:
    resolved = THEME_ALIASES.get(name, name)
    return THEMES.get(resolved, THEMES[DEFAULT_THEME])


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
        font-size: 14px;
    }}
    #Card {{
        background: {p['card']};
        border: 1px solid {p['card_border']};
        border-radius: 24px;
    }}
    #TitleBar {{
        background: transparent;
    }}
    #AppIcon {{
        color: {p['accent']};
        font-size: 25px;
        padding: 1px 0 0 0;
    }}
    #TitleLabel {{
        font-weight: 500;
        font-size: 23px;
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
        background: {p['button']};
        color: {p['muted']};
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 10px;
        padding: 3px 9px;
        font-size: 11px;
        font-weight: 600;
    }}
    #ShelfName {{
        font-weight: 400;
        font-size: 18px;
        color: {p['text']};
    }}
    #GlassPanel, #ReviewPanel, #StatusPanel {{
        background: {p['panel']};
        border: 1px solid rgba(255, 255, 255, 0.15);
        border-radius: 16px;
    }}
    #BottomActions {{
        background: transparent;
    }}
    QPushButton {{
        background: {p['button']};
        color: {p['text']};
        border: 1px solid rgba(255, 255, 255, 0.18);
        border-radius: 11px;
        padding: 9px 14px;
    }}
    QPushButton:hover {{
        border-color: {p['accent']};
        background: {p['panel_strong']};
    }}
    QPushButton:disabled {{
        color: {p['muted']};
        border-color: rgba(255, 255, 255, 0.10);
    }}
    QPushButton#Primary {{
        background: {p['accent']};
        color: {p['accent_text']};
        border: 1px solid {p['accent_hover']};
        border-radius: 11px;
        font-weight: 600;
    }}
    QPushButton#Primary:hover {{
        background: {p['accent_hover']};
    }}
    QPushButton#Primary:disabled {{
        background: {p['button']};
        color: {p['muted']};
    }}
    QPushButton#SecondaryAction {{
        border-color: {p['secondary']};
    }}
    QPushButton#IconButton {{
        background: transparent;
        border: none;
        border-radius: 9px;
        padding: 0px;
        font-size: 16px;
    }}
    QPushButton#IconButton:hover {{
        background: {p['button']};
    }}
    QPushButton#IconButton:checked {{
        background: {p['accent']};
        color: {p['accent_text']};
    }}
    QPlainTextEdit, QLineEdit {{
        background: {p['button']};
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 12px;
        padding: 8px;
        selection-background-color: {p['accent']};
    }}
    QPlainTextEdit#InstructionBox {{
        background: {p['panel']};
        border: 1px solid {p['drop_border']};
        border-radius: 15px;
        padding: 10px 12px;
    }}
    QPlainTextEdit:focus, QLineEdit:focus {{
        border-color: {p['accent']};
    }}
    QPlainTextEdit#InstructionBox:focus {{
        border-color: {p['drop_active']};
        background: {p['panel_strong']};
    }}
    #DropArea {{
        border: 1px solid {p['drop_border']};
        border-radius: 16px;
        background: {p['panel']};
    }}
    #DropArea[active="true"] {{
        border-color: {p['drop_active']};
        background: {p['panel_strong']};
    }}
    #DropIcon {{
        color: {p['accent']};
        font-size: 38px;
    }}
    #DropText {{
        color: {p['text']};
        font-size: 15px;
        line-height: 120%;
    }}
    QScrollArea {{ border: none; background: transparent; }}
    QListWidget {{
        background: {p['panel']};
        border: 1px solid rgba(255, 255, 255, 0.14);
        border-radius: 14px;
        padding: 8px;
    }}
    QListWidget::item {{ border-radius: 10px; padding: 6px; }}
    QListWidget::item:selected {{
        background: {p['accent']};
        color: {p['accent_text']};
    }}
    QComboBox, QCheckBox {{ padding: 4px; }}
    QComboBox {{
        background: {p['button']};
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 8px;
        padding: 5px 8px;
    }}
    """
