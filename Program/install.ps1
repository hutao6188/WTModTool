# WT 改模工具 · 一键安装
# 用法：双击「一键安装.bat」，弹窗里选一个安装位置，工具会自动复制到该位置并启动。
# 说明：全程图形选择，不需要手打路径。
#
# 也可以脚本化（打包/自测用，不弹窗、不启动）：
#   powershell -NoProfile -ExecutionPolicy Bypass -File 一键安装.ps1 -Target D:\some\dir -NoLaunch
#
# 版本号：必须跟 wtlib.py 的 TOOL_VERSION 保持一致（/api/status 的 toolVersion 就是那个值）。
param(
    [string]$Target = '',
    [switch]$NoLaunch
)

Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()

$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
# 版本号：默认 v3.1.0，随后从 wtlib.py 的 TOOL_VERSION 自动校正 ——
# 防止"发行包 vX、/api/status 还报旧版"这类漂移（历史 BUG：发行 v3.1.0 而接口报 1.1.2）。
$ver = 'v3.1.0'
try {
    $tvLine = Select-String -LiteralPath (Join-Path $src 'wtlib.py') `
        -Pattern 'TOOL_VERSION\s*=\s*"([0-9][^"]*)"' -ErrorAction Stop | Select-Object -First 1
    if ($tvLine) { $ver = 'v' + $tvLine.Matches[0].Groups[1].Value }
} catch { }

Write-Host "============================================="
Write-Host "  WT 改模工具 $ver · 一键安装"
Write-Host "============================================="
Write-Host ""

# 1) 选择安装位置（-Target 时不弹窗，供脚本化安装/自测用）
if ($Target) {
    $dst = Join-Path $Target 'WTModTool'
    Write-Host "安装位置（参数指定）：$dst"
} else {
    $fb = New-Object System.Windows.Forms.FolderBrowserDialog
    $fb.Description = "请选择安装位置（会在所选文件夹内创建 WTModTool 目录）"
    $fb.ShowNewFolderButton = $true
    $fb.SelectedPath = [Environment]::GetFolderPath('Desktop')
    if ($fb.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        Write-Host "已取消安装。"
        Start-Sleep -Seconds 2
        exit 0
    }
    $dst = Join-Path $fb.SelectedPath 'WTModTool'
    Write-Host "安装位置：$dst"
}

# 2) 复制工具文件
if (Test-Path $dst) {
    if ($Target) {
        Write-Host "目录已存在，覆盖安装（-Target 模式不询问）：$dst"
    } else {
        $ans = [System.Windows.Forms.MessageBox]::Show(
            "目录已存在：`n$dst`n`n是否覆盖安装？（不会删除你已有的 Mod 备份与配置）",
            "WT 改模工具 · 覆盖安装",
            [System.Windows.Forms.MessageBoxButtons]::YesNo,
            [System.Windows.Forms.MessageBoxIcon]::Question)
        if ($ans -ne [System.Windows.Forms.DialogResult]::Yes) {
            Write-Host "已取消。"
            Start-Sleep -Seconds 2
            exit 0
        }
    }
}
New-Item -ItemType Directory -Force -Path $dst | Out-Null
Write-Host "正在复制文件..."
# 发行包自身的完整性：源目录里必须有 web\index.html，否则复制出来必然缺页面
if (-not (Test-Path -LiteralPath (Join-Path $src 'web\index.html'))) {
    Write-Host ""
    Write-Host "【安装失败】发行包不完整：本目录里没有 web\index.html。" -ForegroundColor Red
    Write-Host "请重新完整解压发行包（不要只拷单个 .ps1/压缩包内直接运行）。" -ForegroundColor Yellow
    exit 1
}
# ⚠ web/ **绝不能跳过**：server.py 的 ROOT = <工具目录>\web，
#   首页（web\index.html）与 3D 视图的 web\vendor\*（three.module.js / OrbitControls / viewer3d.js）
#   都在里面。v3.1.0 发行包曾把 web 当缓存目录跳过 → 装好的工具首页必然 HTTP 500。
#   work/ 是工具的临时打包目录，可以在安装时跳过（它会自己重建）。
$skipDirs = @('work', '.git', '__pycache__', 'cache', 'logs', 'tools', '新载具安装包')
# 安装器自身不复制到目标（避免目标目录里再出现一个安装器）
$skipFiles = @('install.ps1', 'install.bat', '一键安装.ps1', '一键安装.bat')
$keptConfig = $false
# fix341（13 安装器保留清单）：覆盖安装保留用户数据（目标已存在则跳过；首次安装才放出厂/空默认）。
# 用户数据 = 配置 + 自制武器配方 + 跨国/换国清单 + 弹药解锁账本 + 未安装草稿（data\drafts）。
$preserveFiles = @('config.json', '_custom_weapons.json', '_change_country.json', '_cross_nation.json', '_ammo_unlocks.json')
$keptUserFiles = New-Object System.Collections.Generic.List[string]
# fix341（P2-18）：开发产物/日志不进安装副本（发布包排除 _t_* / _aero* / _chk* / selftest_*.py / _tone.py）
$skipFileRegex = '^(_t_|_aero|_chk|_tone\.py$)|^selftest_.*\.py$|^_server_errors\.log|^_start_web\.log'
# 目录合并复制：**逐层建目录再拷文件**。
# 不能直接 Copy-Item -Recurse 到已存在的目标目录 —— PowerShell 会把源目录**嵌进**目标
# （dst\web\web\...），覆盖安装时页面仍能开但会不断堆积垃圾目录。
function Copy-TreeMerge([string]$s, [string]$d, [string]$relPrefix = '') {
    if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
    Get-ChildItem -LiteralPath $s -Force | ForEach-Object {
        $target = Join-Path $d $_.Name
        $rel = if ($relPrefix) { "$relPrefix\$($_.Name)" } else { $_.Name }
        if ($_.PSIsContainer) {
            if ($_.Name -ieq '__pycache__') { return }
            # data\drafts = 用户未安装草稿（fix338）：覆盖安装绝不覆盖/不复制
            if ($rel -ieq 'data\drafts') { return }
            Copy-TreeMerge $_.FullName $target $rel
        } else {
            if ($_.Name -match $skipFileRegex) { return }
            Copy-Item -LiteralPath $_.FullName -Destination $target -Force
        }
    }
}
Get-ChildItem -LiteralPath $src -Force | ForEach-Object {
    if ($_.PSIsContainer) {
        if ($skipDirs -contains $_.Name) { return }
        if ($_.Name -like '.wttool-*' -or $_.Name -like 'qaprobe-*') { return }
        Copy-TreeMerge $_.FullName (Join-Path $dst $_.Name) $_.Name
    } else {
        if ($skipFiles -contains $_.Name) { return }
        if ($_.Name -match $skipFileRegex) { return }
        # 覆盖安装保留用户已配置/生成的用户数据（目标已有就跳过；首次安装才复制出厂/默认那份）
        if ($preserveFiles -contains $_.Name -and (Test-Path -LiteralPath (Join-Path $dst $_.Name))) {
            if ($_.Name -ieq 'config.json') { $script:keptConfig = $true }
            $script:keptUserFiles.Add($_.Name)
            return
        }
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $dst $_.Name) -Force
    }
}
if ($keptConfig) { Write-Host '已保留你原有的 config.json（游戏目录/端口不变）。' }
if ($keptUserFiles.Count -gt 0) { Write-Host ('已保留你原有的用户数据（覆盖安装不覆盖）：' + (($keptUserFiles | Select-Object -Unique) -join '、')) }

