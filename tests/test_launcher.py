"""Launcher helpers generate deterministic Windows scripts and shortcuts."""
import json
import sys
from pathlib import Path
import subprocess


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


def test_refresh_expected_count_script_is_explicit_read_only_maintenance():
    script = Path(__file__).resolve().parents[1] / "scripts" / "refresh_expected_count.ps1"
    text = script.read_text(encoding="utf-8")

    assert "live_writes_enabled" in text
    assert "Live writes are enabled; refusing to refresh expected_count." in text
    assert "get_item_count" in text
    assert "expected_count" in text
    assert "No Eagle writes, imports, destructive actions, or UI automation occurred." in text
    assert "No .library access occurred." in text
    assert "B:\\AI\\Staging\\Eagle_Logs" in text
    assert "--live-session" not in text
    assert "item_add" not in text
    assert "item_add_tags" not in text
    assert "addFromPath" not in text
    assert "folder_create" not in text
    assert "B:\\Eagle" not in text


def test_refresh_expected_count_script_invokes_read_only_count_path():
    script = Path(__file__).resolve().parents[1] / "scripts" / "refresh_expected_count.ps1"
    text = script.read_text(encoding="utf-8")

    assert ".venv\\Scripts\\python.exe" in text
    assert "from eagle_client import EagleClient; print(EagleClient().get_item_count())" in text
    assert "Official Eagle Web API read-only item list count via EagleClient.get_item_count()" in text
    assert "expectedCountPattern" in text
    assert "WriteAllText" in text
    assert "ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $configPath.Path" not in text
    assert "previous_expected_count" in text
    assert "observed_current_eagle_item_count" in text
    assert "new_expected_count" in text
    assert "readonly_statement" in text
    assert "library_access_statement" in text


