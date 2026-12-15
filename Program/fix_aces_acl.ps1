# WT 改模工具 · 修复 aces.vromfs.bin 权限（管理员）
#
# 为什么需要它：游戏以管理员身份重建 aces 后，aces.vromfs.bin 的所有者/ACL 会变成只有管理员可写，
# 普通权限的工具就写不进去。装机时 aces 要**双写**两份：
#   client\aces.vromfs.bin
#   data\client-base\<版本>\aces.vromfs.bin
# 只要 base 那份写不进去，装机就会回滚并报「base aces 写不进去（权限）」。
#
# 用法：双击同目录的「修复aces权限.cmd」（那个 cmd 是纯 ASCII 薄壳，只负责调用本脚本）；
#       本脚本会自己请求管理员权限（UAC）。
# 可选参数：-DryRun（只显示要做什么，不执行）  -NoPause（结束不等待回车，供脚本化用）
param(
    [switch]$DryRun,
    [switch]$NoPause
)

$ErrorActionPreference = 'Continue'
$dir = $PSScriptRoot
$isAdmin = (New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

function Test-GameDir([string]$p) {
    if (-not $p) { return $false }
    return (Test-Path "${p}\client\aces.vromfs.bin")
}

# 与 start_cli.ps1 / start_web.ps1 同一套探测：盘符 + 最多 4 层 WarThunder*/WOP* 嵌套目录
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

function Find-Game {
    if ($env:WT_GAME -and (Test-GameDir $env:WT_GAME)) { return $env:WT_GAME }
    $cfgPath = Join-Path $dir 'config.json'
    $cfgGame = ''
    if (Test-Path $cfgPath) {
        try { $cfgGame = [string](Get-Content -Raw $cfgPath | ConvertFrom-Json).game_path } catch { $cfgGame = '' }
    }
    if ($cfgGame -and (Test-GameDir $cfgGame)) { return $cfgGame }
    foreach ($c in @($dir, (Split-Path -Parent $dir), (Split-Path -Parent (Split-Path -Parent $dir)))) {
        if (Test-GameDir $c) { return $c }
    }
    return (Find-GameOnDrives @('D', 'E', 'F', 'G', 'C', 'H', 'I'))
}

# base 那份 aces 的路径：优先清单 resourceBuild.baseAcesArchive，其次 client-base\<版本>，最后扫目录
function Get-BaseAcesPath([string]$g) {
    $m = $null
    $mp = Join-Path $g 'data\client-build.json'
    if (Test-Path $mp) {
        try { $m = Get-Content -Raw $mp | ConvertFrom-Json } catch { $m = $null }
    }
    $rel = ''
    if ($m -and $m.resourceBuild -and $m.resourceBuild.baseAcesArchive) {
        $rel = [string]$m.resourceBuild.baseAcesArchive
    }
    if ($rel) {
        $p = Join-Path $g ($rel -replace '/', '\')
        if (Test-Path $p) { return $p }
    }
    $ver = '2.61.0.11'
    if ($m -and $m.clientVersion) { $ver = [string]$m.clientVersion }
    $def = Join-Path $g "data\client-base\$ver\aces.vromfs.bin"
    if (Test-Path $def) { return $def }
    $cb = Join-Path $g 'data\client-base'
    if (Test-Path $cb) {
        $hit = Get-ChildItem -LiteralPath $cb -Directory -ErrorAction SilentlyContinue |
            ForEach-Object { Join-Path $_.FullName 'aces.vromfs.bin' } |
            Where-Object { Test-Path $_ } | Select-Object -First 1
        if ($hit) { return $hit }
    }
    return $def
}

Write-Host '============================================'
Write-Host '  WT 改模工具 · 修复 aces.vromfs.bin 权限'
Write-Host '============================================'

$g = Find-Game
if (-not $g) {
    Write-Host '  [!] 找不到游戏目录（WarThunderOffline）。已尝试：WT_GAME / config.json / 本目录与上级 / D..I 盘探测。'
    Write-Host '      请把本工具放在游戏目录里，或编辑 config.json 的 game_path。'
    Write-Host '[FAIL] game dir not found'
    if (-not $NoPause -and -not $env:WT_NONINTERACTIVE) { Read-Host '按回车键退出' }
    exit 1
}
$f1 = Join-Path $g 'client\aces.vromfs.bin'
$f2 = Get-BaseAcesPath $g
$hasF2 = Test-Path $f2
Write-Host "  游戏目录：$g"
Write-Host "  [1] client aces ：$f1"
Write-Host "  [2] base   aces ：$f2" + $(if ($hasF2) { '（存在）' } else { '（不存在，跳过）' })

if (-not (Test-Path $f1)) {
    Write-Host '  [!] 连 client\aces.vromfs.bin 都不存在 —— 游戏目录可能不对，或客户端还没装好。'
    Write-Host '[FAIL] client aces not found'
    if (-not $NoPause -and -not $env:WT_NONINTERACTIVE) { Read-Host '按回车键退出' }
    exit 1
}

# 管理员检查：本脚本会自己请求提权（UAC），失败就明确退出
if (-not $isAdmin) {
    Write-Host '  [!] 当前不是管理员，需要提权才能改文件所有者/ACL。'
    if ($DryRun) {
        Write-Host '  （-DryRun：跳过提权，只显示将要执行的命令）'
    } else {
        Write-Host '  正在请求管理员权限（UAC 弹窗请点「是」）...'
        try {
            $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"")
            if ($NoPause) { $argList += '-NoPause' }
            $p = Start-Process -FilePath 'powershell.exe' -ArgumentList $argList -Verb RunAs -Wait -PassThru
            if ($p -and $p.ExitCode -eq 0) {
                Write-Host '[OK] done (elevated)'
                exit 0
            }
            Write-Host '  [!] 提权后的脚本返回失败（可能需要点「是」或游戏目录不对）。'
        } catch {
            Write-Host ('  [!] 提权失败：' + $_.Exception.Message)
        }
        Write-Host '[FAIL] administrator rights required (right-click the .cmd -> Run as administrator)'
        if (-not $NoPause -and -not $env:WT_NONINTERACTIVE) { Read-Host '按回车键退出' }
        exit 1
    }
}

$targets = @($f1)
if ($hasF2) { $targets += $f2 }

# 只给这三类：Users/Authenticated Users 只读执行、管理员完全控制、当前登录用户可写。
# 全部用 SID 形式，避免 "域\用户名" 字符串在陌生机器上解析失败。
$sidUser = ([System.Security.Principal.WindowsIdentity]::GetCurrent()).User.Value

$fail = 0
$idx = 0
foreach ($f in $targets) {
    $idx++
    Write-Host ''
    Write-Host ("  [{0}/4] 取得所有者（管理员）：{1}" -f $idx, $f)
    $cmd = "takeown /f `"$f`" /a"
    if ($DryRun) { Write-Host ("        [dry] " + $cmd) }
    else {
        cmd /c $cmd 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Host '        [!] takeown 失败（继续：下面的授权仍会尝试）'; $fail++ }
    }

    # 关键：**不要再 /reset**！
    # 旧版先 /reset 再 /grant，只要 /grant 那一行失败（账户串无效/为空），继承来的
    # Users 读权限就被一起清掉 → 非管理员连读容器都读不了，服务启动直接 PermissionError。
    # 这里只「删除旧的过宽显式授权 + 追加最小授权」，完全不动继承。
    Write-Host ("  [{0}/4] 去掉过宽写权限（Authenticated Users 的 M，如果有）：{1}" -f $idx, $f)
    $cmd = "icacls `"$f`" /remove:g `"*S-1-5-11`""
    if ($DryRun) { Write-Host ("        [dry] " + $cmd) }
    else {
        cmd /c $cmd 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Host '        [i] 没有可删除的显式 Authenticated Users 授权（正常）' }
    }

    Write-Host ("  [{0}/4] 追加授权（逐条授权 + 读自检；不改继承、不 reset）：{1}" -f $idx, $f)
    # 先读后写：任何一条授权失败都不影响已有权限；全部逐条执行并检查退出码
    $grants = @("*S-1-5-32-545:(RX)", "*S-1-5-11:(M)", "*$($sidUser):(M)")
    $grantOk = $false
    foreach ($g in $grants) {
        $cmd = "icacls `"$f`" /grant `"$g`""
        if ($DryRun) { Write-Host ("        [dry] " + $cmd); $grantOk = $true; continue }
        cmd /c $cmd 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Host ("        [!] 授权失败：" + $g) }
    }
    if (-not $DryRun) {
        try { [System.IO.File]::Open($f, 'Open', 'Read', 'ReadWrite').Close(); $grantOk = $true }
        catch { $grantOk = $false }
    }
    # 兜底：追加授权后仍不可读 → takeown(/a) + /reset（恢复父目录继承）+ 重新逐条授权；每步后自检
    if (-not $DryRun -and -not $grantOk) {
        Write-Host ("  [{0}/4] 追加授权仍不可读 → 兜底 takeown + /reset + 重授权：{1}" -f $idx, $f)
        cmd /c "takeown /f `"$f`" /a" 2>&1 | Out-Null
        cmd /c "icacls `"$f`" /reset" 2>&1 | Out-Null
        try { [System.IO.File]::Open($f, 'Open', 'Read', 'ReadWrite').Close(); $grantOk = $true }
        catch {
            foreach ($g in $grants) { cmd /c "icacls `"$f`" /grant `"$g`"" 2>&1 | Out-Null }
            try { [System.IO.File]::Open($f, 'Open', 'Read', 'ReadWrite').Close(); $grantOk = $true } catch { $grantOk = $false }
        }
    }
    if (-not $DryRun -and -not $grantOk) { Write-Host '        [!] 修复后仍不可读（可能需要管理员）'; $fail++ }
}

