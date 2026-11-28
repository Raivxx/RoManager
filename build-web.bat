@echo off
setlocal
title RobloxAccountManagerWeb.exe bauen
REM Baut dist\RobloxAccountManagerWeb.exe - die Variante mit Weboberflaeche (pywebview).
REM Nutzt WebView2 (bei Windows 10/11 meist schon installiert). Eigene Datei, die Tk-Version bleibt unberuehrt.
REM Diese Variante hat KEINE Auto-Updates (die laufen ueber die Tk-EXE) - Updates kommen manuell.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY (
    echo Python fehlt - wird jetzt automatisch installiert ^(einmalig, nur zum Bauen^)...
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements || goto :nowinget
    set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)

"%PY%" --version >nul 2>nul || %PY% --version >nul 2>nul || goto :nopython
echo Installiere Bau-Werkzeuge...
%PY% -m pip install --upgrade pip >nul
%PY% -m pip install -r requirements.txt || goto :err
echo Baue Web-EXE (dauert 1-2 Minuten)...
%PY% -m PyInstaller --noconsole --onefile --clean --name RobloxAccountManagerWeb --icon assets/app.ico --add-data "assets/app.ico;assets" --add-data "assets/logo.png;assets" --add-data "webui;webui" --collect-submodules webview --hidden-import websocket main_web.py || goto :err
echo.
echo ===============================================
echo  FERTIG: dist\RobloxAccountManagerWeb.exe
echo  Diese eine Datei laeuft ohne Python (WebView2 noetig).
echo ===============================================
explorer dist
pause
exit /b 0

:nowinget
echo winget nicht verfuegbar. Bitte Python 3.12 von python.org installieren (Haken "Add to PATH") und build-web.bat erneut starten.
pause
exit /b 1
:nopython
echo Python wurde installiert, ist aber noch nicht im PATH. Bitte build-web.bat einfach NOCH EINMAL starten.
pause
exit /b 1
:err
echo.
echo FEHLER beim Bauen - bitte die letzten Zeilen oben kopieren und schicken.
pause
exit /b 1
