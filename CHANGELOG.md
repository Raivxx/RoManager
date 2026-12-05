# Changelog

Die Änderungen jeder Version. Das Update-Fenster des Programms zeigt den Abschnitt der neuen Version,
und dieselben Zeilen stehen in der Beschreibung des GitHub-Releases.

## 2.19.1 (05.12.2026)

### Geändert
- „Neues Konto“ nimmt jetzt eine Liste wie der Benutzer:Passwort-Login: eine Zeile benutzername:passwort pro Konto, bis zu 5 auf einmal. Die Registrierung öffnet sich nacheinander für jedes Konto; schlägt eines fehl, geht es mit dem nächsten weiter. Fehlerhafte Zeilen werden vorher mit Zeilennummer gemeldet.

## 2.19.0 (05.12.2026)

### Neu
- Neues Konto erstellen: im Menü „Hinzufügen“ oder im Reiter „Neues Konto“. Du wählst Benutzername und Passwort, die Roblox-Registrierung öffnet sich im sicheren Browser und beides ist schon eingetragen. Geburtsdatum, „Registrieren“ und CAPTCHA erledigst du im Browser, danach wird das Konto automatisch übernommen. Das Passwort wird nicht gespeichert.
- Benutzername und Passwort werden vorher nach den Roblox-Regeln geprüft (3–20 Zeichen, höchstens ein _, Passwort ab 8 Zeichen).

### Geändert
- Das Fenster „Konten importieren“ heißt jetzt „Konten hinzufügen“.

## 2.18.1 (02.12.2026)

### Behoben
- Das Update brach mit „Das Setup konnte nicht alle Anwendungen automatisch schließen“ ab. Schuld war der kleine Helfer, der nach dem Beenden die Roblox-Grafikwerte zurücksetzt: Er lief aus dem Programmordner weiter. Setup und Update beenden ihn jetzt vor der Installation, auch beim Deinstallieren.

## 2.18.0 (02.12.2026)

### Neu
- Gibt es eine neue Version, erscheint oben eine Leiste mit „Ansehen und installieren“. Sie bleibt, bis du installierst oder sie wegklickst.
- Konten importieren in einem Fenster mit drei Reitern: per Cookie (mehrere auf einmal, eins pro Zeile), per Benutzer:Passwort und aus alten Kontodaten.
- Benutzer:Passwort-Login: Für jedes Konto öffnet sich der Login-Browser mit ausgefülltem Formular. CAPTCHA oder Bestätigungscode erledigst du im Browser, danach geht es von selbst weiter. Passwörter werden weder gespeichert noch protokolliert.
- Das Menü „Hinzufügen“ hat Symbole und Abschnitte: Schnell hinzufügen, Browser-Login, Benutzer:Passwort-Login, Cookie importieren, Alte Kontodaten importieren.
- Neue Knöpfe in der Werkzeugleiste der Konten: „Namen“ (Benutzername statt Alias), Akzentfarbe wählen und Protokoll öffnen.

### Geändert
- Die Einstellungen öffnen sich als Fenster über der App, mit Reitern und Symbolen je Bereich. Änderungen werden automatisch gespeichert, „Speichern“ gibt es nicht mehr.
- Dunkleres, neutrales Farbschema ohne Blaustich. Die Knöpfe der Werkzeugleiste haben einen Rahmen.

## 2.17.0 (01.12.2026)

### Neu
- Neues Design: Die Bereiche stehen jetzt in einer Seitenleiste links, mit Symbolen. Werkzeuge und Einstellungen sind darunter abgesetzt, „Sperren“ sitzt unten.
- Die Kontenliste zeigt pro Konto Avatar, Name und eine Statuszeile (Online, Im Spiel, Abgelaufen) mit Robux. Gruppen klappen mit einem Klick auf die Überschrift auf und zu.
- Konten lassen sich oben nach Status filtern: Alle, Favoriten, Abgelaufen, Im Spiel, Online, Offline.
- Die Werkzeuge sind nach Themen sortiert: Programm, Sicherung, Import & Export, Roblox und Auswertungen.

