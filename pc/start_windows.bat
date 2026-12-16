@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv (
  echo Pierwsze uruchomienie - instaluje biblioteki Python...
  py -3 -m venv .venv || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
  .venv\Scripts\python -m pip install fast-simplification
)
start "" http://localhost:8765
.venv\Scripts\python serwer.py
pause
