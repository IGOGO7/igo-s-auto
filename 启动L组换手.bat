@echo off
cd /d "%~dp0"

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
set "BASE_PY=C:\Users\IGOGO7\AppData\Local\Programs\Python\Python314\python.exe"

if not exist "%VENV_PY%" (
  echo Creating virtual environment...
  "%BASE_PY%" -m venv .venv
  "%VENV_PY%" -m pip install -r requirements.txt
)

"%VENV_PY%" "%~dp0s_rank.py"
if errorlevel 1 pause
