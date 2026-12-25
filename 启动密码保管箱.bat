@echo off
setlocal
set "PYTHONW=%~dp0.venv\Scripts\pythonw.exe"

if not exist "%PYTHONW%" goto noenv

start "" "%PYTHONW%" "%~dp0keykeeper.py"
exit /b 0

:noenv
echo.
echo  [KeyKeeper] 未找到项目虚拟环境 .venv
echo.
echo  请先在项目目录下执行：
echo      python -m venv .venv
echo      .venv\Scripts\pip install customtkinter cryptography
echo.
pause
