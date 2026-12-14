@echo off
rem Wellows Site Audit Kit: one-time setup on Windows.
rem Double-click this file. It finds Python and runs scripts\setup_kit.py.
setlocal
cd /d "%~dp0"
title Wellows Site Audit Kit setup

set "PY="
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python"
if not defined PY (
  python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python3"
)
if not defined PY (
  py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=py -3"
)

if not defined PY (
  echo.
  echo Python 3.10 or newer was not found on this computer.
  echo.
  echo 1. Download Python from https://www.python.org/downloads/
  echo 2. In the installer, tick "Add python.exe to PATH", then click Install Now.
  echo 3. Close this window and double-click setup-windows.bat again.
  echo.
  pause
  exit /b 1
)

%PY% scripts\setup_kit.py %*
echo.
pause
