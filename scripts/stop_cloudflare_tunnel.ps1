$procs = Get-CimInstance Win32_Process |
  Where-Object { $_.Name -eq "cloudflared.exe" -and $_.CommandLine -like "*tunnel --url*" }

if (-not $procs) {
  Write-Output "NO_TUNNEL_PROCESS"
  exit 0
}

foreach ($p in $procs) {
  Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
  Write-Output "STOPPED ProcessId=$($p.ProcessId)"
}
