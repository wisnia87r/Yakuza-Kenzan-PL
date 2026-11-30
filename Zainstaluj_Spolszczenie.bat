@echo off
chcp 65001 >nul
title Yakuza: Kenzan! PL — Instalator Spolszczenia
cd /d "%~dp0"

echo ============================================================
echo   Yakuza: Kenzan! PL — Instalator Spolszczenia (PC)
echo ============================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [BLAD] Nie znaleziono Pythona w systemie!
    echo.
    echo 1. Pobierz i zainstaluj Python 3.11+ ze strony https://www.python.org/downloads/
    echo 2. WAZNE: Podczas instalacji ZAZNACZ pole "Add python.exe to PATH" na dole okna!
    echo 3. Po instalacji uruchom ten plik ponownie.
    echo.
    pause
    start "" "https://www.python.org/downloads/"
    exit /b 1
)

python -c "import PIL, customtkinter" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Pierwsze uruchomienie — instaluje biblioteki graficzne (Pillow, CustomTkinter)...
    python -m pip install --quiet Pillow customtkinter
    if errorlevel 1 (
        echo [BLAD] Nie udalo sie zainstalowac Pillow. Sprawdz polaczenie z internetem.
        pause
        exit /b 1
    )
)

echo [INFO] Uruchamiam graficzny instalator spolszczenia...
python "%~dp0instalator_gui.py"
if errorlevel 1 (
    echo.
    echo [BLAD] Instalator zakonczyl sie z bledem.
    pause
)
