@echo off
title Print Server
cd /d "%~dp0"
echo Folder: %cd%

set PY=
where py >nul 2>nul && set PY=py
if "%PY%"=="" where python >nul 2>nul && set PY=python
if "%PY%"=="" (
  echo ERROR: Python not found. Install from python.org and tick "Add Python to PATH", then run again.
  pause
  exit /b 1
)

if not exist "venv\Scripts\python.exe" (
  if exist venv rmdir /s /q venv
  echo Setting up first time, please wait...
  %PY% -m venv venv
  if errorlevel 1 ( echo ERROR: could not create venv. & pause & exit /b 1 )
  "venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 ( echo ERROR: install failed. Check internet. & pause & exit /b 1 )
)

echo Checking libraries...
"venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 echo (Could not update libraries - no internet? Starting anyway.)

set FOUND=
for %%F in (Sumatra*.exe*) do set FOUND=%%F
if "%FOUND%"=="" (
  echo ERROR: No Sumatra file in this folder: %cd%
  echo Files here:
  dir /b
  pause
  exit /b 1
)
echo Using printer tool: %FOUND%

rem Keep the laptop's Mobile hotspot on (runs hidden, only one copy; see hotspot.log).
rem Delete hotspot.ps1 if you don't use the hotspot.
if exist hotspot.ps1 (
  start "" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0hotspot.ps1"
  echo Hotspot keeper: ON
)

:run
"venv\Scripts\python.exe" app.py
if errorlevel 3 ( echo This window can be closed. & pause & exit /b )
echo.
echo The server stopped. Restarting in 5 seconds... (close this window to stop it)
timeout /t 5 >nul
goto run
