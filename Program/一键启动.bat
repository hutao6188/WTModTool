@echo off
title WT Mod Tool - One-Click Start
rem =====================================================================
rem  Double-click this file: it installs (if needed) and starts the tool.
rem  PURE ASCII on purpose: cmd.exe decodes batch text with the system code
rem  page, so Chinese must live in oneclick.ps1 (UTF-8 with BOM) instead.
rem =====================================================================
if not exist "%~dp0oneclick.ps1" (
  echo [WT Mod Tool] oneclick.ps1 not found next to this file.
  echo Please extract the FULL release package and run again.
  echo.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0oneclick.ps1"
if errorlevel 1 pause
