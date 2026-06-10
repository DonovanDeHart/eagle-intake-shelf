param(
  [string]$ConfigPath = 'B:\AI\Tools\EagleIntakeShelf\config\shelf_config.json',
  [string]$AuditDir = 'B:\AI\Staging\Eagle_Logs',
  [switch]$AllowTestConfig,
  [string]$ConfirmPhrase = ''
)

$ErrorActionPreference = 'Stop'

$scriptName = Split-Path -Leaf $PSCommandPath
$expectedConfigPath = 'B:\AI\Tools\EagleIntakeShelf\config\shelf_config.json'
$expectedAuditDir = 'B:\AI\Staging\Eagle_Logs'
$requiredPhrase = 'ENABLE LIVE IMPORT'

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

if (-not (Test-Path -LiteralPath $configFullPath)) {
  throw "Config file not found: $configFullPath"
}

try {
  $config = Get-Content -Raw -LiteralPath $configFullPath | ConvertFrom-Json
} catch {
  throw "Malformed or unreadable config: $configFullPath. $($_.Exception.Message)"
}

$requiredFields = @(
  'live_writes_enabled',
  'live_pilot_enabled',
  'live_pilot_proposal_id',
  'live_pilot_continuation_enabled',
  'live_pilot_continuation_proposal_id'
)
foreach ($field in $requiredFields) {
  if (-not ($config.PSObject.Properties.Name -contains $field)) {
    throw "Malformed config: missing $field."
  }
}

Write-Host "Current live import config:"
Write-Host "  live_writes_enabled: $($config.live_writes_enabled)"
Write-Host "  live_pilot_enabled: $($config.live_pilot_enabled)"
Write-Host "  live_pilot_proposal_id: $($config.live_pilot_proposal_id)"
Write-Host "  live_pilot_continuation_enabled: $($config.live_pilot_continuation_enabled)"
Write-Host "  live_pilot_continuation_proposal_id: $($config.live_pilot_continuation_proposal_id)"
Write-Host ""
Write-Host "This script only enables persistent config opt-in. It does not start a live session or import files."

if ([string]::IsNullOrWhiteSpace($ConfirmPhrase)) {
  $ConfirmPhrase = Read-Host "Type $requiredPhrase to enable persistent live import opt-in"
}
if ($ConfirmPhrase -ne $requiredPhrase) {
  throw "Confirmation phrase mismatch. Config was not changed."
}

$previous = [ordered]@{
  live_writes_enabled = [bool]$config.live_writes_enabled
  live_pilot_enabled = [bool]$config.live_pilot_enabled
  live_pilot_proposal_id = [string]$config.live_pilot_proposal_id
  live_pilot_continuation_enabled = [bool]$config.live_pilot_continuation_enabled
  live_pilot_continuation_proposal_id = [string]$config.live_pilot_continuation_proposal_id
}

$config.live_writes_enabled = $true
$config.live_pilot_enabled = $false
$config.live_pilot_proposal_id = ''
$config.live_pilot_continuation_enabled = $false
$config.live_pilot_continuation_proposal_id = ''

$json = $config | ConvertTo-Json -Depth 20
[System.IO.File]::WriteAllText(
  $configFullPath,
  $json + [Environment]::NewLine,
  [System.Text.UTF8Encoding]::new($false)
)

New-Item -ItemType Directory -Force -Path $auditFullDir | Out-Null
$timestamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
$auditPath = Join-Path $auditFullDir "enable_live_import_$stamp.json"
$audit = [ordered]@{
  timestamp = $timestamp
  script_name = $scriptName
  operation = 'enable_live_import_config_only'
  config_path = $configFullPath
  audit_dir = $auditFullDir
  previous_live_fields = $previous
  new_live_fields = [ordered]@{
    live_writes_enabled = $true
    live_pilot_enabled = $false
    live_pilot_proposal_id = ''
    live_pilot_continuation_enabled = $false
    live_pilot_continuation_proposal_id = ''
  }
  no_eagle_contact = $true
  no_import_started = $true
  no_runtime_live_session_started = $true
  no_library_access = $true
}
$auditJson = $audit | ConvertTo-Json -Depth 20
[System.IO.File]::WriteAllText(
  $auditPath,
  $auditJson + [Environment]::NewLine,
  [System.Text.UTF8Encoding]::new($false)
)

Write-Host "Persistent live import opt-in enabled."
Write-Host "Config: $configFullPath"
Write-Host "Audit: $auditPath"
