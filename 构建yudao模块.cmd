@echo off
chcp 65001 >nul
REM =====================================================================
REM  ONE-CLICK: integrate this module into yudao and compile it.
REM
REM  Usage:
REM    double-click                        -> auto: use <PHM>\yudao-src\yudao.zip if present,
REM                                           otherwise try HTTPS download
REM    this-file.cmd D:\code\ruoyi-vue-pro  -> use an existing checkout
REM    this-file.cmd D:\dl\yudao.zip       -> use a zip downloaded in a BROWSER (most reliable)
REM
REM  If the automatic download fails (network/TLS), do this:
REM    1) open in a browser:
REM       https://gitee.com/zhijiantianya/ruoyi-vue-pro/repository/archive/master-jdk17.zip
REM    2) save it as:  <PHM>\yudao-src\yudao.zip
REM    3) double-click this file again
REM
REM  QUOTING NOTE (a real bug we hit): never build the powershell argument
REM  string in a variable; with a space in the install path the doubled
REM  quotes collapse and PowerShell gets a truncated path. Always invoke
REM  powershell directly and quote each path.
REM
REM  ASCII-only on purpose (cmd.exe parses .cmd with the OEM code page).
REM =====================================================================
setlocal
cd /d "%~dp0"
set "ARG=%~1"
if not "%ARG%"=="" set "ARG=%ARG:"=%"

set "PS1=%~dp0tools\build_yudao.ps1"
if not exist "%PS1%" (
  echo [ERROR] missing script: "%PS1%"
  echo         Extract the whole package first and keep the folder structure.
  pause
  exit /b 2
)

echo ==========================================================
echo  PHM Java module build
echo  package dir : %~dp0
echo  script      : %PS1%
if "%ARG%"=="" (
  echo  source      : auto ^(local yudao-src\yudao.zip, else HTTPS download^)
) else (
  echo  source      : %ARG%
)
echo ==========================================================
echo.

if "%ARG%"=="" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -Download
) else (
  if /i "%~x1"==".zip" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -ZipPath "%ARG%"
  ) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -RepoPath "%ARG%"
  )
)
set "RC=%ERRORLEVEL%"

echo.
echo Exit code: %RC%
if not "%RC%"=="0" (
  echo.
  echo Did not succeed. Useful things to send back to the Lead:
  echo   - the [warn] / [ERROR] lines above
  echo   - %~dp0artifacts\java-build.log ^(if it exists^)
)
echo.
endlocal & set "RC=%RC%"
pause
exit /b %RC%
