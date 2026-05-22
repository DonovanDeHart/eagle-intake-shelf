$ErrorActionPreference = 'Stop'
$appDir = Resolve-Path (Join-Path $PSScriptRoot '..')
$env:PYTHONPATH = Join-Path $appDir 'src'
$venvPythonw = Join-Path $appDir '.venv\Scripts\pythonw.exe'
$pythonw = if (Test-Path $venvPythonw) { $venvPythonw } else { 'pythonw.exe' }
Start-Process -FilePath $pythonw -ArgumentList '-m','eagle_intake_shelf' -WorkingDirectory $appDir -WindowStyle Hidden
