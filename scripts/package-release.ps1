param(
  [string]$OutDir = "release"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$ts = Get-Date -Format "yyyyMMdd_HHmmss"
$releaseRoot = Join-Path $root $OutDir
$workDir = Join-Path $releaseRoot "videomagic_release_$ts"
$backendDir = Join-Path $workDir "backend"
$frontendDir = Join-Path $workDir "frontend"

New-Item -ItemType Directory -Force -Path $backendDir | Out-Null
New-Item -ItemType Directory -Force -Path $frontendDir | Out-Null

# backend package
$backendItems = @(
  "app.py",
  "requirements.txt",
  ".env.example",
  ".env.deploy.example",
  ".env.qa.example",
  "Dockerfile.backend",
  "Dockerfile.frontend",
  "docker-compose.yml",
  ".dockerignore",
  "ingest_docs.py",
  "frontend",
  "shouye.html",
  "degnlu.html",
  "gongzuotai.html",
  "houtai.html",
  "app",
  "videomagic",
  "docs"
)

foreach ($item in $backendItems) {
  if (Test-Path $item) {
    Copy-Item -Recurse -Force $item $backendDir
  }
}

# remove caches from package
Get-ChildItem -Path $backendDir -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $backendDir -Recurse -File -Include "*.pyc","*.pyo" -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue

# frontend package
$frontendItems = @(
  "frontend",
  "Dockerfile.frontend"
)

foreach ($item in $frontendItems) {
  if (Test-Path $item) {
    Copy-Item -Recurse -Force $item $frontendDir
  }
}

# add root html snapshots
$htmlItems = @("shouye.html", "degnlu.html", "gongzuotai.html", "houtai.html")
foreach ($item in $htmlItems) {
  if (Test-Path $item) {
    Copy-Item -Force $item $workDir
  }
}

# zip
if (!(Test-Path $releaseRoot)) {
  New-Item -ItemType Directory -Force -Path $releaseRoot | Out-Null
}
$zipFile = Join-Path $releaseRoot "videomagic_release_$ts.zip"
if (Test-Path $zipFile) {
  Remove-Item -Force $zipFile
}
Compress-Archive -Path "$workDir\*" -DestinationPath $zipFile -Force

Write-Host "Release directory: $workDir"
Write-Host "Release zip: $zipFile"
