@echo off
cd /d "%~dp0"

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
  echo Virtual environment not found. Run 启动.bat first.
  pause
  exit /b 1
)

"%VENV_PY%" -m pip install -q pyinstaller
if errorlevel 1 (
  echo Failed to install pyinstaller.
  pause
  exit /b 1
)

"%VENV_PY%" -m PyInstaller --noconfirm --clean --noconsole --onefile ^
  --name "选股L盯盘" ^
  --collect-all futu ^
  --hidden-import s_rank_alerts ^
  --hidden-import s_rank ^
  --hidden-import s_rank_catalyst ^
  s_rank_lite.py

if errorlevel 1 (
  echo Build failed.
  pause
  exit /b 1
)

rem 把 exe 复制到项目根目录（跟 s_rank_L_stocks.txt 等数据文件同级 → 双击即用）
copy /y "dist\选股L盯盘.exe" "选股L盯盘.exe" >nul
if errorlevel 1 (
  echo Warn: failed to copy exe to project root.
) else (
  echo Copied to: 选股L盯盘.exe  ^(与数据文件同目录^)
)

echo.
echo Done: dist\选股L盯盘.exe
echo       选股L盯盘.exe   ^(项目根目录，推荐用这个^)
pause
