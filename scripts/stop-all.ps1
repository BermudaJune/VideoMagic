$ErrorActionPreference = 'Continue'

$targets = @('python','cloudflared')
foreach ($name in $targets) {
    Get-Process -Name $name -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}

# Stop known listeners used by this project.
$ports = 8000,8080,3001
foreach ($port in $ports) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        try { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue } catch {}
    }
}

# Redis is usually installed as a Windows service.
$redis = Get-Service -Name Redis -ErrorAction SilentlyContinue
if ($redis -and $redis.Status -eq 'Running') {
    try {
        Stop-Service -Name Redis -Force -ErrorAction Stop
        Start-Sleep -Seconds 1
    } catch {
        Write-Warning 'Redis 服务可能需要管理员权限才能停止。'
    }
}

Write-Host '已执行停止。'
