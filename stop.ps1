# WT 改模工具 停止脚本
# 结束本工具的网页版服务进程。端口优先读工具目录 config.json（默认 8850），
# 不再硬编码——玩家把端口改过之后，旧脚本会杀不到/杀错。
$ErrorActionPreference = 'SilentlyContinue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$port = 8850
try {
    $cfgPath = Join-Path $here 'config.json'
    if (Test-Path $cfgPath) {
        $cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($cfg -and $cfg.port) { $port = [int]$cfg.port }
    }
} catch { }
if (-not $port -or $port -le 0) { $port = 8850 }

$killed = @()

# 1. 按端口找：杀掉监听该端口的进程
$conn = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
foreach ($c in $conn) {
    $procId = $c.OwningProcess
    if ($procId -and $procId -ne $PID) {
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        $killed += $procId
    }
}

# 2. 兜底：只杀「命令行里跑的就是本工具目录下的 server.py」的 python。
#    旧写法只看 *server.py*，会误杀用户自己的同名脚本。
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object {
        $cl = [string]$_.CommandLine
        $cl -and $cl.IndexOf('server.py', [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
        $cl.IndexOf($here, [StringComparison]::OrdinalIgnoreCase) -ge 0
    } |
    ForEach-Object {
        if ($_.ProcessId -ne $PID) {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            $killed += $_.ProcessId
        }
    }

if ($killed.Count) {
    Write-Host ("已结束 WT 改模工具进程（端口 $port）: " + ($killed -join ', '))
} else {
    Write-Host ("没有找到正在运行的 WT 改模工具进程（端口 $port）")
}
