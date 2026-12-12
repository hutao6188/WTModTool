<#
.SYNOPSIS
  WTModTool 重构回归统一入口：7 个现有自测 + i18n 六语 + 全部 .py 语法编译。

.DESCRIPTION
  一条命令跑完 ARCH-CONTRACT §6 的回归门槛，汇总通过/失败/耗时，任一失败退出码非 0。

  用法：
    .\run_selftests.ps1                                  # 默认打玩家实例 8850（只读接口）
    .\run_selftests.ps1 -Base http://127.0.0.1:8851      # 打重构沙箱 8851
    .\run_selftests.ps1 -Base http://127.0.0.1:8851 -Quiet   # 只打印失败步骤
    .\run_selftests.ps1 -SkipI18n -SkipJs -FailFast

  说明：
  * -Base 可指向任意本机实例；selftest_api / selftest_tree / selftest_mesh 源码里写死
    8850，由 tools/run_selftests_http.py 在进程内把 loopback 请求重定向到 -Base，
    **不改 selftest 源码**；
  * selftest_roundtrip / selftest_loadout / selftest_avionics / selftest_js 是纯本地
    （import server / 读 web），不需要服务，但在仓库 Program 目录下跑；
  * py_compile 设 PYTHONPYCACHEPREFIX 到临时目录，避免往仓库写 __pycache__；
  * 项目 python 只用标准库，可用环境变量 WT_PYTHON 覆盖路径。

.NOTES
  退出码：0=全部通过 / 1=有失败 / 2=环境问题（找不到 python 或 Base 未就绪）
#>
param(
    [string]$Base = "http://127.0.0.1:8850",
    [switch]$SkipI18n,
    [switch]$SkipJs,
    [switch]$FailFast,
    [switch]$Quiet
)

$ErrorActionPreference = 'Continue'

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Base = $Base.TrimEnd('/')

# ---------------------------------------------------------------- 项目 python
$py = $env:WT_PYTHON
if (-not $py) {
    $py = 'F:\warrr\WarThunderOffline_0.9.5\WarThunderOffline\WarThunderOffline\runtime\python\python.exe'
}
if (-not (Test-Path -LiteralPath $py)) {
    Write-Host "[错误] 找不到项目 python：$py" -ForegroundColor Red
    Write-Host "       可用环境变量 WT_PYTHON 指定 python.exe 路径。" -ForegroundColor Yellow
    exit 2
}
$runner = Join-Path $here 'tools\run_selftests_http.py'

# ---------------------------------------------------------------- 临时目录
# 某些运行环境（受限沙箱 / 只读系统盘）不允许写系统 temp：把 TEMP/TMP 指到工作区内，
# 子进程（selftest_js 的 node 检查等）跟着用；同时设 WT_TMP 让 selftest_js 优先选它。
$ws = $null
try { $ws = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $here)) } catch { $ws = $null }
if ($ws -and (Test-Path -LiteralPath (Join-Path $ws 'team'))) {
    $tmpRoot = Join-Path $ws 'team\work\wtmodtool\refactor2\tmp'
} else {
    $tmpRoot = Join-Path $here '_selftest_tmp'
}
try {
    New-Item -ItemType Directory -Path $tmpRoot -Force | Out-Null
    $env:TEMP = $tmpRoot
    $env:TMP = $tmpRoot
    $env:WT_TMP = $tmpRoot
} catch {
    Write-Host ('[警告] 建不了工作区临时目录 ' + $tmpRoot + '，继续用系统 temp：' + $_.Exception.Message) -ForegroundColor Yellow
}
$env:PYTHONPYCACHEPREFIX = Join-Path $tmpRoot 'pycache'

$script:Results = New-Object System.Collections.ArrayList

