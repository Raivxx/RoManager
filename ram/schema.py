"""Einstellungen als Daten (ohne Tkinter): Gliederung, Bezeichnungen und Prüfung der Werte.

Die Webansicht baut ihre Einstellungsseite aus dieser Liste. Die Tk-Version hat ihre eigene Liste
in settingspage.py; Darstellungs-Optionen (Theme, Schrift) gibt es in der Webansicht nicht."""
from .afk import KEYS, MODES

# Akzentfarben (Namen wie in der Tk-Oberfläche, ram/theme.py). Die Qt-Oberfläche hat dieselben Farben.
ACCENT_NAMES = ["Türkis", "Blau", "Violett", "Grün", "Pink", "Orange", "Rot"]

# Sortierungen der Kontenliste (gleiche Namen wie in ram/bridge.py, SORTS).
SORT_NAMES = ["Name", "Gruppe", "Robux", "Zuletzt benutzt", "Favoriten zuerst", "Status", "Aktivität"]

# Seiten der Oberfläche, die als Startseite gewählt werden können.
START_PAGES = [["Konten", "accounts"], ["Spiele", "games"], ["Server", "servers"], ["Verlauf", "history"],
               ["AFK-Modus", "afk"], ["Grafik", "graphics"], ["Werkzeuge", "tools"]]

# (Schlüssel, Art, Bezeichnung, Hinweis, Zusatz, nur_mit_updates)
#   Art: bool | int (Zusatz = (min, max)) | choice (Zusatz = Liste von [Anzeige, Wert]) | text
_ITEMS = [
    ("Allgemein", [
        ("multi_roblox", "bool", "Multi Roblox", "Mehrere Roblox-Fenster gleichzeitig. Roblox vorher ganz schließen.", None, False),
        ("auto_check", "bool", "Beim Start prüfen", "Alle Cookies werden beim Öffnen automatisch geprüft.", None, False),
        ("check_interval", "int", "Regelmäßig prüfen (Minuten)", "0 = aus. Prüft im Hintergrund in diesem Abstand.", (0, 1440), False),
        ("dblclick_action", "choice", "Doppelklick auf Account", "Was beim Doppelklick auf eine Karte passiert.",
         [["Beitreten", "Beitreten"], ["Profil öffnen", "Profil öffnen"], ["Nichts", "Nichts"]], False),
        ("start_page", "choice", "Startseite", "Welche Seite beim Start geöffnet wird.", START_PAGES, False),
        ("launch_delay", "int", "Pause zwischen Starts (Sek.)", "Wartezeit, bevor der nächste Account startet.", (0, 120), False),
        ("launch_jitter", "int", "Zufällige Zusatzpause (Sek.)", "Macht die Starts unregelmäßiger.", (0, 60), False),
        ("keep_history", "bool", "Verlauf speichern", "Merkt sich die letzten 200 Starts.", None, False),
        ("confirm_delete", "bool", "Vor dem Entfernen fragen", "Bestätigung, bevor Accounts gelöscht werden.", None, False),
        ("notify_expired", "bool", "Warnung bei abgelaufenen Konten", "Meldet sich, wenn eine automatische Prüfung abgelaufene Konten findet.", None, True),
        ("update_check", "bool", "Beim Start nach Updates suchen", "Prüft das GitHub-Repo im Hintergrund.", None, True),
        ("auto_update", "bool", "Updates ohne Rückfrage installieren", "Aus: vorher fragen. Ein Update startet das Programm neu.", None, True),
        ("start_maximized", "bool", "Fenster beim Start maximieren", "Der Manager öffnet sich über den ganzen Bildschirm.", None, False),
        ("default_sort", "choice", "Sortierung beim Start", "Wie die Kontenliste sortiert ist, wenn der Manager öffnet.",
         [[n, n] for n in SORT_NAMES], False),
        ("confirm_start_all", "bool", "Vor „Alle starten“ nachfragen", "Eine Rückfrage, bevor alle gültigen Accounts auf einmal starten.", None, False),
    ]),
    ("Oberfläche", [
        ("accent", "choice", "Akzentfarbe", "Farbe für Schaltflächen und Hervorhebungen. Wirkt nach dem Speichern.",
         [[n, n] for n in ACCENT_NAMES], True),
        ("font_scale", "choice", "Schriftgröße", "Größe aller Texte. Wirkt nach dem Speichern.",
         [["Klein", 0.9], ["Normal", 1.0], ["Groß", 1.15]], False),
        ("ui_motion", "choice", "Bewegung", "Wie stark Seiten, Schalter und Meldungen gleiten. Aus = alles sofort.",
         [["Normal", "normal"], ["Dezent", "dezent"], ["Aus", "aus"]], False),
        ("toast_ms", "choice", "Dauer der Meldungen", "Wie lange kurze Hinweise unten im Fenster stehen. "
                                                       "Warnungen bleiben mindestens 6 Sekunden.",
         [["Kurz (2 Sek.)", 2000], ["Normal (3,2 Sek.)", 3200], ["Lang (6 Sek.)", 6000]], False),
    ]),
    ("Tastenkürzel", [
        ("key_search", "text", "Schnellsuche", "Zum Beispiel Ctrl+F. Leer = kein Kürzel.", None, True),
        ("key_new", "text", "Konto hinzufügen", "Zum Beispiel Ctrl+N.", None, True),
        ("key_check", "text", "Ausgewählte prüfen", "Zum Beispiel F5.", None, True),
        ("key_launch", "text", "Ausgewählte starten", "Zum Beispiel Return oder Ctrl+R.", None, True),
    ]),
    ("AFK-Modus", [
        ("afk_autostart", "bool", "Beim Start aktivieren", "Der AFK-Modus läuft sofort nach dem Öffnen des Managers.", None, False),
        ("afk_key", "choice", "Taste", "Wird in jedem Roblox-Fenster gedrückt. F15/F16 tun im Spiel meist nichts.",
         [[k, k] for k in KEYS], False),
        ("afk_mode", "choice", "Modus", "Hintergrund: ohne Fokuswechsel. Vordergrund: holt jedes Fenster kurz nach vorne.",
         [[m, m] for m in MODES], False),
        ("afk_min", "int", "Mindestabstand (Min.)", "Untere Grenze des zufälligen Abstands.", (1, 60), False),
        ("afk_max", "int", "Höchstabstand (Min.)", "Obere Grenze des zufälligen Abstands.", (1, 120), False),
    ]),
    ("Sicherheit", [
        ("use_password", "bool", "Passwort-Verschlüsselung", "Accounts mit eigenem Passwort (AES) verschlüsseln. "
                                                             "Ohne Passwort schützt nur Windows (DPAPI).", None, False),
        ("lock_minutes", "int", "Automatisch sperren (Min.)", "0 = nie. Braucht die Passwort-Verschlüsselung.", (0, 240), False),
        ("clipboard_clear", "int", "Zwischenablage leeren nach (Sek.)", "Gilt für kopierte Cookies. 0 = nie.", (0, 600), False),
        ("confirm_cookie_copy", "bool", "Warnung vor Cookie-Kopie", "Fragt nach, bevor ein Cookie in die Zwischenablage kommt.", None, False),
    ]),
    ("Netzwerk", [
        ("http_timeout", "int", "Zeitlimit Anfragen (Sek.)", "Wie lange auf Roblox gewartet wird.", (5, 120), False),
        ("rate_retries", "int", "Wiederholungen bei Rate-Limit", "Wie oft bei „zu viele Anfragen“ erneut versucht wird.", (0, 6), False),
        ("proxy", "text", "Proxy", "Optional, z. B. http://host:port. Wirkt nach einem Neustart.", None, False),
    ]),
    ("Roblox", [
        ("roblox_version", "choice", "Roblox-Version",
         "Automatisch: Roblox wählt die neueste Version. Eine feste Version wird direkt gestartet (experimentell).",
         [["Automatisch", "auto"], ["Eigene Datei", "custom"]], False),
        ("roblox_custom_exe", "text", "Eigene RobloxPlayerBeta.exe",
         "Pfad zur Datei, wenn du „Eigene Datei“ wählst. Nur mit dieser Auswahl aktiv.", None, False),
        ("skip_open", "bool", "Bereits offene Accounts überspringen",
         "Startet keine Accounts, die laut Roblox schon im Spiel sind. Aus = alle markierten Accounts starten.", None, False),
    ]),
    ("Backup & Daten", [
        ("auto_backup", "bool", "Automatisch sichern", "Stündliche Sicherung der Accounts-Datei.", None, False),
        ("backup_keep", "int", "Anzahl Sicherungen", "Ältere automatische Sicherungen werden gelöscht.", (1, 50), False),
    ]),
    ("Protokoll", [
        ("log_enabled", "bool", "Protokoll schreiben", "Schreibt Ereignisse in log.txt im Datenordner.", None, False),
    ]),
]


