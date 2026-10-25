@echo off
chcp 65001 >nul
REM =====================================================================
REM  ONE-CLICK: run every self-check of this package and print a summary.
REM
REM  Checks: unit tests, Java symbol check, Java type resolution, Java vs SQL
REM          permissions, API contract drift, SQL static check, demo API
REM          contract (needs the service running), parameter artifacts, and
REM          submission package integrity.
REM
REM  Usage: double-click this file.
REM
REM  EXIT CODE: 0 = all checks passed, 1 = at least one FAIL (or no Python).
REM  ASCII-ONLY ON PURPOSE (cmd.exe parses .cmd with the OEM code page).
REM =====================================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"
set "FAIL=0"
set "OUT=%TEMP%\phm_selfcheck_out.txt"

set "PY="
for %%P in ("%PHM_PYTHON%" "py -3" "python") do (
  if not defined PY (
    if not "%%~P"=="" (
      %%~P -c "import numpy" >nul 2>nul && set "PY=%%~P"
    )
  )
)
if not defined PY (
  echo [ERROR] No Python interpreter with numpy found.
  echo         Install Python 3.10+ then run:  python -m pip install numpy
  echo         Or pin one:                     set PHM_PYTHON=C:\path\to\python.exe
  pause
  exit /b 1
)
echo Interpreter: %PY%
echo.

echo [1/9] unit tests - expect: Ran 286 tests ... OK
pushd "%~dp0algo"
%PY% -m unittest discover -s tests -t . > "%OUT%" 2>&1
findstr /R /C:"^Ran " /C:"^OK" /C:"^FAILED" "%OUT%"
findstr /C:"FAILED" "%OUT%" >nul && set "FAIL=1"
popd
echo.

echo [2/9] Java symbol consistency
%PY% "tools\java_symbol_check.py" "yudao\yudao-module-phm\src" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [3/9] Java type resolution
%PY% "tools\java_type_check.py" "yudao\yudao-module-phm\src" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [4/9] Java vs SQL permissions
%PY% "tools\permission_check.py" "yudao\yudao-module-phm\src" "yudao\sql\phm_menu.sql" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [5/9] API contract drift (Java controllers vs docs contract)
%PY% "tools\contract_check.py" "yudao\yudao-module-phm\src" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [6/9] SQL static pre-check
%PY% "tools\sql_check.py" "yudao\sql\phm_schema.sql" "yudao\sql\phm_dict.sql" "yudao\sql\phm_menu.sql" "yudao\sql\phm_demo_data.sql" "yudao\sql\phm_sensor_seed.sql" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [7/9] demo API contract - needs the service running, otherwise it will FAIL
%PY% "tools\demo_api_check.py" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
where node >nul 2>nul
if errorlevel 1 (
  echo   [skip] node not found - canvas draw check skipped
) else (
  node "tools\demo_draw_check.js" > "%OUT%" 2>&1
  findstr /C:"[RESULT]" "%OUT%"
  findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
)
echo.

echo [8/9] parameter catalog artifacts (SQL seed + docs must match the catalog)
%PY% "tools\gen_param_artifacts.py" --check > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [9/9] submission package integrity
%PY% "tools\check_submission.py" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
del "%OUT%" >nul 2>nul
echo.

echo ==========================================================
if "%FAIL%"=="1" (
  echo  Finished: some checks FAILED. See items above.
  echo ==========================================================
  pause
  exit /b 1
)
echo  Finished: all checks passed.
echo ==========================================================
pause
exit /b 0
