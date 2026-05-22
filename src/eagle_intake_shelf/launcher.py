"""Deterministic launcher and shortcut helpers for Eagle Intake Shelf."""
from __future__ import annotations

from pathlib import Path

APP_NAME = "Eagle Intake Shelf"
VALID_SHORTCUT_LOCATIONS = {"desktop", "start-menu", "startup"}


def app_root() -> Path:
    return Path(__file__).resolve().parents[2]


def preferred_pythonw(root: Path | None = None) -> Path:
    root = Path(root or app_root())
    venv_pythonw = root / ".venv" / "Scripts" / "pythonw.exe"
    if venv_pythonw.exists():
        return venv_pythonw
    return Path("pythonw.exe")


def launch_script_text(root: Path | None = None) -> str:
    root = Path(root or app_root())
    pythonw = preferred_pythonw(root)
    src = root / "src"
    return (
        "@echo off\r\n"
        f"cd /d {root}\r\n"
        f"set PYTHONPATH={src}\r\n"
        f"start \"\" \"{pythonw}\" -m eagle_intake_shelf\r\n"
    )


def shortcut_targets(
    locations: list[str],
    *,
    desktop_dir: Path,
    start_menu_dir: Path,
    startup_dir: Path,
) -> list[Path]:
    targets: list[Path] = []
    for location in locations:
        key = location.lower()
        if key not in VALID_SHORTCUT_LOCATIONS:
            raise ValueError(f"Unsupported shortcut location: {location}")
        if key == "desktop":
            targets.append(Path(desktop_dir) / f"{APP_NAME}.lnk")
        elif key == "start-menu":
            targets.append(Path(start_menu_dir) / f"{APP_NAME}.lnk")
        elif key == "startup":
            targets.append(Path(startup_dir) / f"{APP_NAME}.lnk")
    return targets


def shortcut_script_text(
    *,
    app_root: Path,
    launcher_path: Path,
    locations: list[str],
    desktop_dir: Path,
    start_menu_dir: Path,
    startup_dir: Path,
) -> str:
    targets = shortcut_targets(
        locations,
        desktop_dir=desktop_dir,
        start_menu_dir=start_menu_dir,
        startup_dir=startup_dir,
    )
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "$shell = New-Object -ComObject WScript.Shell",
    ]
    for target in targets:
        lines.extend(
            [
                f"New-Item -ItemType Directory -Force -Path '{target.parent}' | Out-Null",
                f"$shortcut = $shell.CreateShortcut('{target}')",
                f"$shortcut.TargetPath = '{launcher_path}'",
                f"$shortcut.WorkingDirectory = '{app_root}'",
                f"$shortcut.IconLocation = '{preferred_pythonw(app_root)}'",
                "$shortcut.Save()",
            ]
        )
    return "\r\n".join(lines) + "\r\n"