ROBLOX_VERSION_KEY = "roblox_version"


def schema(updates: bool = True, versions: list | None = None) -> list:
    """Gliederung für die Oberfläche. Ohne Updates fallen die Update-Schalter weg.
    versions: Auswahl [[Anzeige, Wert], …] für die Roblox-Version (kommt aus den installierten Versionen)."""
    out = []
    for title, items in _ITEMS:
        rows = []
        for key, kind, label, hint, extra, needs_updates in items:
            if needs_updates and not updates:
                continue
            row = {"key": key, "kind": kind, "label": label, "hint": hint or ""}
            if kind == "int":
                row["min"], row["max"] = extra
            elif kind == "choice":
                row["choices"] = versions if (key == ROBLOX_VERSION_KEY and versions) else extra
            rows.append(row)
        out.append({"title": title, "items": rows})
    return out


def keys(updates: bool = True, versions: list | None = None) -> dict:
    """Schlüssel -> Art, nur für die erlaubten Felder."""
    return {row["key"]: row for cat in schema(updates, versions) for row in cat["items"]}


def validate(values: dict, updates: bool = True, versions: list | None = None) -> dict:
    """Prüft die Werte aus der Oberfläche. Gibt nur bekannte Schlüssel zurück, sonst ValueError."""
    rules = keys(updates, versions)
    clean = {}
    for key, value in (values or {}).items():
        row = rules.get(key)
        if row is None:
            continue
        kind = row["kind"]
        if kind == "bool":
            clean[key] = bool(value)
        elif kind == "int":
            try:
                n = int(float(value or 0))
            except (TypeError, ValueError):
                raise ValueError(f"„{row['label']}“ braucht eine ganze Zahl")
            if not row["min"] <= n <= row["max"]:
                raise ValueError(f"„{row['label']}“ muss zwischen {row['min']} und {row['max']} liegen")
            clean[key] = n
        elif kind == "choice":
            allowed = [v for _label, v in row["choices"]]
            if value not in allowed:
                raise ValueError(f"„{row['label']}“: unbekannte Auswahl")
            clean[key] = value
        else:
            clean[key] = str(value or "").strip()
    if "afk_min" in clean and "afk_max" in clean and clean["afk_max"] < clean["afk_min"]:
        raise ValueError("Höchstabstand muss größer oder gleich dem Mindestabstand sein")
    return clean
