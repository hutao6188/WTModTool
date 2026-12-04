@echo off
chcp 65001 >nul
title 修复 aces.vromfs.bin 权限
rem 把 aces.vromfs.bin 的权限重置成和 char.vromfs.bin 一致（继承 client 目录），
rem 解决"游戏以管理员重建 aces 后，普通权限的工具/脚本读不了它"的问题。
rem 装机时 aces 要双写两份：client\aces.vromfs.bin 和 data\client-base\<版本>\aces.vromfs.bin，
rem 只要 base 那份写不进去，装机就会回滚并报「base aces 写不进去（权限）」，所以两份都要 reset。
rem 需要管理员运行（右键 → 以管理员身份运行）。

set "F1=F:\WarThunderOffline\client\aces.vromfs.bin"
set "F2=F:\WarThunderOffline\data\client-base\2.61.0.11\aces.vromfs.bin"

echo [1/5] 取得所有者（管理员）...
takeown /f "%F1%" /a >nul 2>nul
if exist "%F2%" takeown /f "%F2%" /a >nul 2>nul

echo [2/5] 重置 client\aces.vromfs.bin 权限为继承 client 目录默认值...
icacls "%F1%" /reset
if errorlevel 1 goto :fail

echo [3/5] 重置 data\client-base\2.61.0.11\aces.vromfs.bin 权限为继承目录默认值...
if not exist "%F2%" goto :skip_base
icacls "%F2%" /reset
if errorlevel 1 goto :fail
goto :grant

:skip_base
echo      （该版本没有 base aces，跳过）

:grant
echo [4/5] 显式补上普通用户可读（与 char.vromfs.bin 对齐）...
icacls "%F1%" /grant "Users:(RX)" "Authenticated Users:(M)" >nul
if errorlevel 1 goto :fail
if exist "%F2%" icacls "%F2%" /grant "Users:(RX)" "Authenticated Users:(M)" >nul

echo [5/5] 当前权限：
icacls "%F1%"
if exist "%F2%" icacls "%F2%"
echo.
echo 完成。现在普通权限也能读/写两份 aces.vromfs.bin 了。
echo 提示：如果之前装失败过，客户端文件已被自动回滚，重新点一次「安装」即可。
pause
exit /b 0

:fail
echo.
echo 失败：请确认是以「管理员身份」运行本脚本。
pause
exit /b 1
