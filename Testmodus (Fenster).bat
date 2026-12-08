@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Bitte zuerst einmal "Start Lumen.bat" ausfuehren.
    pause
    exit /b 1
)
echo Testmodus: Leertaste/Pfeile = Szene, T = Farben, S = Schrift-Stil, L = Songtext, W = App-Fenster, Esc = beenden
".venv\Scripts\python.exe" lumen.py --window
pause
