param(
  [string]$LocalUrl = "http://127.0.0.1:8000",
  [int]$WaitSeconds = 30
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$dataDir = Join-Path $root "data"
if (!(Test-Path $dataDir)) { New-Item -ItemType Directory -Path $dataDir | Out-Null }
$logFile = Join-Path $dataDir "cloudflared.log"
$errFile = Join-Path $dataDir "cloudflared.err.log"

if (Test-Path $logFile) { Remove-Item $logFile -Force }
if (Test-Path $errFile) { Remove-Item $errFile -Force }

$existing = Get-CimInstance Win32_Process |
  Where-Object { $_.Name -eq "cloudflared.exe" -and $_.CommandLine -like "*tunnel --url*" }
foreach ($p in $existing) {
  Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}

$proc = Start-Process -FilePath "cloudflared" `
  -ArgumentList @("tunnel", "--url", $LocalUrl, "--no-autoupdate") `
  -RedirectStandardOutput $logFile `
  -RedirectStandardError $errFile `
  -WindowStyle Hidden `
  -PassThru

$deadline = (Get-Date).AddSeconds($WaitSeconds)
$publicUrl = $null
$regex = [regex]"https://[a-z0-9-]+\.trycloudflare\.com"

while ((Get-Date) -lt $deadline -and -not $publicUrl) {
  Start-Sleep -Milliseconds 700
  $texts = @()
  if (Test-Path $logFile) { $texts += (Get-Content $logFile -Raw -ErrorAction SilentlyContinue) }
  if (Test-Path $errFile) { $texts += (Get-Content $errFile -Raw -ErrorAction SilentlyContinue) }

  foreach ($t in $texts) {
    if ($t) {
      $m = $regex.Match($t)
      if ($m.Success) {
        $publicUrl = $m.Value
        break
      }
    }
  }
}

if (-not $publicUrl) {
  Write-Output "TUNNEL_START_FAILED"
  Write-Output "ProcessId=$($proc.Id)"
  if (Test-Path $errFile) {
    Write-Output "---- stderr ----"
    Get-Content $errFile -Tail 30
  }
  exit 1
}

$env:PUBLIC_BASE_URL = $publicUrl
[Environment]::SetEnvironmentVariable("PUBLIC_BASE_URL", $publicUrl, "User")

Write-Output "TUNNEL_OK"
Write-Output "ProcessId=$($proc.Id)"
Write-Output "PUBLIC_BASE_URL=$publicUrl"
Write-Output "LogFile=$logFile"
