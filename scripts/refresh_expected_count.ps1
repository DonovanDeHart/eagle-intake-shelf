$ErrorActionPreference = 'Stop'

$scriptName = Split-Path -Leaf $PSCommandPath
$appDir = Resolve-Path (Join-Path $PSScriptRoot '..')
$configPath = Resolve-Path (Join-Path $appDir 'config\shelf_config.json')
$expectedConfigPath = 'B:\AI\Tools\EagleIntakeShelf\config\shelf_config.json'
$auditDir = 'B:\AI\Staging\Eagle_Logs'
$runnerDir = 'B:\AI\Tools\EagleImportRunner'
$python = Join-Path $appDir '.venv\Scripts\python.exe'
$countMethod = 'Official Eagle Web API read-only item list count via EagleClient.get_item_count()'

function Assert-ExactPath {
  param(
    [Parameter(Mandatory = $true)][string]$Actual,
    [Parameter(Mandatory = $true)][string]$Expected,
    [Parameter(Mandatory = $true)][string]$Label
  )
  if ([System.IO.Path]::GetFullPath($Actual) -ne [System.IO.Path]::GetFullPath($Expected)) {
    throw "Unsafe $Label path: $Actual"
  }
  if ($Actual -match '(?i)\.library') {
    throw "Unsafe $Label path contains .library: $Actual"
  }
}

Assert-ExactPath -Actual $configPath.Path -Expected $expectedConfigPath -Label 'config'
Assert-ExactPath -Actual $auditDir -Expected 'B:\AI\Staging\Eagle_Logs' -Label 'audit'
Assert-ExactPath -Actual $runnerDir -Expected 'B:\AI\Tools\EagleImportRunner' -Label 'runner'

if (-not (Test-Path -LiteralPath $python)) {
  throw "Project venv Python not found: $python"
}

try {
  $rawConfig = Get-Content -Raw -LiteralPath $configPath.Path
  $config = $rawConfig | ConvertFrom-Json
} catch {
  throw "Malformed or unreadable config: $($configPath.Path). $($_.Exception.Message)"
}

if (-not ($config.PSObject.Properties.Name -contains 'expected_count')) {
  throw "Malformed config: missing expected_count."
}
if (-not ($config.PSObject.Properties.Name -contains 'live_writes_enabled')) {
  throw "Malformed config: missing live_writes_enabled."
}
if ($config.live_writes_enabled -ne $false) {
  throw "Live writes are enabled; refusing to refresh expected_count."
}
if ($config.expected_count -isnot [int] -and $config.expected_count -isnot [long]) {
  throw "Malformed config: expected_count must be an integer."
}

$previousExpectedCount = [int]$config.expected_count

$env:PYTHONPATH = $runnerDir
$countCommand = 'from eagle_client import EagleClient; print(EagleClient().get_item_count())'
$countOutput = & $python -c $countCommand 2>&1
if ($LASTEXITCODE -ne 0) {
  throw "Unavailable Eagle count endpoint. $countOutput"
}
$countText = (($countOutput | Out-String).Trim())
$observedCount = 0
if (-not [int]::TryParse($countText, [ref]$observedCount)) {
  throw "Malformed Eagle count response: $countText"
}
if ($observedCount -lt 0) {
  throw "Malformed Eagle count response: negative count $observedCount"
}

$changed = $previousExpectedCount -ne $observedCount
if ($changed) {
  $expectedCountPattern = '"expected_count"\s*:\s*\d+'
  $matches = [regex]::Matches($rawConfig, $expectedCountPattern)
  if ($matches.Count -ne 1) {
    throw "Malformed config: expected exactly one expected_count field, found $($matches.Count)."
  }
  $updatedConfig = [regex]::Replace(
    $rawConfig,
    $expectedCountPattern,
    "`"expected_count`": $observedCount",
    1
  )
  [System.IO.File]::WriteAllText(
    $configPath.Path,
    $updatedConfig,
    [System.Text.UTF8Encoding]::new($false)
  )
}

New-Item -ItemType Directory -Force -Path $auditDir | Out-Null
$timestamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$auditPath = Join-Path $auditDir "expected_count_refresh_$stamp.json"

$audit = [ordered]@{
  timestamp = $timestamp
  script_name = $scriptName
  config_path = $configPath.Path
  previous_expected_count = $previousExpectedCount
  observed_current_eagle_item_count = $observedCount
  new_expected_count = $observedCount
  live_writes_enabled = [bool]$config.live_writes_enabled
  read_only_count_method_used = $countMethod
  readonly_statement = 'No Eagle writes, imports, destructive actions, or UI automation occurred.'
  library_access_statement = 'No .library access occurred.'
  change_needed = $changed
  result = if ($changed) { 'expected_count_updated' } else { 'no_change_needed' }
}
$audit | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $auditPath -Encoding utf8

Write-Host "Expected count refresh complete."
Write-Host "Previous expected_count: $previousExpectedCount"
Write-Host "Observed current Eagle item count: $observedCount"
Write-Host "New expected_count: $observedCount"
Write-Host "Changed: $changed"
Write-Host "Audit: $auditPath"
