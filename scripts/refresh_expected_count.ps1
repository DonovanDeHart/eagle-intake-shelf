param(
  [string]$ConfigPath = '',
  [string]$AuditDir = 'B:\AI\Staging\Eagle_Logs',
  [string]$RunnerDir = 'B:\AI\Tools\EagleImportRunner',
  [string]$PythonPath = '',
  [switch]$AllowTestConfig,
  [string]$ConfirmPhrase = ''
)

$ErrorActionPreference = 'Stop'

$scriptName = Split-Path -Leaf $PSCommandPath
$appDir = Resolve-Path (Join-Path $PSScriptRoot '..')
$expectedConfigPath = 'B:\AI\Tools\EagleIntakeShelf\config\shelf_config.json'
$expectedAuditDir = 'B:\AI\Staging\Eagle_Logs'
$expectedRunnerDir = 'B:\AI\Tools\EagleImportRunner'
$requiredPhrase = 'REFRESH EXPECTED COUNT'
$countMethod = 'Official Eagle Web API read-only item list count via EagleClient.get_item_count()'

if ([string]::IsNullOrWhiteSpace($ConfigPath)) {
  $ConfigPath = Join-Path $appDir 'config\shelf_config.json'
}
if ([string]::IsNullOrWhiteSpace($PythonPath)) {
  $PythonPath = Join-Path $appDir '.venv\Scripts\python.exe'
}

function Assert-NoLibraryPath {
  param(
    [Parameter(Mandatory = $true)][string]$PathValue,
    [Parameter(Mandatory = $true)][string]$Label
  )
  if ($PathValue -match '(?i)\.library') {
    throw "Unsafe $Label path contains .library: $PathValue"
  }
}

function Assert-ExpectedOrTestPath {
  param(
    [Parameter(Mandatory = $true)][string]$Actual,
    [Parameter(Mandatory = $true)][string]$Expected,
    [Parameter(Mandatory = $true)][string]$Label
  )
  $actualFull = [System.IO.Path]::GetFullPath($Actual)
  $expectedFull = [System.IO.Path]::GetFullPath($Expected)
  Assert-NoLibraryPath -PathValue $actualFull -Label $Label
  if ($actualFull -ne $expectedFull -and -not $AllowTestConfig) {
    throw "Unsafe $Label path: $actualFull. Use the expected path or pass -AllowTestConfig for tests."
  }
  return $actualFull
}

$configFullPath = Assert-ExpectedOrTestPath -Actual $ConfigPath -Expected $expectedConfigPath -Label 'config'
$auditFullDir = Assert-ExpectedOrTestPath -Actual $AuditDir -Expected $expectedAuditDir -Label 'audit'
$runnerFullDir = Assert-ExpectedOrTestPath -Actual $RunnerDir -Expected $expectedRunnerDir -Label 'runner'
$pythonFullPath = [System.IO.Path]::GetFullPath($PythonPath)
Assert-NoLibraryPath -PathValue $pythonFullPath -Label 'python'

if (-not (Test-Path -LiteralPath $configFullPath)) {
  throw "Config file not found: $configFullPath"
}
if (-not (Test-Path -LiteralPath $runnerFullDir)) {
  throw "Runner directory not found: $runnerFullDir"
}

try {
  $rawConfig = Get-Content -Raw -LiteralPath $configFullPath
  $config = $rawConfig | ConvertFrom-Json
} catch {
  throw "Malformed or unreadable config: $configFullPath. $($_.Exception.Message)"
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

Write-Host "Current expected_count: $($config.expected_count)"
Write-Host "This script performs one read-only Eagle count retrieval and updates only expected_count."
Write-Host "No Eagle writes, imports, destructive actions, or UI automation will occur."

if ([string]::IsNullOrWhiteSpace($ConfirmPhrase)) {
  $ConfirmPhrase = Read-Host "Type $requiredPhrase to refresh expected_count"
}
if ($ConfirmPhrase -ne $requiredPhrase) {
  throw "Confirmation phrase mismatch. expected_count was not refreshed."
}

if (-not (Test-Path -LiteralPath $pythonFullPath)) {
  throw "Project venv Python not found: $pythonFullPath"
}

$previousExpectedCount = [int]$config.expected_count

$env:PYTHONPATH = $runnerFullDir
$countCommand = 'from eagle_client import EagleClient; print(EagleClient().get_item_count())'
$countOutput = & $pythonFullPath -c $countCommand 2>&1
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
    $configFullPath,
    $updatedConfig,
    [System.Text.UTF8Encoding]::new($false)
  )
}

New-Item -ItemType Directory -Force -Path $auditFullDir | Out-Null
$timestamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$auditPath = Join-Path $auditFullDir "expected_count_refresh_$stamp.json"

$audit = [ordered]@{
  timestamp = $timestamp
  script_name = $scriptName
  config_path = $configFullPath
  previous_expected_count = $previousExpectedCount
  observed_current_eagle_item_count = $observedCount
  new_expected_count = $observedCount
  live_writes_enabled = [bool]$config.live_writes_enabled
  confirmation_phrase_matched = $true
  read_only_count_method_used = $countMethod
  readonly_statement = 'No Eagle writes, imports, destructive actions, or UI automation occurred.'
  library_access_statement = 'No .library access occurred.'
  change_needed = $changed
  result = if ($changed) { 'expected_count_updated' } else { 'no_change_needed' }
}
$auditJson = $audit | ConvertTo-Json -Depth 10
[System.IO.File]::WriteAllText(
  $auditPath,
  $auditJson + [Environment]::NewLine,
  [System.Text.UTF8Encoding]::new($false)
)

Write-Host "Expected count refresh complete."
Write-Host "Previous expected_count: $previousExpectedCount"
Write-Host "Observed current Eagle item count: $observedCount"
Write-Host "New expected_count: $observedCount"
Write-Host "Changed: $changed"
Write-Host "Audit: $auditPath"
