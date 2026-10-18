@echo off
rem Create an annotated tag, push it, then print the GitHub release URL.
rem Pass -DryRun to only print the commands.
setlocal
set "PS=powershell.exe"
where pwsh >nul 2>nul && set "PS=pwsh"
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\create_release.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo [FAIL] exit code %RC% - see messages above.
if "%RC%"=="0" echo [OK] done.
echo.
pause
endlocal
