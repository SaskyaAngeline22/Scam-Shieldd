@echo off
cd /d "%~dp0"
py -3.12 app_gui.py || python app_gui.py
if errorlevel 1 pause
