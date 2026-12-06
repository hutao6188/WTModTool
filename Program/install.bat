@echo off
title WT Mod Tool - Installer
rem ------------------------------------------------------------------
rem This launcher is PURE ASCII on purpose: cmd.exe decodes batch text
rem with the system ANSI/OEM code page, so any non-ASCII byte here would
rem break on some locale. All Chinese messages live in install.ps1
rem (UTF-8 with BOM, PowerShell reads it correctly on any code page).
rem ------------------------------------------------------------------
if not exist "%~dp0install.ps1" (
  echo [WT Mod Tool] install.ps1 not found next to this file.
  echo Please extract the FULL release package before running the installer.
  echo.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 pause
