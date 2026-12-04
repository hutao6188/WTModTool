# WT 改模工具 · 一键安装
# 用法：双击「一键安装.bat」，弹窗里选一个安装位置，工具会自动复制到该位置并启动。
# 说明：全程图形选择，不需要手打路径。

Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()

$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$ver = 'v3.1.0'

Write-Host "============================================="
Write-Host "  WT 改模工具 $ver · 一键安装"
Write-Host "============================================="
Write-Host ""

# 1) 选择安装位置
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

# 2) 复制工具文件
if (Test-Path $dst) {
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
New-Item -ItemType Directory -Force -Path $dst | Out-Null
Write-Host "正在复制文件..."
$skipDirs = @('work', '.git', '__pycache__', 'web')
$skipFiles = @('一键安装.ps1', '一键安装.bat')
Get-ChildItem -LiteralPath $src -Force | ForEach-Object {
    if ($_.PSIsContainer) {
        if ($skipDirs -contains $_.Name) { return }
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $dst $_.Name) -Recurse -Force
    } else {
        if ($skipFiles -contains $_.Name) { return }
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $dst $_.Name) -Force
    }
}
Write-Host "复制完成。"

# 3) 自动运行
$launcher = Join-Path $dst '网页版.bat'
if (Test-Path $launcher) {
    Write-Host "正在启动工具..."
    Start-Process -FilePath $launcher -WorkingDirectory $dst
    Write-Host ""
    Write-Host "安装完成，已在浏览器打开工具。"
} else {
    Write-Host "未找到启动脚本 网页版.bat，请手动运行该目录下的启动文件。"
}
Start-Sleep -Seconds 3
