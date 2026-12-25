@echo off
setlocal
set "PYTHONW=%~dp0.venv\Scripts\pythonw.exe"

if not exist "%PYTHONW%" (
    echo [KeyKeeper] 没找到项目虚拟环境 .venv
    echo 请先在项目目录执行：
    echo     python -m venv .venv
    echo     .venv\Scripts\pip install customtkinter cryptography
    pause
    exit /b 1
)

start "" "%PYTHONW%" "%~dp0keykeeper.py"
