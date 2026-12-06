# WT 改模工具（命令行）启动器
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$tool = Join-Path $dir 'wtlib.py'

# 判定游戏目录：标准是 <目录>/client/aces.vromfs.bin
# 注意：**先拼字符串再 Test-Path**。盘符不存在时 Join-Path 会抛 DriveNotFoundException
# （脚本顶部是 Stop，整个脚本就死了 —— 没有 F:/G: 盘的机器命令行版 100% 起不来），
# 而 Test-Path 对不存在的盘符只返回 False。
function Test-GameDir([string]$p) {
    if (-not $p) { return $false }
    return (Test-Path "${p}\client\aces.vromfs.bin")
}

# 在若干盘符里找游戏：<盘>:\WarThunderOffline，以及嵌套在 WarThunder*/WOP* 目录里的
# （玩家实测：D:\WarThunderOffline_0.9.5\WarThunderOffline.7z\WarThunderOffline，两层嵌套）
function Find-GameOnDrives([string[]]$drives) {
    foreach ($d in $drives) {
        $root = "${d}:\"
        if (-not (Test-Path $root)) { continue }
        $plain = "${d}:\WarThunderOffline"
        if (Test-GameDir $plain) { return $plain }
        $queue = New-Object System.Collections.Queue
        Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like '*WarThunder*' -or $_.Name -like '*WOP*' -or $_.Name -like '*War_Thunder*' } |
            ForEach-Object { $queue.Enqueue([pscustomobject]@{ Path = $_.FullName; Depth = 1 }) }
        while ($queue.Count -gt 0) {
            $item = $queue.Dequeue()
            if (Test-GameDir $item.Path) { return $item.Path }
            if ($item.Depth -ge 4) { continue }
            Get-ChildItem -LiteralPath $item.Path -Directory -Force -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -like '*WarThunder*' -or $_.Name -like '*WOP*' -or $_.Name -like '*War_Thunder*' } |
                ForEach-Object { $queue.Enqueue([pscustomobject]@{ Path = $_.FullName; Depth = ($item.Depth + 1) }) }
        }
    }
    return $null
}

function Resolve-GameViaPython {
    # P1-7：游戏目录只在 gameloc.py 里实现一次（含 D~I 盘 + 嵌套目录 + config/env），
    # 这里调用它的 CLI 拿 JSON，不再维护第二份盘符探测逻辑。
    # 需要一个 python 才能跑它：先用 $py 候选，再退回 PATH 里的 python。
    foreach ($cand in @($script:pyHint, (Get-Command python.exe -ErrorAction SilentlyContinue).Source,
                        (Get-Command python -ErrorAction SilentlyContinue).Source)) {
        if (-not $cand -or -not (Test-Path $cand)) { continue }
        try {
            $out = & $cand "$dir\gameloc.py" --json 2>$null
            $obj = ($out | Out-String).Trim() | ConvertFrom-Json
            if ($obj -and $obj.ok -and $obj.game) {
                return @{ path = [string]$obj.game; from = ("python:" + [string]$obj.source) }
            }
        } catch { }
    }
    return $null
}

function Find-Game {
    # 0) 权威探测：gameloc.py --json（Python 侧唯一实现；下面 PS 探测只兜底）
    $script:pyHint = $null
    if ($env:WT_GAME) { $pp0 = Join-Path $env:WT_GAME "runtime\python\python.exe"; if (Test-Path $pp0) { $script:pyHint = $pp0 } }
    foreach ($drv in @("F","E","D","G","C","H","I")) {
        if (-not $script:pyHint) {
            $pp = "${drv}:\WarThunderOffline\runtime\python\python.exe"
            if (Test-Path $pp) { $script:pyHint = $pp }
        }
    }
    $viaPy = Resolve-GameViaPython
    if ($viaPy) { return $viaPy.path }
    # 以下为旧 PS 探测（仅在 python 不可用时兜底，结果与 Python 版一致）
    # 1) 环境变量
    if ($env:WT_GAME) {
        if (Test-GameDir $env:WT_GAME) { return $env:WT_GAME }
        Write-Host "  [!] 环境变量 WT_GAME=$env:WT_GAME 无效（缺少 client\aces.vromfs.bin），忽略"
    }
    # 2) config.json（无效就继续探测，不要直接报错退出）
    $cfgPath = Join-Path $dir 'config.json'
    $cfgGame = ''
    if (Test-Path $cfgPath) {
        try { $cfgGame = [string](Get-Content -Raw $cfgPath | ConvertFrom-Json).game_path } catch { $cfgGame = '' }
    }
    if ($cfgGame -and (Test-GameDir $cfgGame)) { return $cfgGame }
    if ($cfgGame) { Write-Host "  [!] config.json 的 game_path 无效：$cfgGame，继续自动探测…" }
    # 3) 工具目录 / 上级（有人把工具解压进游戏目录）
    foreach ($c in @($dir, (Split-Path -Parent $dir), (Split-Path -Parent (Split-Path -Parent $dir)))) {
        if (Test-GameDir $c) { return $c }
    }
    # 4) 盘符探测
    return (Find-GameOnDrives @('D', 'E', 'F', 'G', 'C', 'H', 'I'))
}

# 找到的游戏目录写回 config.json，这样 wtlib/gameloc（读 config）也能拿到同一份
function Save-GamePath([string]$g) {
    if (-not $g) { return }
    $cfgPath = Join-Path $dir 'config.json'
    $cfg = @{}
    if (Test-Path $cfgPath) {
        try {
            $j = Get-Content -Raw $cfgPath | ConvertFrom-Json
            if ($j) { $j.PSObject.Properties | ForEach-Object { $cfg[$_.Name] = $_.Value } }
        } catch { }
    }
    if ([string]$cfg['game_path'] -eq $g) { return }
    $cfg['game_path'] = $g
    if (-not $cfg.ContainsKey('port')) { $cfg['port'] = 8850 }
    try { ($cfg | ConvertTo-Json) | Set-Content -Path $cfgPath -Encoding UTF8 } catch { }
}

$g = Find-Game
$py = $null
if ($g -and (Test-Path $g)) {
    $candidate = Join-Path $g 'runtime\python\python.exe'
    if (Test-Path $candidate) { $py = $candidate }
}

if (-not $py) {
    Write-Host '  找不到游戏目录（WarThunderOffline）。'
    Write-Host '  判定标准：目录下存在 client\aces.vromfs.bin。'
    Write-Host '  已尝试：环境变量 WT_GAME、config.json、本目录/上级目录、D/E/F/G/C/H/I 盘的两层嵌套目录。'
    Write-Host '  解决：把游戏装到 <盘符>:\WarThunderOffline，或编辑本目录的 config.json：'
    Write-Host '        { "game_path": "D:\\WarThunderOffline", "port": 8850 }'
    if (-not $env:WT_NONINTERACTIVE) { Read-Host '  按回车键退出' }
    exit 1
}
if (-not (Test-Path (Join-Path $g 'runtime\python\python.exe'))) {
    Write-Host "  [!] 游戏目录是 $g，但里面没有 runtime\python\python.exe（游戏自带的 Python 运行时缺失）"
    if (-not $env:WT_NONINTERACTIVE) { Read-Host '  按回车键退出' }
    exit 1
}
Save-GamePath $g
Write-Host "  游戏目录：$g"
Write-Host ("[OK] game dir: " + $g)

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
