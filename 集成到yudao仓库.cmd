@echo off
chcp 65001 >nul
REM =====================================================================
REM  ONE-CLICK: integrate yudao-module-phm into your yudao checkout.
REM
REM  It copies the module next to yudao-module-system, registers it in the
REM  parent pom modules list, and adds the dependency to the start module.
REM  This fixes the Maven error:
REM     "Could not find the selected project in the reactor: yudao-module-phm"
REM  Every edited pom is backed up as pom.xml.bak-TIMESTAMP.
REM
REM  Usage:  double-click, then paste or drag the yudao repo folder
REM          or:  run this file with the repo path as the first argument
REM
REM  NOTE 1: ASCII-only content on purpose. cmd.exe parses .cmd files with the
REM          OEM code page (GBK on Chinese Windows), so UTF-8 Chinese inside
REM          the file would be split into invalid commands.
REM  NOTE 2: comments below avoid the characters for redirection and command
REM          chaining on purpose: cmd.exe honours them even inside REM lines,
REM          which silently breaks the script (a real bug we hit).
REM =====================================================================
setlocal
cd /d "%~dp0"
set "REPO=%~1"

if "%REPO%"=="" (
  echo Paste or drag the yudao repository folder, then press Enter.
  echo It is the folder that contains pom.xml and yudao-module-system.
  set /p "REPO=Repo path: "
)
set "REPO=%REPO:"=%"

if not exist "%REPO%\pom.xml" (
  echo.
  echo [ERROR] no pom.xml found under: %REPO%
  echo         Please check the path - it must be the yudao repository root.
  pause
  exit /b 1
)

echo.
echo Integrating into: %REPO%
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\integrate_yudao.ps1" -RepoPath "%REPO%"
echo.
echo Done. Next: run the mvn command printed above.
pause
