@echo off
chcp 65001 >nul
REM =====================================================================
REM  ONE-CLICK: run every self-check of this package and print a summary.
REM
REM  Checks: unit tests, Java symbol check, Java type resolution, Java vs SQL
REM          permissions, API contract drift, SQL static check, enterprise API
REM          contract, and dual-line RUL contract (Java DTO <-> Python model).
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

echo [1/8] unit tests
pushd "%~dp0algo"
%PY% -m unittest discover -s tests -t . > "%OUT%" 2>&1
findstr /R /C:"^Ran " /C:"^OK" /C:"^FAILED" "%OUT%"
findstr /C:"FAILED" "%OUT%" >nul && set "FAIL=1"
popd
echo.

echo [2/8] Java symbol consistency
%PY% "tools\java_symbol_check.py" "yudao\yudao-module-phm\src" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [3/8] Java type resolution
%PY% "tools\java_type_check.py" "yudao\yudao-module-phm\src" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [4/8] Java vs SQL permissions
%PY% "tools\permission_check.py" "yudao\yudao-module-phm\src" "yudao\sql\phm_menu.sql" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [5/8] API contract drift (Java controllers vs docs contract)
%PY% "tools\contract_check.py" "yudao\yudao-module-phm\src" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [6/8] SQL static pre-check
%PY% "tools\sql_check.py" "yudao\sql\phm_schema.sql" "yudao\sql\phm_dict.sql" "yudao\sql\phm_menu.sql" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

echo [7/8] enterprise API contract
where node >nul 2>nul
if errorlevel 1 (
  echo   [skip] node not found - enterprise API check skipped
) else (
  node "tools\enterprise_api_check.cjs"
  if errorlevel 1 set "FAIL=1"
)
echo.

echo [8/8] dual-line RUL contract (Java DTO ^< - ^> Python supervised model)
%PY% "tools\dual_contract_check.py" > "%OUT%" 2>&1
findstr /C:"[RESULT]" "%OUT%"
findstr /C:"[RESULT] FAIL" "%OUT%" >nul && set "FAIL=1"
echo.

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
