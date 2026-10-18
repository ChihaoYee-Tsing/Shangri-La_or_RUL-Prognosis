@echo off
rem Initialize the git repo and push it to GitHub.
rem Pass -DryRun to only print the commands.
setlocal
set "PS=powershell.exe"
where pwsh >nul 2>nul && set "PS=pwsh"
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\push_github.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo [FAIL] exit code %RC% - see messages above.
if "%RC%"=="0" echo [OK] done.
echo.
pause
endlocal
