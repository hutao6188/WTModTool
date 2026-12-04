﻿# WT 改模工具 停止脚本
# 结束网页版服务（8850 端口）与命令行里跑 server.py 的 python 进程
$ErrorActionPreference = 'SilentlyContinue'

$killed = @()

# 1. 按端口找：杀掉 8850 端口的监听进程
$conn = Get-NetTCPConnection -State Listen -LocalPort 8850 -ErrorAction SilentlyContinue
foreach ($c in $conn) {
    $procId = $c.OwningProcess
    if ($procId -and $procId -ne $PID) {
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        $killed += $procId
    }
}

# 2. 兜底：杀掉命令行里带 server.py 的 python 进程
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like '*server.py*' } |
    ForEach-Object {
        if ($_.ProcessId -ne $PID) {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            $killed += $_.ProcessId
        }
    }

if ($killed.Count) {
    Write-Host ("已结束 WT 改模工具进程: " + ($killed -join ', '))
} else {
    Write-Host '没有找到正在运行的 WT 改模工具进程'
}