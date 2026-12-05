@echo off
title Fix aces.vromfs.bin permissions
rem ------------------------------------------------------------------
rem PURE ASCII on purpose: cmd.exe decodes batch text with the system
rem code page. All Chinese messages live in fix_aces_acl.ps1
rem (UTF-8 with BOM, PowerShell reads it correctly on any code page).
rem Right-click -> Run as administrator is NOT required: the ps1 asks
rem for elevation itself (UAC).
rem Extra args are forwarded, e.g.  "%~nx0" -DryRun
rem ------------------------------------------------------------------
if not exist "%~dp0fix_aces_acl.ps1" (
  echo [WT Mod Tool] fix_aces_acl.ps1 not found next to this file.
  echo Please extract the FULL release package.
  echo.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0fix_aces_acl.ps1" %*
if errorlevel 1 pause