### Geändert
- Suche, Sortierung und die Startknöpfe erscheinen nur noch auf der Konten-Seite. Die anderen Seiten haben dadurch mehr Platz.
- Ruhigere Farben, größere Abstände und weniger farbige Knöpfe. Auswahl, Hover und Schalter nehmen überall die Akzentfarbe aus den Einstellungen.
- Meldungen erscheinen unten in der Mitte statt oben.
- Leere Listen (Spiele, Server, Verlauf) zeigen einen Hinweis statt eines leeren Rahmens.
- Neuer Sperrbildschirm.

### Behoben
- Der Detailbereich rechts in der Kontenliste wurde abgeschnitten.
- Beschriftungen auf der Grafik-Seite und in den Einstellungen brachen mitten im Wort um (zum Beispiel „FPS-Limit“).

## 2.16.5 (30.11.2026)

### Behoben
- Roblox-Optionen (Qualität, Vollbild, Lautstärke, Maus) stellt der Manager nach dem Start über den Manager wieder auf deine Werte von vorher. Schreibt Roblox sie beim Beenden erneut, prüft der Manager noch zwei Minuten lang nach und stellt sie wieder her.
- Bei Umlauten in der Windows-Meldung, die die Prüfung „läuft Roblox?“ liefert, konnte der Manager die Roblox-Optionen nicht zurücksetzen. Die Prüfung bricht jetzt nicht mehr ab.

## 2.16.4 (30.11.2026)

### Behoben
- Der Manager startet wieder. Nach dem Update auf 2.16.3 ließ er sich nicht öffnen, wenn ein FPS-Limit gesetzt war (Fehler „DFIntTaskSchedulerTargetFps“). Die einmalige Umstellung der Grafik-Werte bricht den Start jetzt nicht mehr ab. Wer 2.16.3 nicht öffnen kann, lädt 2.16.4 von der GitHub-Seite herunter.

## 2.16.3 (30.11.2026)

### Behoben
- Roblox, das du nicht über den Manager startest, nutzt wieder deine eigenen Grafikeinstellungen. Der Manager merkt sich die Werte vor jeder Änderung und stellt sie danach zurück. Werte aus früheren Versionen entfernt er beim ersten Start.
- Das Update-Fenster erscheint nicht mehr von selbst. Beim Start gibt es nur eine Meldung, wenn eine neue Version da ist. Das Fenster mit den Änderungen öffnet der Knopf „Installieren“ in den Werkzeugen.

### Geändert
- „Jetzt anwenden“ gilt für den nächsten Roblox-Start und wird danach zurückgesetzt.
- Roblox-Optionen (Qualität, Vollbild, Lautstärke, Maus), die frühere Versionen geschrieben haben, lassen sich nicht zurückholen. Einmal in Roblox neu einstellen, dann merkt sich der Manager diese Werte.

## 2.16.2 (30.11.2026)

### Geändert
- Das Update-Fenster nimmt für Akzente die Farbe aus den Einstellungen, so wie die Schaltflächen.

## 2.16.1 (30.11.2026)

### Geändert
- Werkzeuge: Die Karten stehen in drei gleich breiten Spalten. Vorher wurde eine Spalte durch den langen Text der Updates-Karte unnötig breit.
- Das Update-Fenster ist neu: Die Änderungen stehen nach Abschnitten (Neu, Geändert, Behoben), dazu Links zum Repository und zur Release-Seite. Der Installer wird vor dem Start mit einer Prüfsumme geprüft.

## 2.16.0 (29.11.2026)

### Neu
- Werkzeuge: Konten-Check zeigt abgelaufene, nie geprüfte und lange nicht benutzte Konten sowie doppelte Cookies. Er ändert nichts.
- Werkzeuge: Gruppen-Übersicht zeigt pro Gruppe die Konten, die gültigen und abgelaufenen sowie die Robux-Summe.
- Werkzeuge: Startstatistik zeigt, wie oft jedes Konto in den letzten 7 und 30 Tagen gestartet wurde.
- Werkzeuge: Verlauf als CSV speichert die letzten Starts als Tabelle für Excel. Ohne Cookies.
- Werkzeuge: Benutzernamen kopieren legt alle Namen in die Zwischenablage.
- Werkzeuge: Diagnosepaket als ZIP mit Version, Einstellungen und Protokoll, für Hilfe bei Fehlern. Ohne Cookies, Passwörter und Proxy-Adressen.
- Werkzeuge: Backup prüfen testet eine .ramb-Datei mit Passwort, ohne etwas einzuspielen.
- Werkzeuge: Speicher zeigt, wie viel Platz Konten, Backups, Browser, Protokoll und Roblox-Logs brauchen.
- Werkzeuge: Roblox-Ordner öffnen.
- Werkzeuge: Tastenkürzel zeigt die Kurzbefehle, so wie sie eingestellt sind.

