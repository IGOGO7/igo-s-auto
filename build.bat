@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
  echo [错误] 未找到虚拟环境 .venv，请先运行「启动盯盘.bat」。
  pause
  exit /b 1
)

"%VENV_PY%" -m pip install -q pyinstaller
if errorlevel 1 (
  echo [错误] 安装 PyInstaller 失败。
  pause
  exit /b 1
)

"%VENV_PY%" -m PyInstaller --noconfirm --clean --noconsole --onefile ^
  --name "选股L盯盘" ^
  --collect-all futu ^
  --hidden-import s_rank_alerts ^
  --hidden-import s_rank_catalyst ^
  s_rank.py

if errorlevel 1 (
  echo [错误] 打包失败。
  pause
  exit /b 1
)

copy /y "dist\选股L盯盘.exe" "选股L盯盘.exe" >nul
if errorlevel 1 (
  echo [警告] 未能复制到项目根目录，请从 dist\选股L盯盘.exe 获取。
) else (
  echo [完成] 已生成：选股L盯盘.exe（项目根目录，双击即用）
)
pause
