# WT 改模工具（网页版）启动器
# 检测游戏 python → 端口配置（手动/自动）→ 启动服务 → 等就绪 → 打开浏览器
#
# 玩家实测反馈修的两个坑：
#   ① 配置里的 game_path 无效时（出厂默认 F:\WarThunderOffline，玩家装在 D:）旧代码
#      不校验存在性就进 Read-Host，双击场景等于卡死 → 现在无效就继续自动探测。
#   ② 旧代码用 Start-Process $url 依赖系统默认浏览器关联（玩家机器上关联指向已卸载的
#      夸克 → 静默失败，服务起来了但没页面）→ 现在直接探测 Chrome/Edge 可执行文件，
#      都不行才回退默认关联，并把 URL 打在控制台 + 写日志，绝不再"静默成功"。
# 参数：-NoBrowser 不打开浏览器（自动化/自测用）；-NoPause 不等待按键（自动化/自测用）
param(
    [switch]$NoBrowser,
    [switch]$NoPause
)
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot
$cfgPath = Join-Path $dir 'config.json'
$logPath = Join-Path $dir '_start_web.log'

# 暂停等待（-NoPause 时直接返回，供自动化调用）
function Wait-Key([int]$sec = 300) {
    if ($NoPause) { return }
    $null = Read-HostTimeout '按回车键退出' $sec
}

