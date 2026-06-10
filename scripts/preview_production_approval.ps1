$ErrorActionPreference = 'Stop'
$appDir = Resolve-Path (Join-Path $PSScriptRoot '..')
$env:PYTHONPATH = Join-Path $appDir 'src'
$venvPython = Join-Path $appDir '.venv\Scripts\python.exe'
$python = if (Test-Path $venvPython) { $venvPython } else { 'python.exe' }
& $python -m eagle_intake_shelf --preview-production-approval
exit $LASTEXITCODE
