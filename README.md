# Roblox Account Manager

Desktop-App (Windows) zum Verwalten mehrerer Roblox-Accounts.

## EXE bekommen (ohne Python beim Benutzen)
**Variante A – GitHub (kein Python nötig):** Ordner in ein neues, *privates* GitHub-Repo hochladen → Reiter „Actions“ → „Build EXE“ → „Run workflow“ → nach ca. 2 Min. unter „Artifacts“ die `RobloxAccountManager-exe` herunterladen und entpacken.

**Variante B – auf deinem Windows-PC:** Python 3.10+ installieren (Haken „Add to PATH“), dann `build.bat` doppelklicken → `dist\RobloxAccountManager.exe`. Die EXE läuft danach auf jedem Windows-PC ohne Python.

Hinweis: Manche Virenscanner melden unsignierte PyInstaller-EXEs fälschlich. Gib die EXE nur an Leute weiter, denen du vertraust – sie enthält keine deiner Accounts (die liegen in `%APPDATA%\RobloxAccountManager`).

## EXE bauen (Details)
1. Python 3.10+ installieren (Haken bei "Add to PATH").
2. `build.bat` doppelklicken -> `dist\RobloxAccountManager.exe`.

Alternativ: Ordner auf GitHub hochladen, Workflow "Build EXE" starten, EXE als Artifact laden.

## ExoPanda-Accounts importieren
ExoPanda verschluesselt seine `.cookie`-Dateien mit DPAPI **und einer eigenen Zusatzkennung (Entropie)**. Ohne diese Kennung kann dieser Manager sie nicht entschluesseln (DPAPI-Fehler 0xd). Wege: **Browser-Login** (immer moeglich), ExoPandas eigene Export-/Backup-Funktion, oder `tools\exopanda_export.py` (siehe `tools\README_IMPORT.txt`). Kennst du die Entropie, trag sie im Import-Dialog unter „Zusatz-Schluessel" ein.

## Fehlersuche bei der EXE
Geht die EXE sofort wieder zu bzw. bleibt ein schwarzes Fenster offen: `build-debug.bat` ausfuehren -> `dist\RobloxAccountManager-debug.exe` starten -> die rote Fehlermeldung steht im Fenster und zusaetzlich in `%APPDATA%\RobloxAccountManager\crash.txt`.

## Lizenz und Herkunft