Write-Host ''
if ($DryRun) {
    Write-Host '  当前权限（只读展示）：'
    foreach ($f in $targets) { Write-Host ("    --- " + $f); Write-Host '        [dry] icacls <file>' }
    Write-Host '  -DryRun 结束：以上命令没有真正执行。'
    Write-Host '[OK] dry-run'
    exit 0
}

Write-Host '  当前权限：'
foreach ($f in $targets) {
    Write-Host ("    --- " + $f)
    cmd /c "icacls `"$f`""
}

# 真实读取自检：ACL 改完必须「普通权限也能读」，否则服务仍然起不来（本次回归就是这么炸的）
Write-Host ''
Write-Host '  读取自检（用当前用户真实打开文件）：'
$readFail = 0
foreach ($f in $targets) {
    try {
        $fs = [System.IO.File]::Open($f, 'Open', 'Read', 'ReadWrite')
        $fs.Close()
        Write-Host ("    [OK] 可读：" + $f)
    } catch {
        Write-Host ("    [FAIL] 读不了：" + $f + " —— " + $_.Exception.Message)
        $readFail++
    }
}

Write-Host ''
if ($readFail -gt 0) {
    Write-Host ("  [!] 有 {0} 个文件当前用户读不了：说明 ACL 仍然不正确。" -f $readFail)
    Write-Host '      请右键「修复aces权限.cmd」→ 以管理员身份运行（当前用户与路径见上方输出）。'
    Write-Host '[FAIL] read check failed after ACL fix'
    if (-not $NoPause -and -not $env:WT_NONINTERACTIVE) { Read-Host '按回车键退出' }
    exit 1
}
if ($fail -gt 0) {
    Write-Host ("  [!] 有 {0} 条命令失败：请确认是以管理员身份运行；若仍失败，检查文件是否被游戏占用（先完全退出游戏）。" -f $fail)
    Write-Host '[FAIL] some icacls/takeown commands failed'
    if (-not $NoPause -and -not $env:WT_NONINTERACTIVE) { Read-Host '按回车键退出' }
    exit 1
}

Write-Host '  完成：普通权限现在也能读/写两份 aces.vromfs.bin 了（已通过读取自检）。'
Write-Host '  提示：之前装失败的客户端文件已自动回滚，重新点一次「安装」即可。'
Write-Host '[OK] aces/base ACLs fixed'
if (-not $NoPause -and -not $env:WT_NONINTERACTIVE) { Read-Host '按回车键退出' }
exit 0
