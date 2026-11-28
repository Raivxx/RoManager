ExoPanda-Accounts in den Roblox Account Manager holen
=====================================================

Deine .cookie-Dateien sind mit Windows-DPAPI + einer ExoPanda-Zusatzkennung verschluesselt.
Ohne diese Kennung kann der Manager sie NICHT oeffnen (das ist Absicht und schuetzt dich).

Drei Wege, vom einfachsten zum aufwendigsten:

WEG 1 - Browser-Login (immer moeglich, kein Schluessel noetig)
  Im Manager: "Browser-Login" -> bei Roblox einloggen -> fertig. Pro Account einmal.

WEG 2 - ExoPanda selbst exportieren lassen
  Schau in ExoPanda nach einer Funktion wie "Export", "Backup" oder "Copy cookie".
  Bekommst du so Klartext-Cookies (beginnen mit _|WARNING), speichere sie in eine .txt
  (eine pro Zeile, optional "UserID:Cookie") und importiere diese .txt im Manager.

WEG 3 - Export-Skript (nur dein PC, dein Windows-Benutzer)
  1) Python 3 installieren (python.org, Haken "Add to PATH").
  2) In diesem tools-Ordner eine Eingabeaufforderung oeffnen.
  3) Ausfuehren:  python exopanda_export.py
     (oder mit Pfad:  python exopanda_export.py "C:\Users\DEIN_NAME\AppData\Local\ExoPanda\Multi\accounts")
  4) Kennst du die Zusatzkennung:  set EXO_ENTROPY=DeinWert   und Skript erneut starten.
  5) Es entsteht exported_cookies.txt -> im Manager importieren -> Datei danach LOESCHEN.

Hinweis: Niemand sollte dich nach diesen Cookies fragen. Gib sie nie weiter.