def test_refresh_expected_count_script_rejects_wrong_confirmation_without_count_or_write(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "refresh_expected_count.ps1"
    config_path = tmp_path / "shelf_config.json"
    audit_dir = tmp_path / "logs"
    runner_dir = tmp_path / "runner"
    runner_dir.mkdir()
    original = {
        "expected_count": 355,
        "live_writes_enabled": False,
        "theme": "Solid Modern",
    }
    config_path.write_text(json.dumps(original), encoding="utf-8")

    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-ConfigPath",
            str(config_path),
            "-AuditDir",
            str(audit_dir),
            "-RunnerDir",
            str(runner_dir),
            "-AllowTestConfig",
            "-ConfirmPhrase",
            "WRONG PHRASE",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Confirmation phrase mismatch" in (result.stderr + result.stdout)
    assert json.loads(config_path.read_text(encoding="utf-8")) == original
    assert not list(audit_dir.glob("expected_count_refresh_*.json"))


def test_refresh_expected_count_script_accepts_confirmation_with_temp_config_and_fake_count(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "refresh_expected_count.ps1"
    python = Path(sys.executable)
    config_path = tmp_path / "shelf_config.json"
    audit_dir = tmp_path / "logs"
    runner_dir = tmp_path / "runner"
    runner_dir.mkdir()
    (runner_dir / "eagle_client.py").write_text(
        "class EagleClient:\n"
        "    def get_item_count(self):\n"
        "        return 357\n",
        encoding="utf-8",
    )
    original = {
        "expected_count": 355,
        "live_writes_enabled": False,
        "theme": "Solid Modern",
    }
    config_path.write_text(json.dumps(original, indent=2), encoding="utf-8")

    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-ConfigPath",
            str(config_path),
            "-AuditDir",
            str(audit_dir),
            "-RunnerDir",
            str(runner_dir),
            "-PythonPath",
            str(python),
            "-AllowTestConfig",
            "-ConfirmPhrase",
            "REFRESH EXPECTED COUNT",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    updated = json.loads(config_path.read_text(encoding="utf-8"))
    assert updated["expected_count"] == 357
    assert updated["live_writes_enabled"] is False
    assert updated["theme"] == "Solid Modern"
    audits = list(audit_dir.glob("expected_count_refresh_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["confirmation_phrase_matched"] is True
    assert audit["previous_expected_count"] == 355
    assert audit["observed_current_eagle_item_count"] == 357
    assert audit["new_expected_count"] == 357


def test_enable_live_import_script_is_config_only_and_does_not_launch_or_import():
    script = Path(__file__).resolve().parents[1] / "scripts" / "enable_live_import.ps1"
    text = script.read_text(encoding="utf-8")

    assert "live_writes_enabled" in text
    assert "live_pilot_enabled" in text
    assert "live_pilot_continuation_enabled" in text
    assert "ENABLE LIVE IMPORT" in text
    assert "B:\\AI\\Staging\\Eagle_Logs" in text
    assert ".library" in text
    assert "--live-session" not in text
    assert "EagleClient" not in text
    assert "item_add" not in text
    assert "item_add_tags" not in text
    assert "addFromPath" not in text
    assert "Start-Process" not in text


def test_enable_live_import_script_updates_only_temp_config_and_writes_audit(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "enable_live_import.ps1"
    config_path = tmp_path / "shelf_config.json"
    audit_dir = tmp_path / "logs"
    original = {
        "expected_count": 355,
        "live_writes_enabled": False,
        "live_pilot_enabled": True,
        "live_pilot_proposal_id": "old_pilot",
        "live_pilot_continuation_enabled": True,
        "live_pilot_continuation_proposal_id": "old_continuation",
        "theme": "Solid Modern",
    }
    config_path.write_text(json.dumps(original), encoding="utf-8")

    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-ConfigPath",
            str(config_path),
            "-AuditDir",
            str(audit_dir),
            "-AllowTestConfig",
            "-ConfirmPhrase",
            "ENABLE LIVE IMPORT",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    updated = json.loads(config_path.read_text(encoding="utf-8"))
    assert updated["expected_count"] == 355
    assert updated["theme"] == "Solid Modern"
    assert updated["live_writes_enabled"] is True
    assert updated["live_pilot_enabled"] is False
    assert updated["live_pilot_proposal_id"] == ""
    assert updated["live_pilot_continuation_enabled"] is False
    assert updated["live_pilot_continuation_proposal_id"] == ""
    audits = list(audit_dir.glob("enable_live_import_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["operation"] == "enable_live_import_config_only"
    assert audit["config_path"] == str(config_path)
    assert audit["no_eagle_contact"] is True
    assert audit["no_import_started"] is True


def test_disable_live_import_script_is_config_only_and_does_not_launch_or_import():
    script = Path(__file__).resolve().parents[1] / "scripts" / "disable_live_import.ps1"
    text = script.read_text(encoding="utf-8")

    assert "live_writes_enabled" in text
    assert "live_pilot_enabled" in text
    assert "live_pilot_continuation_enabled" in text
    assert "disable_live_import_config_only" in text
    assert "B:\\AI\\Staging\\Eagle_Logs" in text
    assert ".library" in text
    assert "--live-session" not in text
    assert "EagleClient" not in text
    assert "_mcp_post" not in text
    assert "item_add" not in text
    assert "item_add_tags" not in text
    assert "addFromPath" not in text
    assert "Start-Process" not in text
    assert "B:\\Eagle" not in text


def test_disable_live_import_script_rejects_temp_config_without_allow_test_config(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "disable_live_import.ps1"
    config_path = tmp_path / "shelf_config.json"
    audit_dir = tmp_path / "logs"
    original = {
        "expected_count": 355,
        "live_writes_enabled": True,
        "live_pilot_enabled": True,
        "live_pilot_proposal_id": "pilot",
        "live_pilot_continuation_enabled": True,
        "live_pilot_continuation_proposal_id": "continuation",
    }
    config_path.write_text(json.dumps(original), encoding="utf-8")

    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-ConfigPath",
            str(config_path),
            "-AuditDir",
            str(audit_dir),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Use the expected path or pass -AllowTestConfig for tests" in (
        result.stderr + result.stdout
    )
    assert json.loads(config_path.read_text(encoding="utf-8")) == original
    assert not list(audit_dir.glob("disable_live_import_*.json"))


def test_disable_live_import_script_rejects_library_config_path():
    script = Path(__file__).resolve().parents[1] / "scripts" / "disable_live_import.ps1"

    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-ConfigPath",
            "B:\\unsafe.library\\shelf_config.json",
            "-AllowTestConfig",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "contains .library" in (result.stderr + result.stdout)


def test_disable_live_import_script_resets_temp_config_and_writes_audit(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "disable_live_import.ps1"
    config_path = tmp_path / "shelf_config.json"
    audit_dir = tmp_path / "logs"
    original = {
        "expected_count": 355,
        "live_writes_enabled": True,
        "live_pilot_enabled": True,
        "live_pilot_proposal_id": "old_pilot",
        "live_pilot_continuation_enabled": True,
        "live_pilot_continuation_proposal_id": "old_continuation",
        "theme": "Solid Modern",
    }
    config_path.write_text(json.dumps(original), encoding="utf-8")

    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-ConfigPath",
            str(config_path),
            "-AuditDir",
            str(audit_dir),
            "-AllowTestConfig",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    updated = json.loads(config_path.read_text(encoding="utf-8"))
    assert updated["expected_count"] == 355
    assert updated["theme"] == "Solid Modern"
    assert updated["live_writes_enabled"] is False
    assert updated["live_pilot_enabled"] is False
    assert updated["live_pilot_proposal_id"] == ""
    assert updated["live_pilot_continuation_enabled"] is False
    assert updated["live_pilot_continuation_proposal_id"] == ""
    audits = list(audit_dir.glob("disable_live_import_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["operation"] == "disable_live_import_config_only"
    assert audit["config_path"] == str(config_path)
    assert audit["previous_live_fields"]["live_writes_enabled"] is True
    assert audit["new_live_fields"]["live_writes_enabled"] is False
    assert audit["expected_count_preserved"] == 355
    assert audit["no_eagle_contact"] is True
    assert audit["no_import_started"] is True


def test_production_approval_preview_module_is_offline_and_non_importing():
    module = Path(__file__).resolve().parents[1] / "src" / "eagle_intake_shelf" / "approval_preview.py"
    text = module.read_text(encoding="utf-8")

    assert "LiveApprovalDialog" in text
    assert "LiveGateMode.PRODUCTION" in text
    assert "preview_production_rehearsal" in text
    assert "runner_bridge" not in text
    assert "apply(" not in text
    assert "item_add" not in text
    assert "EagleClient" not in text
    assert "shelf_config.json" not in text
    assert "B:\\Eagle" not in text


def test_production_approval_preview_script_is_offline_wrapper_only():
    script = Path(__file__).resolve().parents[1] / "scripts" / "preview_production_approval.ps1"
    text = script.read_text(encoding="utf-8")

    assert "--preview-production-approval" in text
    assert "-m eagle_intake_shelf" in text
    assert "--live-session" not in text
    assert "enable_live_import" not in text
    assert "shelf_config.json" not in text
    assert "EagleClient" not in text
    assert "item_add" not in text
    assert "B:\\Eagle" not in text
