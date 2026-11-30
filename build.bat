@echo off
cd /d "%~dp0"

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
  echo Virtual environment not found. Run 启动.bat first.
  pause
  exit /b 1
)

"%VENV_PY%" -m pip install -q pyinstaller
"%VENV_PY%" -m PyInstaller --noconfirm --clean --noconsole --onefile --name "盘前S线监控" --collect-all futu igo.py
if errorlevel 1 (
  echo Build failed.
  pause
  exit /b 1
)

echo.
echo Done: dist\盘前S线监控.exe
pause