function Write-Log([string]$msg) {
    # 给"服务起了但没页面"这类问题留证据，玩家可以直接把这个文件发回来
    try {
        $line = ('{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg)
        [System.IO.File]::AppendAllText($logPath, $line + [Environment]::NewLine,
                                        (New-Object System.Text.UTF8Encoding($false)))
    } catch { }
}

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

# 有交互窗口才允许 Read-Host：双击快捷方式 / 被别的程序带 stdio 启动时不要卡住。
function Test-Interactive {
    if ($env:WT_NONINTERACTIVE -eq '1') { return $false }
    try { return (-not [Console]::IsInputRedirected) } catch { return $false }
}

# 带超时的输入（外部环境不响应时不会永久阻塞）
function Read-HostTimeout([string]$prompt, [int]$seconds = 45) {
    if (-not (Test-Interactive)) { return $null }
    Write-Host -NoNewline ("  {0}（{1} 秒内不输入就自动跳过）: " -f $prompt, $seconds)
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $buf = ''
    while ($sw.Elapsed.TotalSeconds -lt $seconds) {
        try { $hasKey = [Console]::KeyAvailable } catch { Write-Host ''; return $null }
        if ($hasKey) {
            $k = [Console]::ReadKey($true)
            if ($k.Key -eq 'Enter') { Write-Host ''; return $buf }
            elseif ($k.Key -eq 'Backspace') {
                if ($buf.Length -gt 0) {
                    $buf = $buf.Substring(0, $buf.Length - 1)
                    Write-Host -NoNewline "`b `b"
                }
            } elseif ($k.Key -eq 'Escape') { Write-Host ''; return $null }
            else { $buf += $k.KeyChar; Write-Host -NoNewline $k.KeyChar }
        } else {
            Start-Sleep -Milliseconds 100
        }
    }
    Write-Host ''
    return $null
}

function Test-GameDir([string]$p) {
    if (-not $p) { return $false }
    # 先拼字符串再 Test-Path：盘符不存在时 Join-Path 会抛 DriveNotFoundException
    # （和 start_cli.ps1 同类问题），Test-Path 只返回 False。
    return (Test-Path "${p}\client\aces.vromfs.bin")
}

# 在若干盘符里找游戏：<盘>:\WarThunderOffline，以及**嵌套**在 WarThunder*/WOP* 目录里的。
# 玩家实测路径：D:\WarThunderOffline_0.9.5\WarThunderOffline.7z\WarThunderOffline（三层），
# 旧代码只看盘符下一层，探测不到 → 必须递归（限 4 层，只沿名字像游戏的目录往下走，够快）。
function Find-GameOnDrives([string[]]$drives) {
    foreach ($d in $drives) {
        $root = "${d}:\"
        if (-not (Test-Path $root)) { continue }
        $plain = "${d}:\WarThunderOffline"
        if (Test-GameDir $plain) { return @{ path = $plain; from = "自动探测 $root" } }
        $queue = New-Object System.Collections.Queue
        Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like '*WarThunder*' -or $_.Name -like '*WOP*' -or $_.Name -like '*War_Thunder*' } |
            ForEach-Object { $queue.Enqueue([pscustomobject]@{ Path = $_.FullName; Depth = 1 }) }
        while ($queue.Count -gt 0) {
            $item = $queue.Dequeue()
            if (Test-GameDir $item.Path) { return @{ path = $item.Path; from = "自动探测 $root（嵌套 $($item.Depth) 层）" } }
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

function Find-Game([hashtable]$cfg) {
    # 0) 权威探测：gameloc.py --json（Python 侧唯一实现）
    $viaPy = Resolve-GameViaPython
    if ($viaPy) { return $viaPy }
    # 以下为旧 PS 探测（仅在 python 不可用时兜底；两套逻辑保持结果一致）
    # 1) 环境变量（老用户/脚本用法保留）
    if ($env:WT_GAME -and (Test-GameDir $env:WT_GAME)) { return @{ path = $env:WT_GAME; from = 'WT_GAME' } }
    if ($env:WT_GAME) { Write-Host "  [!] 环境变量 WT_GAME=$env:WT_GAME 里没有 client\aces.vromfs.bin，忽略" }
    # 2) 配置文件 —— 必须先校验有效性，无效就继续探测（旧代码只判非空，玩家装在 D: 就卡死）
    $cfgPathVal = [string]$cfg.game_path
    if ($cfgPathVal) {
        if (Test-GameDir $cfgPathVal) { return @{ path = $cfgPathVal; from = 'config' } }
        Write-Host "  [!] config.json 里的游戏目录无效：$cfgPathVal（下面没有 client\aces.vromfs.bin），继续自动探测"
        Write-Log "config game_path 无效：$cfgPathVal"
    }
    # 3) 工具自己所在目录及其上级（有人把工具解压进游戏目录里）
    foreach ($cand in @($dir, (Split-Path -Parent $dir), (Split-Path -Parent (Split-Path -Parent $dir)))) {
        if (Test-GameDir $cand) { return @{ path = $cand; from = '工具目录' } }
    }
    # 4) 盘符探测（含嵌套目录）
    return (Find-GameOnDrives @('D', 'E', 'F', 'G', 'C', 'H', 'I'))
}

# 打开浏览器：先找 Chrome/Edge 的可执行文件（默认浏览器关联可能指向已卸载的夸克）
function Open-UI([string]$u) {
    $cands = @(
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
        "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe",
        "$env:ProgramFiles\Mozilla Firefox\firefox.exe",
        "${env:ProgramFiles(x86)}\Mozilla Firefox\firefox.exe"
    )
    foreach ($b in $cands) {
        if ($b -and (Test-Path $b)) {
            try {
                Start-Process -FilePath $b -ArgumentList '--no-first-run', '--no-default-browser-check', $u
                Write-Log "浏览器：$b 打开 $u"
                return $true
            } catch {
                Write-Host "  [!] 用 $b 打开失败：$($_.Exception.Message)"
                Write-Log "打开失败 $b : $($_.Exception.Message)"
            }
        }
    }
    # 回退：系统默认关联（关联坏了会静默失败，所以下面还要核对结果）
    try {
        Start-Process $u
        Write-Log "浏览器：系统默认关联打开 $u"
        return $true
    } catch {
        Write-Host "  [!] 系统默认浏览器也打不开：$($_.Exception.Message)"
        Write-Log "默认关联打开失败：$($_.Exception.Message)"
    }
    return $false
}

# 打不开浏览器时：把 URL 明明白白打出来并留住窗口（旧代码这时静默退出，玩家以为没启动）
function Show-ManualOpen([string]$u) {
    Write-Host ''
    Write-Host '  ------------------------------------------------------------'
    Write-Host '  没能自动打开浏览器。请手动在浏览器里打开这个地址：'
    Write-Host ''
    Write-Host "      $u"
    Write-Host ''
    Write-Host '  （把上面的地址复制到浏览器地址栏即可；服务已经在运行，别关这个窗口）'
    Write-Host '  ------------------------------------------------------------'
    Wait-Key 300
}

Write-Host '============================================================'
Write-Host '  WT 改模工具（网页版）'
Write-Host '============================================================'
Write-Host '  安装前请完全退出游戏（aces.exe 会锁住文件）。'
Write-Host ''

$cfg = Get-Config

# ---- 游戏目录：先校验配置，再自动探测，最后才问人
$script:pyHint = $null
if ($env:WT_GAME -and (Test-Path "$env:WT_GAME\runtime\python\python.exe")) { $script:pyHint = "$env:WT_GAME\runtime\python\python.exe" }
foreach ($d in @('F','E','D','G','C','H','I')) { if (-not $script:pyHint) { $pp = "$($d):\WarThunderOffline\runtime\python\python.exe"; if (Test-Path $pp) { $script:pyHint = $pp } } }
$found = Find-Game $cfg
$g = if ($found) { $found.path } else { $null }
if ($found) {
    Write-Host "  游戏目录：$g（来源：$($found.from)）"
    if ("$g" -ne [string]$cfg.game_path) {
        $cfg.game_path = $g
        try { Save-Config $cfg; Write-Host '  已把游戏目录写回 config.json' } catch { Write-Log "写 config.json 失败：$($_.Exception.Message)" }
    }
} else {
    Write-Host '  [!] 自动探测没找到 WarThunderOffline（需要目录下有 client\aces.vromfs.bin）。'
    if ($NoPause) { $inputPath = '' } else { $inputPath = Read-HostTimeout '请输入游戏根目录（直接回车=退出）' 45 }
    if ($inputPath) {
        $inputPath = $inputPath.Trim('"', ' ', "'")
        if (Test-GameDir $inputPath) {
            $g = $inputPath
            $cfg.game_path = $g
            try { Save-Config $cfg; Write-Host "  已保存游戏目录：$g" } catch { }
        } else {
            Write-Host "  [!] 这个目录里没有 client\aces.vromfs.bin：$inputPath"
        }
    }
    if (-not $g) {
        Write-Host ''
        Write-Host '  找不到游戏目录，无法定位 runtime\python\python.exe。'
        Write-Host '  已尝试：环境变量 WT_GAME、config.json、本工具目录与上级目录、'
        Write-Host '          D/E/F/G/C/H/I 盘符下的 WarThunderOffline 以及最多 4 层 WarThunder*/WOP* 嵌套目录。'
        Write-Host '  解决（任选）：'
        Write-Host '    1) 把游戏装到 <盘符>:\WarThunderOffline；'
        Write-Host '    2) 或编辑工具目录下的 config.json，直接写真实路径（注意双反斜杠）：'
        Write-Host '       { "game_path": "D:\\WarThunderOffline_0.9.5\\WarThunderOffline.7z\\WarThunderOffline", "port": 8850 }'
        Write-Host '    3) 或先设环境变量 WT_GAME 指向游戏根目录再启动。'
        Write-Log '找不到游戏目录，退出'
        Wait-Key 120
        exit 1
    }
}

$py = $null
if ($g -and (Test-Path $g)) {
    $candidate = Join-Path $g 'runtime\python\python.exe'
    if (Test-Path $candidate) { $py = $candidate }
}
if (-not $py) {
    Write-Host "  [!] 找不到 $g\runtime\python\python.exe。"
    Write-Host '      （游戏目录对，但游戏自带的 Python 运行时缺失或被删）'
    Write-Log "找不到 runtime python：$g"
    Wait-Key 120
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
    $cfg.port = $port
    try { Save-Config $cfg } catch { }
}
# 端口被**别的程序**占用（不是本工具）时自动换空闲端口：
# 否则 server.py 绑不上，用户要干等 60 秒才看到失败。
$portIsOurs = $false
try { $null = Invoke-RestMethod "http://127.0.0.1:$port/api/status" -TimeoutSec 2; $portIsOurs = $true } catch { }
if (-not $portIsOurs -and (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
    $free = Find-FreePort
    Write-Host "  [!] 端口 $port 被其它程序占用，本次改用 $free（并写回 config.json）"
    Write-Log "端口 $port 被占用，改用 $free"
    $port = $free
    $cfg.port = $port
    try { Save-Config $cfg } catch { }
}
$url = "http://127.0.0.1:$port"

# 已经在跑？直接开浏览器
try {
    $r = Invoke-RestMethod "$url/api/status" -TimeoutSec 2
    if ($r.ready) {
        Write-Host "  检测到服务已在运行（端口 $port），直接打开浏览器。"
        Write-Log "服务已在运行：$url"
        if ($NoBrowser) { Write-Host ("  已跳过打开浏览器（-NoBrowser）：" + $url) }
        elseif (-not (Open-UI $url)) { Show-ManualOpen $url }
        exit 0
    }
} catch { }

Write-Host "  [1/2] 启动服务（端口 $port，独立进程，隐藏窗口）..."
$env:WT_PORT = "$port"
# P0-3：强制 Python 用 UTF-8 的标准流（不写 -X utf8 时的兜底）。
# 隐藏窗口 + stdout 重定向时系统代码页是 GBK，日志里出现 `▀`(U+2580) 这类字符会让
# print 抛 UnicodeEncodeError → boot 线程死 → 永远 ready:false。server.py 里还有一层
# reconfigure + note() 兜底，这里是第二道。
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
Start-Process -FilePath $py -ArgumentList 'server.py' -WorkingDirectory $dir -WindowStyle Hidden
Write-Log "启动服务：$py server.py（端口 $port，PYTHONUTF8=1）"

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
    # P2-6：把 /api/status 的 error 字段显示出来，别只说「未就绪」
    $why = ''
    try { $s = Invoke-RestMethod "$url/api/status" -TimeoutSec 3; if ($s -and $s.error) { $why = [string]$s.error } } catch { }
    if ($why) {
        Write-Host '  [!] 60 秒内没就绪。服务端报告的原因：'
        Write-Host ('      ' + $why)
    } else {
        Write-Host '  [!] 60 秒内没就绪（服务端没给出原因，可能是启动就崩了，看看工具目录 _server_errors.log / logs\server.log）。请手动运行：'
    }
    Write-Host "      `"$py`" `"$dir\server.py`""
    Write-Host "  然后在浏览器打开 $url"
    Write-Log '60 秒内没就绪，退出'
    Wait-Key 180
    exit 1
}

if ($NoBrowser) { Write-Host ("  已跳过打开浏览器（-NoBrowser）：" + $url) }
        elseif (-not (Open-UI $url)) { Show-ManualOpen $url }
else { Write-Host "  浏览器已打开：$url"; Write-Host ("[OK] URL: " + $url) }
Write-Log "就绪：$url"
exit 0
