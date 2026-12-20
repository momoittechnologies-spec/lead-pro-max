@echo off
cd /d "%~dp0"
python worker.py --mode local-ai
pause
