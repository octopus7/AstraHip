@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Tools\Open.ps1" -Demo
if errorlevel 1 pause
