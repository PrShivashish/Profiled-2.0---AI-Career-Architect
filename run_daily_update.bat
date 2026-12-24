@echo off
cd /d "%~dp0"
python scripts\ingest_data.py %*
exit /b %errorlevel%
