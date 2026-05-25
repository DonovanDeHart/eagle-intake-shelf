"""Launcher helpers generate deterministic Windows scripts and shortcuts."""
from pathlib import Path


def test_launch_script_prefers_venv_pythonw_and_sets_pythonpath(tmp_path):
    from eagle_intake_shelf import launcher

    app_root = tmp_path / "EagleIntakeShelf"
    (app_root / ".venv" / "Scripts").mkdir(parents=True)
    (app_root / ".venv" / "Scripts" / "pythonw.exe").write_text("", encoding="utf-8")
    script = launcher.launch_script_text(app_root)

    assert str(app_root / ".venv" / "Scripts" / "pythonw.exe") in script
    assert f"set PYTHONPATH={app_root / 'src'}" in script
    assert "-m eagle_intake_shelf" in script
    assert "--live-session" not in script


def test_shortcut_powershell_uses_requested_location_and_launcher(tmp_path):
    from eagle_intake_shelf import launcher

    app_root = tmp_path / "EagleIntakeShelf"
    script_path = app_root / "scripts" / "run_shelf.cmd"
    desktop = tmp_path / "Desktop"
    text = launcher.shortcut_script_text(
        app_root=app_root,
        launcher_path=script_path,
        locations=["desktop", "startup"],
        desktop_dir=desktop,
        start_menu_dir=tmp_path / "Programs",
        startup_dir=tmp_path / "Startup",
    )

    assert str(desktop / "Eagle Intake Shelf.lnk") in text
    assert str(tmp_path / "Startup" / "Eagle Intake Shelf.lnk") in text
    assert str(script_path) in text
    assert str(tmp_path / "Programs" / "Eagle Intake Shelf.lnk") not in text
    assert "--live-session" not in text


def test_unknown_shortcut_location_is_rejected(tmp_path):
    from eagle_intake_shelf import launcher

    try:
        launcher.shortcut_targets(
            ["taskbar"],
            desktop_dir=tmp_path / "Desktop",
            start_menu_dir=tmp_path / "Programs",
            startup_dir=tmp_path / "Startup",
        )
    except ValueError as exc:
        assert "taskbar" in str(exc)
    else:
        raise AssertionError("Expected ValueError")


def test_startup_launcher_never_enables_live_session(monkeypatch, tmp_path):
    from eagle_intake_shelf import startup

    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData" / "Roaming"))
    assert startup.set_enabled(True) is True

    launcher = (
        tmp_path
        / "AppData"
        / "Roaming"
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
        / "EagleIntakeShelf.cmd"
    )
    text = launcher.read_text(encoding="utf-8")
    assert "-m eagle_intake_shelf" in text
    assert "--live-session" not in text


def test_supervised_live_launcher_uses_console_python_and_does_not_enable_config():
    script = Path(__file__).resolve().parents[1] / "scripts" / "run_live_shelf.ps1"
    text = script.read_text(encoding="utf-8")

    assert "--live-session" in text
    assert "$env:PYTHONPATH" in text
    assert ".venv\\Scripts\\python.exe" in text
    assert "pythonw.exe" not in text
    assert "live_writes_enabled" not in text
    assert "shelf_config.json" not in text


def test_supervised_live_launcher_refuses_existing_shelf_processes():
    script = Path(__file__).resolve().parents[1] / "scripts" / "run_live_shelf.ps1"
    text = script.read_text(encoding="utf-8")

    assert "Existing Eagle Intake Shelf process" in text
    assert "Get-CimInstance Win32_Process" in text
    assert "ParentProcessId" in text
    assert "Runtime PID" in text
