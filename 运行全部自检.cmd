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
REM  ASCII-ONLY ON PURPOSE. cmd.exe parses .cmd files with the OEM code page
REM  (GBK on Chinese Windows). UTF-8 Chinese anywhere in this file - even in a
REM  REM comment or in a findstr pattern - gets split into bogus commands and
REM  silently breaks the script. That is why every checker prints an ASCII
REM  marker line [RESULT] PASS / FAIL and this file only filters on ASCII.
REM =====================================================================
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "PY="
for %%P in ("%PHM_PYTHON%" "py -3" "python" "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe") do (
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

echo [1/9] unit tests - expect: Ran 270 tests ... OK
pushd "%~dp0algo"
%PY% -m unittest discover -s tests -t . 2>&1 | findstr /R /C:"^Ran " /C:"^OK" /C:"^FAILED"
popd
echo.

echo [2/9] Java symbol consistency
%PY% "tools\java_symbol_check.py" "yudao\yudao-module-phm\src" | findstr /C:"[RESULT]"
echo.

echo [3/9] Java type resolution
%PY% "tools\java_type_check.py" "yudao\yudao-module-phm\src" | findstr /C:"[RESULT]"
echo.

echo [4/9] Java vs SQL permissions
%PY% "tools\permission_check.py" "yudao\yudao-module-phm\src" "yudao\sql\phm_menu.sql" | findstr /C:"[RESULT]"
echo.

echo [5/9] API contract drift (Java controllers vs docs contract)
REM The contract file name contains non-ASCII characters, so it is NOT passed on
REM this command line (cmd would mis-decode it). contract_check.py locates it itself.
%PY% "tools\contract_check.py" "yudao\yudao-module-phm\src" | findstr /C:"[RESULT]"
echo.

echo [6/9] SQL static pre-check
%PY% "tools\sql_check.py" "yudao\sql\phm_schema.sql" "yudao\sql\phm_dict.sql" "yudao\sql\phm_menu.sql" "yudao\sql\phm_demo_data.sql" "yudao\sql\phm_sensor_seed.sql" | findstr /C:"[RESULT]"
echo.

echo [7/9] demo API contract - needs the service running, otherwise it will FAIL
%PY% "tools\demo_api_check.py" | findstr /C:"[RESULT]"
where node >nul 2>nul
if errorlevel 1 (
  echo   [skip] node not found - canvas draw check skipped
) else (
  node "tools\demo_draw_check.js" | findstr /C:"[RESULT]"
)
echo.

echo [8/9] parameter catalog artifacts (SQL seed + docs must match the catalog)
%PY% "tools\gen_param_artifacts.py" --check | findstr /C:"[RESULT]"
echo.

echo [9/9] submission package integrity
%PY% "tools\check_submission.py" | findstr /C:"[RESULT]"
echo.
echo ==========================================================
echo  Finished. Any FAIL above needs attention; [7/9] fails if the
echo  algorithm service is not running (start it with the launcher).
echo ==========================================================
pause