# 2.5) 安装自检：核心文件必须到位，否则明确报错（绝不打印"安装完成…"骗人）
$mustFiles = @(
    'server.py', 'wtlib.py', 'integrity.py', 'start_web.ps1', '网页版.bat',
    'web\index.html', 'web\vendor\viewer3d.js', 'web\vendor\three.module.js'
)
$missing = @()
foreach ($f in $mustFiles) {
    if (-not (Test-Path -LiteralPath (Join-Path $dst $f))) { $missing += $f }
}
# web/ 逐文件核对（存在 + 大小一致）。不用"文件数相等"判定：覆盖安装时目标里可能有旧版残留文件，
# 数相等会误报；真正要保证的是"源里的每个文件都到位、内容没被截断"。
$srcWebDir = Join-Path $src 'web'
$dstWebDir = Join-Path $dst 'web'
$webChecked = 0
foreach ($f in Get-ChildItem -LiteralPath $srcWebDir -Recurse -File -Force) {
    $rel = $f.FullName.Substring($srcWebDir.Length).TrimStart('\')
    $t = Join-Path $dstWebDir $rel
    $webChecked++
    if (-not (Test-Path -LiteralPath $t)) {
        $missing += "web\$rel（缺失）"
    } elseif ((Get-Item -LiteralPath $t).Length -ne $f.Length) {
        $missing += "web\$rel（大小不一致：源 $($f.Length) / 目标 $((Get-Item -LiteralPath $t).Length)）"
    }
}
if ($missing.Count -gt 0) {
    Write-Host ""
    Write-Host "【安装失败】以下核心文件没有复制成功：" -ForegroundColor Red
    $missing | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
    Write-Host ("[FAIL] incomplete install, missing: " + ($missing -join " | ")) -ForegroundColor Red
    Write-Host "请重新解压发行包后重试（常见原因：目标目录只读 / 杀毒软件拦截 / 压缩包没解压直接运行）。" -ForegroundColor Yellow
    if (-not $Target) {
        [System.Windows.Forms.MessageBox]::Show(
            ("安装不完整，缺少：`n" + ($missing -join "`n") +
             "`n`n请重新解压发行包后再运行一键安装。"),
            "WT 改模工具 · 安装失败",
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error) | Out-Null
    }
    exit 1
}
$dstIdx = Join-Path $dst 'web\index.html'
Write-Host ("复制完成，自检通过（web/ 核对 {0} 个文件，首页 {1:N0} 字节）。" -f $webChecked, (Get-Item -LiteralPath $dstIdx).Length)
# 下面这行是纯 ASCII：非中文代码页（英文 437 等）下中文会显示成 ????，靠它也能确认结果
Write-Host ("[OK] installed to: " + $dst)

# 3) 自动运行
if ($NoLaunch) {
    Write-Host "已跳过自动启动（-NoLaunch）。安装位置：$dst"
    exit 0
}
$launcher = Join-Path $dst '网页版.bat'
if (Test-Path -LiteralPath $launcher) {
    Write-Host "正在启动工具..."
    Start-Process -FilePath $launcher -WorkingDirectory $dst
    Write-Host ""
    Write-Host "安装完成，已在浏览器打开工具。"
} else {
    Write-Host "未找到启动脚本 网页版.bat，请手动运行该目录下的启动文件。"
}
Start-Sleep -Seconds 3
