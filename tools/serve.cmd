@echo off
REM =====================================================================
REM  PHM algorithm service launcher (Windows)
REM
REM  Usage:  serve.cmd              -> port 9100 (default)
REM          serve.cmd 9200         -> custom port
REM          set PHM_PYTHON=<path>  -> pin a specific interpreter (highest priority)
REM
REM  This file is intentionally ASCII-only: cmd.exe parses .cmd files using the
REM  OEM code page (GBK on Chinese Windows), so UTF-8 Chinese comments break it.
REM
REM  Why the interpreter hunt: the "python" on PATH may be the WindowsApps
REM  placeholder, while the algorithm layer needs numpy. Candidates in order:
REM      1) %PHM_PYTHON%  2) py -3  3) python  4) DSH bundled runtime (this machine)
REM  The algorithm layer only needs numpy + stdlib (no torch/scipy/sklearn/fastapi).
REM =====================================================================
setlocal enabledelayedexpansion
set "PORT=%~1"
if "%PORT%"=="" set "PORT=9100"
cd /d "%~dp0..\algo" || (echo [ERROR] algo directory not found & pause & exit /b 1)

set "DSH_PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
set "PY="
for %%P in ("%PHM_PYTHON%" "py -3" "python" "%DSH_PY%") do (
  if not defined PY (
    if not "%%~P"=="" (
      %%~P -c "import numpy" >nul 2>nul && set "PY=%%~P"
    )
  )
)

if not defined PY (
  echo [ERROR] No Python interpreter with numpy found.
  echo         Install Python 3.10+ then run:  python -m pip install numpy
  echo         Or pin one explicitly:          set PHM_PYTHON=C:\path\to\python.exe
  pause & exit /b 1
)

echo ==========================================================
echo  interpreter : %PY%
echo  demo board  : http://127.0.0.1:%PORT%/
echo  health check: http://127.0.0.1:%PORT%/api/v1/health
echo  stop        : Ctrl+C in this window
echo ==========================================================
%PY% -m phm.serve --port %PORT%
echo.
echo [exited] service stopped
pause >nul
