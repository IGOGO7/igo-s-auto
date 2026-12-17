@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>&1
cd /d "%~dp0"
cls

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
set "TARGET_PY=%~dp0s_rank.py"

if not exist "%TARGET_PY%" (
  echo [错误] 找不到主程序文件：%TARGET_PY%
  echo 请确认快捷方式的「目标」和「起始位置」指向正确的项目目录。
  pause
  exit /b 1
)

call :ensure_venv
if errorlevel 1 (
  pause
  exit /b 1
)

"%VENV_PY%" "%TARGET_PY%"
if errorlevel 1 (
  echo.
  echo [提示] 程序异常退出（退出码：%ERRORLEVEL%）。
  pause
)
exit /b %ERRORLEVEL%

:ensure_venv
if exist "%VENV_PY%" (
  "%VENV_PY%" -c "import sys" >nul 2>&1
  if not errorlevel 1 exit /b 0
  echo [提示] 检测到 .venv 虚拟环境已失效（可能是目录移动或重装了 Python），正在自动重建...
  rmdir /s /q "%~dp0.venv" >nul 2>&1
)

call :find_base_python
if not defined BASE_PY (
  echo [错误] 未找到可用的 Python 3 解释器。
  echo 请先安装 Python 3（安装时勾选 "Add Python to PATH"），或检查系统环境变量。
  exit /b 1
)

echo [信息] 使用 Python：%BASE_PY%
echo [信息] 正在创建虚拟环境 .venv ...
"%BASE_PY%" -m venv "%~dp0.venv"
if errorlevel 1 (
  echo [错误] 创建虚拟环境失败。
  exit /b 1
)

echo [信息] 正在安装依赖（requirements.txt）...
"%VENV_PY%" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
  echo [错误] 安装依赖失败，请检查网络连接后重试。
  exit /b 1
)
exit /b 0

:find_base_python
set "BASE_PY="
where py >nul 2>&1
if not errorlevel 1 (
  for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do (
    if not defined BASE_PY if exist "%%P" set "BASE_PY=%%P"
  )
)
if defined BASE_PY exit /b 0

for /f "delims=" %%P in ('where python 2^>nul') do (
  if not defined BASE_PY (
    "%%P" -c "import sys; assert sys.version_info[0] >= 3" >nul 2>&1
    if not errorlevel 1 set "BASE_PY=%%P"
  )
)
if defined BASE_PY exit /b 0

for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
  if exist "%%D\python.exe" set "BASE_PY=%%D\python.exe"
)
exit /b 0
