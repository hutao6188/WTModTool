﻿# WT 改模工具（网页版）启动器
# 检测游戏 python → 端口配置（手动/自动）→ 启动服务 → 等就绪 → 打开浏览器
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$cfgPath = Join-Path $dir 'config.json'

function Get-Config {
    $c = @{}
    if (Test-Path $cfgPath) {
        try {
            $j = Get-Content -Raw $cfgPath | ConvertFrom-Json
            if ($j) { $j.PSObject.Properties | ForEach-Object { $c[$_.Name] = $_.Value } }
        } catch { }
    }
    return $c
}

function Save-Config($c) {
    ($c | ConvertTo-Json) | Set-Content -Path $cfgPath -Encoding UTF8
}

function Find-FreePort {
    for ($p = 8850; $p -lt 8900; $p++) {
        if (-not (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue)) { return $p }
    }
    return 8850
}

function Find-Game {
    $g = $env:WT_GAME
    if (-not $g) {
        $c = Get-Config
        if ($c.game_path) { $g = $c.game_path }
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

$cfg = Get-Config

# ---- 游戏目录 ----
$g = Find-Game
if (-not $g -or -not (Test-Path (Join-Path $g 'client\aces.vromfs.bin'))) {
    Write-Host '  [!] 找不到游戏目录（WarThunderOffline）。'
    $inputPath = (Read-Host '  请输入游戏根目录（目录下应存在 client\aces.vromfs.bin）' -replace '"','').Trim()
    if ($inputPath -and (Test-Path (Join-Path $inputPath 'client\aces.vromfs.bin'))) {
        $g = $inputPath
        $cfg.game_path = $g
        Save-Config $cfg
        Write-Host "  已保存游戏目录：$g"
    }
}

$py = $null
if ($g -and (Test-Path $g)) {
    $candidate = Join-Path $g 'runtime\python\python.exe'
    if (Test-Path $candidate) { $py = $candidate }
}
if (-not $py) {
    Write-Host '  [!] 找不到游戏目录或 runtime\python\python.exe。'
    Read-Host '  按回车键退出'
    exit 1
}

# ---- 端口：手动配置 / 自动配置 ----
$port = $cfg.port
if ($port -is [int] -or ("$port" -match '^\d+$')) {
    $port = [int]$port
}
elseif ("$port" -eq 'auto') {
    $port = Find-FreePort
}
else {
    # 默认固定 8850（快捷方式双击时没有交互窗口，不能 Read-Host）
    $port = 8850
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        $port = Find-FreePort
    }
    $cfg.port = $port
    Save-Config $cfg
}
$url = "http://127.0.0.1:$port"

# 已经在跑？直接开浏览器
try {
    $r = Invoke-RestMethod "$url/api/status" -TimeoutSec 2
    if ($r.ready) {
        Write-Host "  检测到服务已在运行（端口 $port），直接打开浏览器。"
        Start-Process $url
        exit 0
    }
} catch { }

Write-Host "  [1/2] 启动服务（端口 $port，独立进程，隐藏窗口）..."
$env:WT_PORT = "$port"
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
