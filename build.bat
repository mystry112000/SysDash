@echo off
title SysDash - Build EXE

echo ============================================
echo  SysDash - Building Windows Executable
echo ============================================
echo.

REM Check Python
where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python not found in PATH
    pause
    exit /b 1
)

REM Install dependencies
echo [1/3] Installing dependencies...
pip install -r requirements.txt
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Failed to install dependencies
    pause
    exit /b 1
)

REM Install PyInstaller
echo [2/3] Installing PyInstaller...
pip install pyinstaller
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Failed to install PyInstaller
    pause
    exit /b 1
)

REM Build
echo [3/3] Building executable...
pyinstaller --onefile --windowed --name SysDash --icon NUL --clean sysdash.py
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Build failed
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Build complete!
echo  Output: dist\SysDash.exe
echo ============================================
pause
