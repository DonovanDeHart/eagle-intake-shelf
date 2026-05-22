# Packaging & autostart notes (v1)

## Run on login (tray only)

Create a shortcut in the Windows Startup folder
(`shell:startup` → `%AppData%\Microsoft\Windows\Start Menu\Programs\Startup`):

- **Target:** `pythonw.exe -m eagle_intake_shelf`
- **Start in:** `B:\AI\Tools\EagleIntakeShelf`
- Set the `PYTHONPATH` environment to include `B:\AI\Tools\EagleIntakeShelf\src`, or use a
  small `.vbs`/`.cmd` launcher that sets it before starting.

`pythonw.exe` (no console window) launches the app straight into the system tray.

Example `EagleIntakeShelf.cmd`:

```cmd
@echo off
set PYTHONPATH=B:\AI\Tools\EagleIntakeShelf\src
start "" pythonw.exe -m eagle_intake_shelf
```

## Deferred to a later iteration

- PyInstaller one-file `.exe` build (no Python install required).
- Code signing / installer.