### Behoben
- Eine Backup-Datei mit falschem Aufbau wird abgelehnt und zeigt eine verständliche Meldung, statt einen unklaren Fehler auszulösen.

## 2.15.0 (29.11.2026)

### Neu
- Das Update-Fenster zeigt, was die neue Version bringt, und verlinkt das GitHub-Repository und die Release-Seite.
- Die Werkzeuge-Seite hat eine Karte „Programm-Updates“. Sie zeigt die installierte Version, einen Link zum Repository und eine bereits gefundene neue Version.
- Die Beschreibung jedes GitHub-Releases nennt die Änderungen dieser Version.

### Geändert
- Der Update-Knopf heißt jetzt „Nach Updates suchen“. Die Karte nennt dazu die installierte Version.
- Das Repository heißt jetzt Raivxx/RoManager. Updates kommen weiterhin von dort; ältere Versionen folgen der Weiterleitung von GitHub.

## 2.14.8 (29.11.2026)

### Behoben
- Browser-Login: Ein Klick auf „Registrieren“ wird nicht mehr rückgängig gemacht. Bei der Registrierung zeigt das Fenster nur einen Hinweis, auf „Anmelden“ zu klicken.

## 2.14.7 (29.11.2026)

### Geändert
- Browser-Login erkennt die Registrierungsseite und schickt den Browser zur Anmeldung zurück.

## 2.14.6 (29.11.2026)

### Behoben
- Browser-Login übernimmt das Cookie erst, wenn Roblox es bestätigt hat. Der Browser bleibt bis dahin offen, zum Beispiel bei einem Bestätigungscode.

### Geändert
- Der Anzeigename ist jetzt „RoManager Manager“. Dateiname und Datenordner bleiben gleich, damit Updates und Accounts weiter funktionieren.

## 2.14.5 (29.11.2026)

### Geändert
- Die Update-Quelle zeigt auf das umbenannte GitHub-Konto. Die Links in README und Webseite passen dazu.

## 2.14.4 (29.11.2026)

### Behoben
- Browser-Login: Enter konnte den Login abbrechen, wenn das Fenster den Fokus hatte. Jetzt bricht nur der Abbrechen-Knopf ab.

### Geändert
- Das Browserfenster kommt nach dem Start nach vorn (nur Windows). Bricht ein Login ab, steht im Protokoll die letzte Seite.

## 2.14.3 (29.11.2026)

### Behoben
- Grafik: Die Schalter zeigen den richtigen Stand. Aktive Einstellungen standen vorher auf „aus“.

## 2.14.2 (29.11.2026)

### Behoben
- Der Rundgang liegt nicht mehr über der Passwort-Abfrage. Sperren beendet ihn, und er startet nicht, solange das Programm gesperrt ist.

## 2.14.1 (29.11.2026)

### Behoben
- Beim ersten Start brach die Einrichtung der Verschlüsselung mit einem Startfehler ab.

## 2.14.0 (29.11.2026)

### Neu
- Bewegung in drei Stärken (Normal, Dezent, Aus): Seitenwechsel, Unterstrich unter den Reitern, Schalter und Meldungen.
- Einstellungen als Karten mit Suche über alle Bereiche und einer Speichern-Leiste, die ungespeicherte Änderungen zählt.
- Schriftgröße, Dauer der Meldungen, Fenster beim Start maximieren, Sortierung beim Start und Rückfrage vor „Alle starten“.
- Webseite zum Programm mit Download-Knopf.

### Geändert
- Die Schnellstart-Einstellungen sind entfernt, weil der Knopf dazu nicht mehr existiert.
