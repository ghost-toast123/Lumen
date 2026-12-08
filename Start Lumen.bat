@echo off
setlocal
cd /d "%~dp0"

rem Python finden (zuerst den py-Launcher, sonst python)
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo Python wurde nicht gefunden.
    echo Bitte Python 3.12 von https://www.python.org/downloads/ installieren
    echo und beim Installieren "Add python.exe to PATH" anhaken.
    pause
    exit /b 1
)

rem Beim ersten Start: eigene Umgebung anlegen und Pakete installieren
if not exist ".venv\Scripts\pythonw.exe" (
    echo Erster Start: richte Lumen ein, das dauert einen Moment ...
    %PY% -m venv .venv || goto :fehler
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
)

rem Neue oder geaenderte Pakete (z.B. nach einem Update) nachinstallieren
fc /b requirements.txt ".venv\installed.txt" >nul 2>nul
if errorlevel 1 (
    echo Installiere Pakete ...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fehler
    copy /y requirements.txt ".venv\installed.txt" >nul
)

start "" ".venv\Scripts\pythonw.exe" "%~dp0lumen.py"
exit /b 0

:fehler
echo.
echo Einrichtung fehlgeschlagen. Siehe Meldungen oben.
pause
exit /b 1
