@echo off
cd /d "%~dp0"
python -X utf8 update_dashboard.py
if errorlevel 1 pause