function Show-Summary {
    Write-Host ''
    Write-Host ('=== 汇总（Base=' + $Base + '）===') -ForegroundColor Cyan
    foreach ($r in $script:Results) {
        if ($r.Pass) {
            $tag = '通过'
            $color = 'Green'
        } else {
            $tag = '失败'
            $color = 'Red'
        }
        $line = '  ' + $tag + '  ' + $r.Name.PadRight(38) + ('{0,7:N1}s' -f $r.Seconds) + '  exit=' + $r.Code
        Write-Host $line -ForegroundColor $color
    }
    $bad = @($script:Results | Where-Object { -not $_.Pass }).Count
    $sum = 0.0
    foreach ($r in $script:Results) { $sum += $r.Seconds }
    Write-Host ('总计 ' + $script:Results.Count + ' 项：通过 ' + ($script:Results.Count - $bad) + ' / 失败 ' + $bad + '，用时 ' + [math]::Round($sum, 1) + 's') `
        -ForegroundColor $(if ($bad -eq 0) { 'Green' } else { 'Red' })
}

function Invoke-Native {
    param(
        [string]$Name,
        [string]$Exe,
        [string[]]$ArgList = @()
    )
    Write-Host ''
    Write-Host ('=== [步骤] ' + $Name) -ForegroundColor Cyan
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $lines = @()
    $code = 900
    try {
        $lines = & $Exe @ArgList 2>&1 | ForEach-Object { "$_" }
        $code = $LASTEXITCODE
        if ($null -eq $code) { $code = 0 }
    } catch {
        $lines = @("$($_.Exception.Message)")
        $code = 900
    }
    $sw.Stop()
    $secs = [math]::Round($sw.Elapsed.TotalSeconds, 1)
    # ---- 子进程"假通过"硬约束 ----
    # 有的自测会把 node / python 子进程的错误吞掉、自己仍然 exit 0（历史事故：
    # selftest_tree 的 node harness 抛 ReferenceError 但脚本没检查返回码 → 步骤报通过）。
    # 这里统一兜底：只要输出里出现这些错误关键字，即使退出码 0 也判 FAIL。
    $errPattern = 'ReferenceError|SyntaxError|Traceback|Error:|ERROR:'
    $joined = ($lines -join "`n")
    $errHit = $joined -match $errPattern
    $pass = (($code -eq 0) -and (-not $errHit))
    if ($errHit -and ($code -eq 0)) {
        Write-Host '  [判红] 退出码 0，但输出里出现错误关键字（子进程可能崩了但没传出来）：' -ForegroundColor Red
        foreach ($ln in $lines) {
            if ($ln -match $errPattern) { Write-Host ('    ! ' + $ln) -ForegroundColor Red }
        }
    }
    if (-not $Quiet -or -not $pass) {
        foreach ($ln in $lines) { Write-Host $ln }
    } else {
        Write-Host ('  （-Quiet：通过，输出 ' + $lines.Count + ' 行已折叠）') -ForegroundColor DarkGray
    }
    if (-not $pass) {
        if ($Quiet) {
            Write-Host '  （失败，输出最后 25 行）' -ForegroundColor Yellow
            foreach ($ln in ($lines | Select-Object -Last 25)) { Write-Host $ln }
        }
        Write-Host ('  [失败] ' + $Name + '  退出码 ' + $code + '  ' + $secs + 's') -ForegroundColor Red
    } else {
        Write-Host ('  [通过] ' + $Name + '  ' + $secs + 's') -ForegroundColor Green
    }
    [void]$script:Results.Add([pscustomobject]@{
            Name = $Name; Pass = $pass; Code = $code; Seconds = $secs
        })
    if (-not $pass -and $FailFast) {
        Show-Summary
        exit 1
    }
}

# ---------------------------------------------------------------- 0) Base 预检
Write-Host ('=== WTModTool 回归统一入口 ===') -ForegroundColor Cyan
Write-Host ('仓库目录：' + $here)
Write-Host ('目标实例：' + $Base)
Write-Host ('项目 python：' + $py)

$status = $null
try {
    $status = Invoke-RestMethod -Uri ($Base + '/api/status') -TimeoutSec 15
} catch {
    $status = $null
}
if ($null -eq $status) {
    Write-Host ''
    Write-Host ('[错误] ' + $Base + '/api/status 连不上——先把服务起起来：') -ForegroundColor Red
    Write-Host '       沙箱：python tools\sandbox.py start    （端口 8851）' -ForegroundColor Yellow
    Write-Host '       玩家：& "$env:LOCALAPPDATA\WTModTool\Program\start_web.ps1" -NoBrowser' -ForegroundColor Yellow
    exit 2
}
if (-not $status.ready) {
    Write-Host ''
    Write-Host ('[错误] ' + $Base + ' 未就绪（ready=false，error=' + $status.error + '），等它 boot 完再跑。') -ForegroundColor Red
    exit 2
}
Write-Host ('实例就绪：' + $status.units + ' 台载具，work 根 ' + $status.work + '，版本 ' + $status.version) -ForegroundColor DarkGray

