param(
  [string]$Source = "C:\Users\86155\.vscode\extensions",
  [string]$Target = "E:\DevData\vscode\extensions"
)

$ErrorActionPreference = 'Stop'

Write-Host "[1/5] Ensure target dir..."
if(!(Test-Path $Target)){ New-Item -ItemType Directory -Path $Target -Force | Out-Null }

Write-Host "[2/5] Merge files to target..."
robocopy $Source $Target /E /R:1 /W:1

$backup = "${Source}_backup_$(Get-Date -Format 'yyyyMMddHHmmss')"

Write-Host "[3/5] Rename source to backup..."
Rename-Item -LiteralPath $Source -NewName (Split-Path $backup -Leaf)

try {
  Write-Host "[4/5] Create junction..."
  New-Item -ItemType Junction -Path $Source -Target $Target | Out-Null
}
catch {
  Write-Warning "Create junction failed, restoring source..."
  if(Test-Path $Source){ Remove-Item -LiteralPath $Source -Force -Recurse -ErrorAction SilentlyContinue }
  Rename-Item -LiteralPath $backup -NewName (Split-Path $Source -Leaf)
  throw
}

Write-Host "[5/5] Cleanup backup..."
if(Test-Path $backup){ Remove-Item -LiteralPath $backup -Recurse -Force }

$srcInfo = Get-Item $Source
$sumDst=(Get-ChildItem $Target -Recurse -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
Write-Host "Done. LinkType=$($srcInfo.LinkType) Target=$($srcInfo.Target) DstSizeGB=$([math]::Round($sumDst/1GB,2))"
