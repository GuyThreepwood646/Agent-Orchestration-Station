@echo off
rem Double-click to check what AOS needs on this PC and install what is missing (it asks first).
title AOS setup
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
echo.
pause