Push-Location -LiteralPath $here
try {
    # ------------------------------------------------------------ 1~7) 现有 7 个自测
    Invoke-Native -Name 'selftest_api（HTTP）' -Exe $py -ArgList @(
        '-B', '-X', 'utf8', $runner, $Base, (Join-Path $here 'selftest_api.py'))

    Invoke-Native -Name 'selftest_tree（HTTP）' -Exe $py -ArgList @(
        '-B', '-X', 'utf8', $runner, $Base, (Join-Path $here 'selftest_tree.py'))

    Invoke-Native -Name 'selftest_roundtrip（本地）' -Exe $py -ArgList @(
        '-B', '-X', 'utf8', (Join-Path $here 'selftest_roundtrip.py'))

    Invoke-Native -Name 'selftest_loadout（本地）' -Exe $py -ArgList @(
        '-B', '-X', 'utf8', (Join-Path $here 'selftest_loadout.py'))

    Invoke-Native -Name 'selftest_avionics（本地）' -Exe $py -ArgList @(
        '-B', '-X', 'utf8', (Join-Path $here 'selftest_avionics.py'))

    Invoke-Native -Name 'selftest_mesh（HTTP）' -Exe $py -ArgList @(
        '-B', '-X', 'utf8', $runner, $Base, (Join-Path $here 'selftest_mesh.py'))

    if ($SkipJs) {
        Write-Host ''
        Write-Host '=== [步骤] selftest_js（已按 -SkipJs 跳过）' -ForegroundColor DarkGray
    } else {
        Invoke-Native -Name 'selftest_js（本地，node 自动查找）' -Exe $py -ArgList @(
            '-B', '-X', 'utf8', (Join-Path $here 'selftest_js.py'))
    }

    # ------------------------------------------------------------ 8) i18n 六语
    if ($SkipI18n) {
        Write-Host ''
        Write-Host '=== [步骤] check_i18n --strict（已按 -SkipI18n 跳过）' -ForegroundColor DarkGray
    } else {
        Invoke-Native -Name 'check_i18n --strict（六语）' -Exe $py -ArgList @(
            '-B', '-X', 'utf8', (Join-Path $here 'tools\check_i18n.py'), '--strict')
    }

    # ------------------------------------------------------------ 9) 全部 .py 语法
    $env:PYTHONPYCACHEPREFIX = Join-Path $tmpRoot 'pycache'
    $pyFiles = @()
    $pyFiles += @(Get-ChildItem -LiteralPath $here -Filter *.py -File -ErrorAction SilentlyContinue |
            Sort-Object Name | ForEach-Object { $_.FullName })
    foreach ($d in @('tools', 'app', 'webapi')) {
        $dir = Join-Path $here $d
        if (Test-Path -LiteralPath $dir) {
            $pyFiles += @(Get-ChildItem -LiteralPath $dir -Filter *.py -File -Recurse -ErrorAction SilentlyContinue |
                    Where-Object { $_.FullName -notmatch '__pycache__' } |
                    Sort-Object FullName | ForEach-Object { $_.FullName })
        }
    }
    $compileArgs = @('-B', '-X', 'utf8', '-m', 'py_compile') + $pyFiles
    Invoke-Native -Name ('py_compile（' + $pyFiles.Count + ' 个 .py）') -Exe $py -ArgList $compileArgs

    # ------------------------------------------------------------ 10) 架构守护（R4）
    # 分层/同层受控 DAG 的 6 条硬规则 + 文件预算（豁免清单在 tools/check_arch.py 里显式列出）。
    Invoke-Native -Name 'check_arch --tree --enforce（架构/预算）' -Exe $py -ArgList @(
        '-B', '-X', 'utf8', (Join-Path $here 'tools\check_arch.py'), '--tree', '--enforce')
} finally {
    Pop-Location
}

Show-Summary
$bad = @($script:Results | Where-Object { -not $_.Pass }).Count
if ($bad -gt 0) { exit 1 }
exit 0
