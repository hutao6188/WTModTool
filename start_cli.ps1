﻿# WT 改模工具（命令行）启动器
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$tool = Join-Path $dir 'wtlib.py'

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

$g = Find-Game
$py = $null
if ($g -and (Test-Path $g)) {
    $candidate = Join-Path $g 'runtime\python\python.exe'
    if (Test-Path $candidate) { $py = $candidate }
}

if (-not $py) {
    Write-Host '  找不到游戏目录（WarThunderOffline）。'
    Write-Host '  请编辑本目录的 config.json 填 game_path，例如 {"game_path": "F:\\WarThunderOffline"}'
    Read-Host '  按回车键退出'
    exit 1
}

while ($true) {
    Clear-Host
    Write-Host '============================================'
    Write-Host '  WT 改模工具 (战雷离线版)'
    Write-Host '============================================'
    Write-Host '  注意：先完全关闭游戏！'
    Write-Host ''
    Write-Host '  [1] 查看某台坦克的现状（马力/转速/装甲）'
    Write-Host '  [2] 改坦克马力（自动装机）'
    Write-Host '  [3] 打包自检（不动游戏文件）'
    Write-Host '  [0] 退出'
    Write-Host ''
    $choice = Read-Host '请选择'

    switch ($choice) {
        '1' {
            Clear-Host
            Write-Host '示例载具ID：'
            Write-Host '  germ_pzkpfw_vi_ausf_b_tiger_iih'
            Write-Host '  germ_pzkpfw_vi_ausf_b_tiger_iip'
            Write-Host ''
            $unit = Read-Host '输入载具ID'
            & $py $tool read $unit
            Read-Host '按回车返回'
        }
        '2' {
            Clear-Host
            Write-Host '示例载具ID：'
            Write-Host '  germ_pzkpfw_vi_ausf_b_tiger_iih'
            Write-Host ''
            $unit = Read-Host '输入载具ID'
            $val = Read-Host '输入马力（原版虎王 700）'
            $rpm = Read-Host '输入转速（留空则不改，如 10000）'
            if ([string]::IsNullOrWhiteSpace($rpm)) {
                & $py $tool hp $unit $val
            } else {
                & $py $tool hp $unit $val $rpm
            }
            Read-Host '按回车返回'
        }
        '3' {
            Clear-Host
            Write-Host '正在解包+重打包自检，约需 4 分钟...'
            & $py $tool digest
            Read-Host '按回车返回'
        }
        '0' { exit 0 }
    }
}
