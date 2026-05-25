$ErrorActionPreference = 'Stop'

# Supervised first/second live smoke launcher only.
# This script does not enable live config and does not create shortcuts.
$appDir = Resolve-Path (Join-Path $PSScriptRoot '..')
$env:PYTHONPATH = Join-Path $appDir 'src'
$python = Join-Path $appDir '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
  throw "Project venv Python not found: $python"
}

$existing = @(
  Get-CimInstance Win32_Process |
    Where-Object {
      $_.CommandLine -and
      $_.CommandLine -match '-m\s+eagle_intake_shelf'
    }
)
if ($existing.Count -gt 0) {
  $details = ($existing | ForEach-Object {
    "PID $($_.ProcessId): $($_.CommandLine)"
  }) -join "`n"
  throw "Existing Eagle Intake Shelf process detected; close it before supervised live smoke launch.`n$details"
}

$logsDir = Join-Path $appDir 'logs'
New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$stdout = Join-Path $logsDir "live_shelf_${stamp}_stdout.txt"
$stderr = Join-Path $logsDir "live_shelf_${stamp}_stderr.txt"

$process = Start-Process `
  -FilePath $python `
  -ArgumentList @('-m', 'eagle_intake_shelf', '--live-session') `
  -WorkingDirectory $appDir `
  -WindowStyle Hidden `
  -RedirectStandardOutput $stdout `
  -RedirectStandardError $stderr `
  -PassThru

Start-Sleep -Seconds 3

$matching = @(
  Get-CimInstance Win32_Process |
    Where-Object {
      $_.CommandLine -and
      $_.CommandLine -match '-m\s+eagle_intake_shelf'
    }
)
$launchGroup = @(
  $matching | Where-Object {
    $_.ProcessId -eq $process.Id -or $_.ParentProcessId -eq $process.Id
  }
)
$unrelated = @(
  $matching | Where-Object {
    $_.ProcessId -ne $process.Id -and $_.ParentProcessId -ne $process.Id
  }
)
if ($unrelated.Count -gt 0) {
  $details = ($unrelated | ForEach-Object {
    "PID $($_.ProcessId): $($_.CommandLine)"
  }) -join "`n"
  throw "Unexpected unrelated Eagle Intake Shelf process detected after launch.`n$details"
}
if ($launchGroup.Count -eq 0) {
  throw "Eagle Intake Shelf did not remain running after launch. stderr: $(Get-Content -Raw -Path $stderr -ErrorAction SilentlyContinue)"
}

$runtime = @($launchGroup | Where-Object { $_.ParentProcessId -eq $process.Id })
if ($runtime.Count -eq 0) {
  $runtime = @($launchGroup | Where-Object { $_.ProcessId -eq $process.Id })
}
if ($runtime.Count -ne 1) {
  $details = ($launchGroup | ForEach-Object {
    "PID $($_.ProcessId), parent $($_.ParentProcessId): $($_.CommandLine)"
  }) -join "`n"
  throw "Expected one Eagle Intake Shelf runtime process in launch group; found $($runtime.Count).`n$details"
}

Write-Host "Eagle Intake Shelf supervised live smoke launcher started."
Write-Host "Launcher PID: $($process.Id)"
Write-Host "Runtime PID: $($runtime[0].ProcessId)"
Write-Host "stdout: $stdout"
Write-Host "stderr: $stderr"
