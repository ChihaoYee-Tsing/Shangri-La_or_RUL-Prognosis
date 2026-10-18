@echo off
chcp 65001 >nul
REM =====================================================================
REM  ONE-CLICK: start the PHM algorithm service and open the demo board.
REM
REM  Usage:  double-click this file
REM          or:  this-file.cmd 9200            (custom port)
REM          or:  this-file.cmd 9100 nobrowser  (no browser, for testing)
REM
REM  Content is ASCII-only on purpose: cmd.exe parses .cmd files with the OEM
REM  code page (GBK on Chinese Windows), so UTF-8 Chinese inside the file would
REM  be split into invalid commands.
REM =====================================================================
setlocal
cd /d "%~dp0"
set "PORT=%~1"
if "%PORT%"=="" set "PORT=9100"

echo ==========================================================
echo   PHM demo launcher
echo   service : http://127.0.0.1:%PORT%/
echo   stop    : Ctrl+C in the service window
echo ==========================================================
echo.

if /i "%~2"=="nobrowser" goto :run
start "" /min cmd /c "timeout /t 10 /nobreak >nul & start http://127.0.0.1:%PORT%/"

:run
call "%~dp0tools\serve.cmd" %PORT%
echo.
echo [exited] PHM service stopped
pause >nul
