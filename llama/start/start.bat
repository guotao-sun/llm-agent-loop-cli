@echo off
chcp 65001 >nul
setlocal

cd /d "D:\llama\start"
echo [info] starting llama-server ...

pwsh -File ".\llama-server.ps1"

if errorlevel 1 (
    echo [error] start failed, see messages above
    pause
    exit /b 1
)

echo.
echo [ok] start command finished, check http://127.0.0.1:8080
timeout /t 2 >nul
