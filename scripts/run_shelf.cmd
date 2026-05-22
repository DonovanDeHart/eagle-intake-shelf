@echo off
setlocal
set "APP_DIR=%~dp0.."
cd /d "%APP_DIR%"
set "PYTHONPATH=%APP_DIR%\src"
if exist "%APP_DIR%\.venv\Scripts\pythonw.exe" (
  start "" "%APP_DIR%\.venv\Scripts\pythonw.exe" -m eagle_intake_shelf
) else (
  start "" pythonw.exe -m eagle_intake_shelf
)
