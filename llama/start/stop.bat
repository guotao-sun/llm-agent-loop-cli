@echo off
chcp 65001 >nul
setlocal

echo [info] stopping llama-server ...

rem first try: normal kill
taskkill /F /IM llama-server.exe >nul 2>&1

rem verify by tasklist, do not rely on errorlevel
tasklist /FI "IMAGENAME eq llama-server.exe" 2>nul | find /I "llama-server.exe" >nul
if not errorlevel 1 (
    echo [warn] normal kill failed, trying elevated kill ...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath 'taskkill' -ArgumentList '/F','/IM','llama-server.exe' -Verb RunAs -WindowStyle Hidden -Wait"
    ping -n 3 127.0.0.1 >nul
)

tasklist /FI "IMAGENAME eq llama-server.exe" 2>nul | find /I "llama-server.exe" >nul
if errorlevel 1 (
    echo [ok] llama-server stopped
    set RC=0
) else (
    echo [error] llama-server is still running
    echo [hint] right-click this file and choose "run as administrator"
    set RC=1
)

echo.
choice /c YN /n /t 5 /d Y >nul
exit /b %RC%
