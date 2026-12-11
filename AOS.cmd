@echo off
rem Double-click to start AOS in dev mode: it reloads itself when its code changes.
rem If AOS is already running, this only opens the dashboard.
title AOS
cd /d "%~dp0"
netstat -ano | findstr /r /c:":8877 .*LISTENING" >nul
if not errorlevel 1 (
    echo AOS is already running. Opening the dashboard.
    start "" http://127.0.0.1:8877
    timeout /t 3 >nul
    exit /b 0
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" -Dev
if errorlevel 1 (
    echo.
    echo AOS stopped with an error. See the lines above.
    pause
)
