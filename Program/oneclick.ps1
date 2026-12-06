# WT 改模工具 · 一键启动
# 双击入口「一键启动.bat」→ 本脚本：
#   ① 检测工具是否完整（没装/缺 web\index.html → 先走 install.ps1 安装）
#   ② 安装完（或本来就完整）→ 交给 start_web.ps1 启动
#      （游戏目录探测/写回 config、端口选择、已在跑就只开浏览器、起服务、等就绪、开浏览器，
#        这些逻辑全部复用 start_web.ps1，不在本脚本里重复实现）
#   ③ 任何一步失败 → 明确错误 + 等待按键，绝不闪退
#
# 参数（自动化/自测用）：
#   -NoPause        不等待按键
#   -NoBrowser      不打开浏览器
#   -InstallTarget  传给 install.ps1 的安装父目录（省掉目录选择弹窗）
param(
    [switch]$NoPause,
    [switch]$NoBrowser,
    [string]$InstallTarget = ''
)
$ErrorActionPreference = 'Stop'
$dir = $PSScriptRoot

function Pause-Exit([int]$code) {
    if (-not $NoPause) {
        try { $null = Read-Host '按回车键退出' } catch { }
    }
    exit $code
}

function Fail([string]$msg) {
    Write-Host ''
    Write-Host '==============================================================' -ForegroundColor Red
    Write-Host '【一键启动失败】' -ForegroundColor Red
    Write-Host $msg -ForegroundColor Red
    Write-Host '==============================================================' -ForegroundColor Red
    Write-Host '  排查建议：' -ForegroundColor Yellow
    Write-Host ('   · 工具目录：' + $dir) -ForegroundColor Yellow
    Write-Host '   · 服务端日志：_server_errors.log / logs\server.log' -ForegroundColor Yellow
    Write-Host '   · 游戏目录可在工具同目录 config.json 里填 game_path，或设环境变量 WT_GAME' -ForegroundColor Yellow
    Pause-Exit 1
}

Write-Host ''
Write-Host '========= WT 改模工具 · 一键启动 =========' -ForegroundColor Cyan
Write-Host ('  目录：' + $dir) -ForegroundColor DarkGray

# ---------------- ① 完整性检测：不完整 → 先安装 ----------------
$need = @('server.py', 'wtlib.py', 'gameloc.py', 'web\index.html')
$missing = @($need | Where-Object { -not (Test-Path -LiteralPath (Join-Path $dir $_)) })

if ($missing.Count -gt 0) {
    Write-Host ''
    Write-Host ('[1/2] 检测到工具未安装/不完整（缺少：' + ($missing -join '、') + '），先执行安装…') -ForegroundColor Yellow
    $inst = Join-Path $dir 'install.ps1'
    if (-not (Test-Path -LiteralPath $inst)) {
        Fail ('当前目录不是完整的发行包（缺少：' + ($missing -join '、') + '），也没有找到 install.ps1。请重新解压发行包后再运行。')
    }
    $instArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $inst, '-NoLaunch')
    if ($InstallTarget) { $instArgs += @('-Target', $InstallTarget) }
    $out = @()
    try {
        $out = & powershell @instArgs 2>&1 | ForEach-Object { $_ }
    } catch {
        Fail ('安装流程异常：' + $_.Exception.Message)
    }
    foreach ($line in $out) { Write-Host ('  ' + [string]$line) }
    $okLine = $out | Where-Object { [string]$_ -match '^\[OK\] installed to:\s*(.+)$' } | Select-Object -Last 1
    if (-not $okLine) {
        Fail '安装没有完成（没拿到安装位置）。请看上面的安装输出，常见原因：目标目录只读 / 杀毒拦截 / 压缩包没解压。'
    }
    $dir = ([string]$okLine -replace '^\[OK\] installed to:\s*', '').Trim()
    $missing2 = @($need | Where-Object { -not (Test-Path -LiteralPath (Join-Path $dir $_)) })
    if ($missing2.Count -gt 0) {
        Fail ('安装后仍缺少文件：' + ($missing2 -join '、') + '。请重新解压发行包后再试。')
    }
    Write-Host ('  安装完成：' + $dir) -ForegroundColor Green
} else {
    Write-Host '[1/2] 工具完整（无需安装）' -ForegroundColor Green
}

# ---------------- ② 启动：全部交给 start_web.ps1 ----------------
Write-Host '[2/2] 启动服务（自动探测游戏目录 / 端口 / 已在运行则直接打开浏览器）…' -ForegroundColor Green
$sw = Join-Path $dir 'start_web.ps1'
if (-not (Test-Path -LiteralPath $sw)) {
    Fail '缺少 start_web.ps1（启动器被删了？）。请重新解压发行包。'
}
$swArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $sw)
if ($NoBrowser) { $swArgs += '-NoBrowser' }
if ($NoPause) { $swArgs += '-NoPause' }

$code = 0
try {
    & powershell @swArgs
    $code = $LASTEXITCODE
} catch {
    Fail ('启动服务失败：' + $_.Exception.Message)
}
if ($code -ne 0) {
    Fail ('服务没有起来（退出码 ' + $code + '）。常见原因：找不到游戏目录 / 端口被占 / 服务启动即崩。')
}
Write-Host ''
Write-Host '一键启动完成：浏览器已打开工具页面（没弹浏览器时看上面的 URL，手动打开即可）。' -ForegroundColor Green
Pause-Exit 0
