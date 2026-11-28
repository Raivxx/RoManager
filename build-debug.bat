@echo off
setlocal
title RobloxAccountManager (Debug/Konsole) bauen
REM Baut eine EXE MIT Konsolenfenster, damit man Startfehler sieht.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY ( echo Bitte zuerst build.bat starten ^(installiert Python^). & pause & exit /b 1 )
%PY% -m pip install -r requirements.txt || goto :err
REM --console statt --noconsole: Fehler bleiben im Fenster sichtbar
%PY% -m PyInstaller --console --onefile --clean --name RobloxAccountManager-debug --icon assets/app.ico --add-data "assets/app.ico;assets" --add-data "assets/logo.png;assets" --hidden-import websocket main.py || goto :err
echo.
echo Fertig: dist\RobloxAccountManager-debug\RobloxAccountManager-debug.exe
echo Starte sie per Doppelklick. Wenn ein Fehler kommt, bleibt er im Fenster stehen - abschreiben/abfotografieren.
explorer dist
pause
exit /b 0
:err
echo FEHLER beim Bauen - letzte Zeilen oben schicken.
pause
exit /b 1
