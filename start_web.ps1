# WT 改模工具（网页版）启动器
# 检测游戏 python → 启动服务 → 等就绪 → 打开浏览器
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$url = 'http://127.0.0.1:8850'

function Find-Game {
    $g = $env:WT_GAME
    if (-not $g) {
        $cfg = Join-Path $dir 'config.json'
        if (Test-Path $cfg) {
            try { $g = (Get-Content -Raw $cfg | ConvertFrom-Json).game_path } catch { $g = $null }
        }
    }
    if (-not $g) {
        foreach ($d in 'D','E','F','G','C') {
            if (Test-Path (Join-Path "$d`:\WarThunderOffline" 'client\aces.vromfs.bin')) {
                $g = "$d`:\WarThunderOffline"; break
            }
        }
    }
    return $g
}

Write-Host '============================================================'
Write-Host '  WT 改模工具（网页版）'
Write-Host '============================================================'
Write-Host '  安装前请完全退出游戏（aces.exe 会锁住文件）。'
Write-Host ''

$g = Find-Game
$py = $null
if ($g -and (Test-Path $g)) {
    $candidate = Join-Path $g 'runtime\python\python.exe'
    if (Test-Path $candidate) { $py = $candidate }
}

if (-not $py) {
    Write-Host '  [!] 找不到游戏目录（WarThunderOffline）。'
    Write-Host '      请直接输入游戏根目录（该目录下应存在 client\aces.vromfs.bin）：'
    $inputPath = Read-Host '  游戏目录'
    $inputPath = ($inputPath -replace '"','').Trim()
    if ($inputPath -and (Test-Path (Join-Path $inputPath 'client\aces.vromfs.bin'))) {
        @{ game_path = $inputPath } | ConvertTo-Json | Set-Content -Path (Join-Path $dir 'config.json') -Encoding UTF8
        $g = $inputPath
        $candidate = Join-Path $g 'runtime\python\python.exe'
        if (Test-Path $candidate) { $py = $candidate }
        Write-Host "  已保存游戏目录：$g"
    }
    if (-not $py) {
        Write-Host '  [!] 输入的目录无效（缺少 client\aces.vromfs.bin 或 runtime\python\python.exe）。'
        Read-Host '  按回车键退出'
        exit 1
    }
}

# 已经在跑？直接开浏览器
try {
    $r = Invoke-RestMethod "$url/api/status" -TimeoutSec 2
    if ($r.ready) {
        Write-Host '  检测到服务已在运行，直接打开浏览器。'
        Start-Process $url
        exit 0
    }
} catch { }

Write-Host '  [1/2] 启动服务（独立进程，隐藏窗口）...'
Start-Process -FilePath $py -ArgumentList 'server.py' -WorkingDirectory $dir -WindowStyle Hidden

Write-Host '  [2/2] 等待服务就绪...'
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $r = Invoke-RestMethod "$url/api/status" -TimeoutSec 2
        if ($r.ready) { $ok = $true; break }
    } catch { }
    Start-Sleep -Milliseconds 900
}

if (-not $ok) {
    Write-Host '  [!] 60 秒内没就绪。请手动运行：'
    Write-Host "      `"$py`" `"$dir\server.py`""
    Write-Host "  然后在浏览器打开 $url"
    Read-Host '  按回车键退出'
    exit 1
}

Start-Process $url
Write-Host "  浏览器已打开：$url"
exit 0
