param(
  [switch]$Desktop,
  [switch]$StartMenu,
  [switch]$Startup
)

$ErrorActionPreference = 'Stop'
$appDir = Resolve-Path (Join-Path $PSScriptRoot '..')
$launcher = Join-Path $appDir 'scripts\run_shelf.cmd'

if (-not (Test-Path $launcher)) {
  throw "Launcher not found: $launcher"
}

$locations = @()
if ($Desktop) { $locations += [pscustomobject]@{ Name = 'Desktop'; Path = [Environment]::GetFolderPath('Desktop') } }
if ($StartMenu) { $locations += [pscustomobject]@{ Name = 'Start Menu'; Path = Join-Path ([Environment]::GetFolderPath('Programs')) 'Eagle Intake Shelf' } }
if ($Startup) { $locations += [pscustomobject]@{ Name = 'Startup'; Path = [Environment]::GetFolderPath('Startup') } }
if ($locations.Count -eq 0) {
  $locations += [pscustomobject]@{ Name = 'Desktop'; Path = [Environment]::GetFolderPath('Desktop') }
}

$shell = New-Object -ComObject WScript.Shell
foreach ($location in $locations) {
  New-Item -ItemType Directory -Force -Path $location.Path | Out-Null
  $target = Join-Path $location.Path 'Eagle Intake Shelf.lnk'
  $shortcut = $shell.CreateShortcut($target)
  $shortcut.TargetPath = $launcher
  $shortcut.WorkingDirectory = $appDir
  $shortcut.Description = 'Launch Eagle Intake Shelf'
  $shortcut.IconLocation = if (Test-Path (Join-Path $appDir '.venv\Scripts\pythonw.exe')) {
    Join-Path $appDir '.venv\Scripts\pythonw.exe'
  } else {
    'pythonw.exe'
  }
  $shortcut.Save()
  Write-Host "Created $($location.Name) shortcut: $target"
}
