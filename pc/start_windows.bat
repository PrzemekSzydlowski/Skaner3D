@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Skaner3D ===
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo BRAK PYTHONA. Zainstaluj Python 3.12 z python.org ^(zaznacz Add Python to PATH^) i uruchom ponownie.
  pause
  exit /b 1
)
if not exist narzedzia\COLMAP (
  echo Pobieram COLMAP i OpenMVS - to moze potrwac kilka minut...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instaluj_narzedzia.ps1"
)
if not exist narzedzia\OpenMVS powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instaluj_narzedzia.ps1"
if not exist .venv\Scripts\python.exe (
  echo Pierwsze uruchomienie - instaluje biblioteki Python...
  %PY% -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
  .venv\Scripts\python -m pip install fast-simplification
)
start "" http://localhost:8765
.venv\Scripts\python serwer.py
pause
