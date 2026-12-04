@echo off
chcp 65001 >nul
title 修复 aces.vromfs.bin 权限
rem 把 aces.vromfs.bin 的权限重置成和 char.vromfs.bin 一致（继承 client 目录），
rem 解决"游戏以管理员重建 aces 后，普通权限的工具/脚本读不了它"的问题。
rem 需要管理员运行（右键 → 以管理员身份运行）。

set "F=F:\WarThunderOffline\client\aces.vromfs.bin"

echo [1/2] 重置 aces.vromfs.bin 权限为继承 client 目录默认值...
icacls "%F%" /reset
if errorlevel 1 goto :fail

echo [2/2] 显式补上普通用户可读（与 char.vromfs.bin 对齐）...
icacls "%F%" /grant "Users:(RX)" "Authenticated Users:(M)" >nul

echo.
echo 完成。现在普通权限也能读/写 aces.vromfs.bin 了。
pause
exit /b 0

:fail
echo.
echo 失败：请确认是以「管理员身份」运行本脚本。
pause
exit /b 1
