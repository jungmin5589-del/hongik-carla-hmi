@echo off
cd /d "%~dp0"
"..\python\python.exe" -I -B -X utf8 start_lg_experiment.py
if errorlevel 1 pause
