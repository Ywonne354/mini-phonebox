@echo off
title Mini PhoneBox Launcher
cd /d "%~dp0"

echo ========================================
echo        Mini PhoneBox Launcher
echo ========================================
echo.

if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Folder .venv tidak ditemukan.
    pause
    exit /b 1
)

where adb >nul 2>&1
if errorlevel 1 (
    echo [1/3] ADB tidak ditemukan, melewati mode kabel USB.
) else (
    echo [1/3] Mengecek koneksi kabel USB ^(ADB^)...
    adb reverse tcp:5000 tcp:5000 >nul 2>&1
    if errorlevel 1 (
        echo       Info: HP belum terdeteksi lewat kabel USB.
        echo       Tetap bisa akses lewat browser laptop atau Wi-Fi.
    ) else (
        echo       OK: Port 5000 diteruskan ke HP via USB.
        echo       Buka di Chrome HP: http://127.0.0.1:5000
    )
)

echo.
echo [2/3] Mengaktifkan virtual environment ^(.venv^)...
call ".venv\Scripts\activate.bat"

echo [3/3] Menjalankan server Flask...
echo       Akses laptop : http://127.0.0.1:5000
echo       Tekan Ctrl+C untuk menghentikan server.
echo.
python app.py

echo.
pause