Dieses Projekt basiert auf [niccsprojects/Roblox-Account-Manager](https://github.com/niccsprojects/Roblox-Account-Manager), das unter GPL-3.0 steht. Auch diese Version steht unter GPL-3.0. Der Quellcode ist öffentlich, die Lizenzdatei `LICENSE` gehört ins Repo.

## Setup-Installer (ab 2.6)

Im Release liegt neben der EXE auch `RobloxAccountManager-Setup.exe`. Der Installer fragt den Ordner und optional eine Desktop-Verknüpfung ab. Er richtet das Startmenü ein und deinstalliert sauber. Accounts und Einstellungen in `%APPDATA%\RobloxAccountManager` bleiben beim Deinstallieren erhalten.

## Neu in 2.5.1

- Fehler behoben: Beim Installieren eines Updates erschien ein schwarzes Konsolenfenster (`find "…"`), und das Update blieb hängen. Der Installer läuft jetzt ohne Zusatzfenster und ersetzt die EXE, sobald sie nicht mehr gesperrt ist.
- **Wichtig:** Ein Update von 2.5.0 auf 2.5.1 kann der fehlerhafte Installer von 2.5.0 nicht sauber ausführen. Lade einmalig die 2.5.1-EXE von der Release-Seite herunter und ersetze damit die alte Datei. Danach laufen Updates normal.

## Neu in 2.5: Design und Sicherheit

- Accounts als Liste (wie im Original): Mehrfachauswahl mit Strg und Umschalt, Doppelklick startet, Rechtsklick öffnet das Menü.
- Dunkle Farben des Originals, ohne Emojis und Verzierungen.
- Einstellungen (`Settings.json`) und Bibliothek (`Library.json`) werden per Windows (DPAPI) verschlüsselt. Alte Klartext-Dateien werden weiter gelesen und beim nächsten Speichern umgestellt.
- Passwort-Verschlüsselung braucht mindestens 8 Zeichen.
- Das Protokoll schwärzt Cookie-Werte, bevor es geschrieben wird.

## Updates (ab 2.4)

- Beim Start sucht der Manager im Hintergrund nach einer neuen Version im GitHub-Repo `lukasdergoat08/RobloxACCManger` (Einstellungen → Allgemein → „Beim Start nach Updates suchen“).
- Manuell: Werkzeuge → „Auf Updates prüfen“.
- Vor dem Installieren fragt der Manager nach. Mit „Updates ohne Rückfrage installieren“ geht es automatisch.
- Heruntergeladen wird das ZIP `RobloxAccountManager-win64.zip` aus dem Release. Ohne passende SHA-256-Prüfsumme (`RobloxAccountManager-win64.zip.sha256`) wird nichts installiert.
- Der alte Programmordner bleibt als `RobloxAccountManager.bak` erhalten. Accounts, Cookies und Einstellungen liegen in `%APPDATA%` und bleiben unberührt.
- Automatische Updates funktionieren nur, wenn das Programm in einem Ordner namens `RobloxAccountManager` liegt, also über den Setup-Installer installiert wurde.

**Damit Updates funktionieren, muss das Release so aussehen:**
1. Die Versionsnummer in `ram/__init__.py` erhöhen. Der Build-Workflow legt dann automatisch das Release `vX.Y.Z` an.
2. Im Release liegen `RobloxAccountManager-win64.zip`, die `.sha256`-Datei und `RobloxAccountManager-Setup.exe`.

**Wichtig nach 2.7:** Ab Version 2.7 gibt es nur noch den Ordner-Build. Einmalig den Setup-Installer 2.7 installieren, danach laufen Updates automatisch.

## Neu in 2.3: AFK-Modus und Ein-Klick-Start
- **AFK-Modus** (Seite „AFK-Modus“): drückt in zufälligen Abständen (einstellbar, z. B. alle 5–10 Min.) eine harmlose Taste in allen Roblox-Fenstern. Taste wählbar (F15, F16, Shift, Strg, Leertaste). Modus „Hintergrund“ wechselt den Fokus nicht, „Vordergrund“ holt jedes Fenster kurz nach vorne. Ein-/Ausschalten per Schalter, Live-Status in der Seitenleiste, Button „Jetzt einmal drücken“, Option „Beim Start aktivieren“.
- **Alle Accounts starten** (Accounts-Seite oben und AFK-Seite): startet alle gültigen Accounts nacheinander mit Place-ID, Job-ID und Data aus dem Start-Feld. Schaltet bei Bedarf Multi Roblox ein. „Alle starten + AFK“ startet zusätzlich den AFK-Modus.
- Einstellungen: neue Kategorie „AFK-Modus“.
- Hinweis: Der AFK-Modus funktioniert nur unter Windows. Ob Roblox eine Taste als Aktivität wertet, hängt vom Spiel ab. Automatisierung ist in manchen Spielen nach den Roblox-Regeln nicht erlaubt.
- Tests: `python tests/test_afk.py`, `python tests/gui/test_gui_stub.py`

## Neu in 2.2 (komplett neue Oberfläche)
- **Design:** Seitenleiste, Karten statt Tabellen, Statistik-Kacheln, abgerundete Buttons, farbige Meldungen unten rechts. Schrift- und Kartengröße lassen sich live ändern.
- **Accounts:** Karten mit Avatar, Status-Punkt, Gruppe, Premium und Aktivität. Auswahl mit Klick, Strg und Umschalt. Doppelklick-Aktion einstellbar.
- **Einstellungen** in Kategorien: Allgemein, Darstellung, Sicherheit, Netzwerk, Backup & Daten, Protokoll. Neu sind u. a. regelmäßige Prüfung im Hintergrund, Startseite, Schriftgröße, Kartengröße, Meldungsdauer, automatische Sperre mit Passwort, Zeitlimit und Wiederholungen für Anfragen, Proxy, Anzahl der Sicherungen, Protokoll ein/aus und Zurücksetzen.
- **Werkzeuge:** Kacheln für Backup, Import/Export (auch der Einstellungen), CSV, Roblox schließen, Fenster-Raster, Logs, Verlauf und Ordner.
- Tests: `python tests/test_logic.py`, `python tests/test_importer.py`, `python tests/test_flags.py`, `python tests/test_private_join.py`

## Neu in 2.1
- **Import aus Dateien/Ordnern** (Accounts → „Importieren“): `.cookie`, `.txt`, `.csv`, `.json`. Ein Ordner mit `accounts.json` + `u<UserID>.cookie`-Dateien wird komplett eingelesen, Name/Gruppe/Notiz aus der JSON werden zugeordnet, Dubletten fallen weg, optional werden die Cookies beim Import geprüft.
- **Neue Oberfläche**: Karten-Liste mit runden Avataren, Status-Punkt, Gruppen-/Premium-Pills, Mehrfachauswahl (Strg/Umschalt), moderne Schalter statt Häkchen.
- **Seite „Grafik“**: 16 Client-Flags (FPS-Limit auch >240, MSAA, Schatten, Gras, Textur, Beleuchtung, Grafik-API …) je mit Schalter, 5 Presets + eigene Presets, Preset pro Account, eigener JSON-Flag-Editor, Roblox-Optionen (Qualität, Vollbild, Lautstärke, Maus). Flags werden vor jedem Start neu geschrieben; vom Manager gesetzte Flags lassen sich sauber wieder entfernen.
- Werkzeuge: Roblox-Fenster als Raster anordnen.
- Tests: `python tests/test_importer.py`, `python tests/test_flags.py`

## Neu in 2.0
**Design:** Seitenleiste, runde Buttons, Karten-Layout, Toast-Meldungen, 5 Themes (Dunkel, Mitternacht, Wald, Rose, Hell) und 7 Akzentfarben – live umschaltbar.

**Accounts:** Avatar + Detailpanel, Robux/Premium/Freunde, Status-Prüfung (parallel), Aktivität (Offline/Online/Im Spiel), Favoriten, Gruppen-Filter, Sortierung per Spaltenkopf, Mehrfachauswahl, Gruppe per Untermenü, Profil im Browser öffnen, Kopieren (Name/ID/Link/Cookie mit Auto-Löschen der Zwischenablage), Cookie-Import aus Textdatei (auch `name:pw:cookie`-Zeilen), Auto-Prüfung beim Start.

**Spielstart:** Start-Profile (Place/Job/Data speichern), Spiele-Bibliothek mit Name, Spielerzahl, Besuchen, Server-Browser (Sortierung, „kleinster Server“, gezielt per Job-ID beitreten), „Auswahl in den Server eines Accounts holen“, Verlauf mit Neustart per Doppelklick, zufällige Zusatzpause zwischen Starts.

**Werkzeuge:** Statistik, verschlüsseltes Backup (Export/Import mit Passwort), automatische Backups (stündlich, letzte 10), CSV-Export ohne Cookies, alle Roblox-Clients schließen, Ordner/Logs öffnen.

**Komfort:** Tastenkürzel (Strg+F Suche, Strg+N Browser-Login, F5 prüfen, Entf entfernen, Enter beitreten, Strg+1…6 Seiten, Strg+A alles auswählen), Fenstergröße wird gemerkt.

## Funktionen
- Accounts per Browser-Login (Chrome/Edge/Brave, frisches Profil, 2FA moeglich) oder per Cookie hinzufuegen und pruefen
- Gruppen, Notizen, Suche, Zuletzt-benutzt
- Spiel beitreten: Place-ID, Job-ID, Private-Server-Link (alt + neuer Share-Link) oder nur der Code (auch `vip:<Code>`); mehrere Accounts nacheinander
  - Nackter Code: Ziffern-Code (privateServerLinkCode) + Place-ID, oder 32-stelliger Share-Code (Place-ID wird automatisch ermittelt)
  - Zugangscode wird pro Account automatisch geholt, Einladungs-Einstellung bei Bedarf auf 'Alle Nutzer' gestellt
- Tests: `python tests/test_private_join.py` und `python tests/test_logic.py`
- Multi Roblox (Mutex), in den Einstellungen aktivierbar
- Spiel-Code (z. B. Notruf Hamburg): Feld **Data** wie im Original, z. B. `joinCode=nn1huu3u` oder nur `nn1huu3u` -> wird beim Start als Launch-Data mitgegeben, das Spiel tritt selbst dem Server bei (kein F8, keine Klicks)
- Grafik & FPS: FPS-Limit (global + pro Account), Qualität, Vollbild, Lautstärke
- Log bei Problemen: %APPDATA%\RobloxAccountManager\log.txt
- Verschluesselung lokal: Windows-DPAPI oder eigenes Passwort

Daten liegen in `%APPDATA%\RobloxAccountManager`. Cookies niemals weitergeben.
