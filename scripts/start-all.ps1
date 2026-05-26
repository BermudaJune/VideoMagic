param(
    [switch]$WithTunnel
)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host '[1/3] 检查 Redis 服务...'
$redis = Get-Service -Name Redis -ErrorAction SilentlyContinue
if ($redis) {
    if ($redis.Status -ne 'Running') {
        try {
            Start-Service -Name Redis -ErrorAction Stop
            Write-Host 'Redis 已启动'
        } catch {
            Write-Warning "Redis 启动失败（可忽略，若你不依赖 Redis）：$($_.Exception.Message)"
        }
    } else {
        Write-Host 'Redis 已在运行'
    }
} else {
    Write-Host '未检测到 Redis 服务，跳过'
}

Write-Host '[2/3] 启动 FastAPI 后端...'
Start-Process -FilePath "python" -ArgumentList "app.py" -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput "$root\run.out.log" -RedirectStandardError "$root\run.err.log"
Start-Sleep -Seconds 2

$listen = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listen) {
    Write-Host '后端已启动: http://127.0.0.1:8000'
} else {
    Write-Warning '后端端口 8000 未监听，请查看 run.err.log'
}

if ($WithTunnel) {
    Write-Host '[3/3] 启动 cloudflared 隧道...'
    Start-Process -FilePath "cloudflared" -ArgumentList "tunnel --url http://127.0.0.1:8000 --no-autoupdate --loglevel info" -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput "$root\cloudflared.out.log" -RedirectStandardError "$root\cloudflared.err.log"
    Write-Host 'cloudflared 已启动（请查看 cloudflared 日志获取公网链接）'
} else {
    Write-Host '[3/3] 跳过 cloudflared（如需公网访问：加 -WithTunnel）'
}

Write-Host '完成。'
