@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PORT=%~1"
if "%PORT%"=="" set "PORT=9100"
echo PHM enterprise dashboard: http://127.0.0.1:%PORT%/
call "%~dp0tools\serve.cmd" %PORT%
exit /b %ERRORLEVEL%
