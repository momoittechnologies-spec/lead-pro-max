@echo off
cd /d "%~dp0"
echo LEAD PRO MAX - Live Research Worker (Wikidata + Local Qwen3:4b)
echo Office hours enforced: 09:00-17:00 IST. No automated outreach or personal contacts.
set /p CONFIRM="Type LIVE to start live-source worker: "
if /i not "%CONFIRM%"=="LIVE" (
  echo Cancelled.
  pause
  exit /b 1
)
python worker.py --mode live
pause
