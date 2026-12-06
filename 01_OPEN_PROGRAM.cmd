@echo off
rem =====================================================================
rem  WT Mod Tool - root launcher
rem
rem  Double-click: start the web UI (Program\start_web.ps1) + open browser.
rem  Arguments:
rem    /cli              start the command-line version (Program\start_cli.ps1)
rem    /stop             stop the running server      (Program\stop.ps1)
rem    -NoBrowser ...    any -switch is passed straight to start_web.ps1
rem                      (e.g. 01_OPEN_PROGRAM.cmd -NoBrowser -NoPause)
rem
rem  PURE ASCII on purpose: cmd.exe decodes batch text with the system
rem  code page, so all Chinese text lives in Program\*.ps1 (UTF-8 BOM).
rem  Every path inside resolves relative to Program\, so the package can
rem  be moved anywhere. The .git folder and Program\work\ stay untouched.
rem =====================================================================
setlocal DisableDelayedExpansion

set "ROOT=%~dp0"
set "PROG=%ROOT%Program"
set "MODE=%~1"
set "ARGS="

if not exist "%PROG%\server.py" goto missing
if not exist "%PROG%\wtlib.py"  goto missing

if /i "%MODE%"=="/stop" goto do_stop
if /i "%MODE%"=="/cli"  goto do_cli

rem pass -switches through to the PowerShell launcher
if not "%MODE%"=="" if "%MODE:~0,1%"=="-" set "ARGS=%*"

rem ---- default: web UI -------------------------------------------------
set "SCRIPT=%PROG%\start_web.ps1"
if not exist "%SCRIPT%" goto missing
goto run

:do_cli
set "SCRIPT=%PROG%\start_cli.ps1"
if not exist "%SCRIPT%" goto missing
goto run

:do_stop
chcp 65001 >nul
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%PROG%\stop.ps1"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%

:run
chcp 65001 >nul
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" %ARGS%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
exit /b %RC%

:missing
echo.
echo [WT Mod Tool] Incomplete package - Program files not found:
echo     "%PROG%\server.py"
echo.
echo Please extract the FULL package. The folder next to this file
echo must contain:
echo     00_READ_ME_FIRST.html
echo     01_OPEN_PROGRAM.cmd
echo     Program\
echo.
pause
exit /b 1
