@echo off
title Smart Parking IoT System
color 0A

echo.
echo  =====================================================
echo   SMART PARKING IoT SYSTEM — Ms Lohar 2026
echo  =====================================================
echo.

:: Check Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  [ERROR] Python is not installed or not in PATH.
    echo  Please download from: https://python.org
    echo  Make sure to check "Add Python to PATH" during install.
    pause
    exit /b 1
)

echo  [1/3] Python found. Installing dependencies...
echo.
pip install -r requirements.txt --quiet
if %errorlevel% neq 0 (
    echo  [ERROR] Failed to install dependencies.
    echo  Try running: pip install -r requirements.txt
    pause
    exit /b 1
)

echo.
echo  [2/3] Dependencies installed successfully!
echo.
echo  [3/3] Starting Smart Parking IoT Server...
echo.
echo  -------------------------------------------------------
echo   Open your browser and go to: http://127.0.0.1:5000
echo  -------------------------------------------------------
echo.
echo  Press CTRL+C to stop the server.
echo.

python app.py

pause
