@echo off
cd /d "D:\Cold Email"

:loop
echo. >> logs\scheduler.log
echo ==== started %date% %time% ==== >> logs\scheduler.log
".venv\Scripts\python.exe" -u scheduler.py >> logs\scheduler.log 2>&1
echo ==== exited %date% %time% (code %errorlevel%), relaunching in 10s ==== >> logs\scheduler.log
timeout /t 10 /nobreak >nul
goto loop
