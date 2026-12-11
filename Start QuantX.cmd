@echo off
setlocal
cd /d "%~dp0"
title QuantX Live
if exist ".venv\Scripts\python.exe" goto existing
for %%V in (3.12 3.11 3.13 3) do (
  py -%%V -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
  if not errorlevel 1 (
    py -%%V "start_quantx.py"
    goto done
  )
)
python -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 goto missing
python "start_quantx.py"
goto done
:existing
".venv\Scripts\python.exe" "start_quantx.py"
goto done
:missing
echo Install 64-bit Python 3.11 or newer from python.org, then double-click this launcher again.
pause
exit /b 1
:done
if not errorlevel 1 exit /b 0
echo.
echo QuantX could not start. The error is shown above.
pause
exit /b 1
