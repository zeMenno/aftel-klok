@echo off
REM Bouw Aftelklok naar één .exe (Windows). Vereist: pip install pyinstaller
echo Building Aftelklok.exe ...
python -m PyInstaller --onefile --windowed --name Aftelklok main.py
if %ERRORLEVEL% equ 0 (
    echo.
    echo Klaar. Start met: dist\Aftelklok.exe
) else (
    echo Build mislukt.
    exit /b 1
)
