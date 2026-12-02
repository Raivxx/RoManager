"""Automatische Updates ueber GitHub-Releases.

Ein Release enthaelt genau eine Datei: RobloxAccountManager.exe. Sie ist ein Installer, den man doppelklickt.
Die SHA-256-Pruefsumme des Installers steht in der Beschreibung des Releases.
Ablauf: neuestes Release lesen -> Version vergleichen -> Installer laden und pruefen ->
beim Beenden startet ein Hilfsskript den Installer still, der das Programm aktualisiert, und startet es neu.
Accounts, Cookies und Einstellungen liegen in %APPDATA% und bleiben unberuehrt.

Schutz: nur GitHub-Adressen, die Pruefsumme muss stimmen, und die Datei muss ein Programm sein (MZ-Kopf).
Das schuetzt vor Uebertragungsfehlern und Manipulation unterwegs, nicht davor, dass jemand mit
Schreibzugriff aufs Repo ein boeses Release hochlaedt - deshalb 2FA am GitHub-Konto."""
import hashlib, json, ntpath, os, re, subprocess, sys, urllib.error, urllib.request
from urllib.parse import urlsplit

from . import __version__
from .storage import APPDIR

UPDATE_REPO = "Raivxx/RoManager"  # Repo umbenannt (frueher Raivxx/RobloxACCManger); alte Versionen folgen der Weiterleitung
SETUP_NAME = "RobloxAccountManager.exe"  # der Installer ist die einzige Release-Datei
FOLDER = "RobloxAccountManager"
EXE_NAME = "RobloxAccountManager.exe"
MAX_SETUP = 400 * 1024 * 1024
MIN_SETUP = 2 * 1024 * 1024
UPDATE_DIR = os.path.join(APPDIR, "update")
ALLOWED_HOSTS = {
    "api.github.com", "github.com", "objects.githubusercontent.com",
    "release-assets.githubusercontent.com", "github-releases.githubusercontent.com",
}
UA = "RobloxAccountManager-Updater"
CREATE_NO_WINDOW = 0x08000000  # kein Konsolenfenster, auch nicht fuer Kind-Programme
NOTES_START, NOTES_END = "<!-- changelog -->", "<!-- /changelog -->"  # Markierungen um die Aenderungen im Release
MAX_NOTES = 4000  # Zeichen; mehr passt nicht sinnvoll in das Update-Fenster
NO_NOTES = "Zu dieser Version gibt es keine Liste der Änderungen. Die Details stehen auf der Release-Seite."


class UpdateError(Exception):
    pass


def supported():
    """Automatische Updates gibt es nur fuer das fertige Programm unter Windows."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def parse_version(text):
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(text or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(remote, local=None):
    r, loc = parse_version(remote), parse_version(local or __version__)
    return bool(r and loc and r > loc)


def parse_setup_hash(notes):
    """Liest die SHA-256-Pruefsumme des Installers aus der Beschreibung des Releases."""
    m = re.search(r"SHA256[^\n]*?\b([0-9a-fA-F]{64})\b", str(notes or ""))
    return m.group(1).lower() if m else ""


def repo_url() -> str:
    """Startseite des GitHub-Repositorys, in dem die Releases liegen."""
    return f"https://github.com/{UPDATE_REPO}"


def display_notes(body) -> str:
    """Die Aenderungen aus der Release-Beschreibung, so wie das Update-Fenster sie zeigt.
    Gezaehlt wird nur der Text zwischen den Markierungen; Pruefsumme und Installationshinweis stehen ausserhalb."""
    text = str(body or "").replace("\r\n", "\n")
    start = text.find(NOTES_START)
    end = text.find(NOTES_END, start + len(NOTES_START)) if start >= 0 else -1
    if start < 0 or end < 0:
        return ""
    text = text[start + len(NOTES_START):end].strip()
    if len(text) > MAX_NOTES:
        cut = text[:MAX_NOTES]
        nl = cut.rfind("\n")
        if nl > MAX_NOTES // 2:  # lieber an einer Zeile enden als mitten im Satz
            cut = cut[:nl]
        text = cut.rstrip() + "\n\n…"
    return text


def plain_notes(md) -> str:
    """Dieselben Aenderungen als Klartext, fuer Fenster ohne Formatierung (Tk-Fallback)."""
    lines = []
    for line in str(md or "").split("\n"):
        line = re.sub(r"^\s*#{1,6}\s*", "", line)
        line = re.sub(r"^\s*[-*]\s+", "• ", line)
        lines.append(line.replace("**", ""))
    return "\n".join(lines).strip()


def _plain_line(text) -> str:
    """Ein Stueck Markdown als Text: Links bleiben als Wort, Fettdruck und Code verschwinden."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", str(text or ""))
    return re.sub(r"\*\*|`", "", text).strip()


def sections(md) -> list:
    """Die Aenderungen nach Abschnitten: [(Ueberschrift, [Punkt, ...]), ...]. Jede Ueberschrift (###) beginnt
    einen Abschnitt, jede Zeile darunter wird ein Punkt. Ohne Ueberschrift heisst der Abschnitt „Änderungen“.
    Markierungen des Release-Textes und leere Abschnitte fallen weg."""
    groups, title, items = [], "", []
    for raw in str(md or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line or line in (NOTES_START, NOTES_END):
            continue
        head = re.match(r"#{1,6}\s+(.*)$", line)
        if head:
            if items:
                groups.append((title or "Änderungen", items))
            title, items = _plain_line(head.group(1)), []
            continue
        text = _plain_line(re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", line))
        if text:
            items.append(text)
    if items:
        groups.append((title or "Änderungen", items))
    return groups


def host_ok(url):
    p = urlsplit(url or "")
    return p.scheme == "https" and (p.hostname or "") in ALLOWED_HOSTS


def _open(url, timeout=15):
    if not host_ok(url):
        raise UpdateError("Unerlaubte Adresse – Update abgelehnt")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("Im Repo gibt es noch kein Release (HTTP 404)")
        if e.code == 403:
            raise UpdateError("GitHub bremst gerade (zu viele Anfragen) – später erneut versuchen")
        raise UpdateError(f"GitHub antwortet mit HTTP {e.code}")
    except urllib.error.URLError as e:
        raise UpdateError(f"Keine Verbindung zu GitHub: {e.reason}")
    if not host_ok(resp.geturl()):
        resp.close()
        raise UpdateError("Unerlaubte Weiterleitung – Update abgelehnt")
    return resp


def latest_release() -> dict:
    with _open(f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest") as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    tag = str(data.get("tag_name") or "")
    body = data.get("body") or ""
    assets = {a.get("name"): a.get("browser_download_url") for a in data.get("assets") or []}
    return {"tag": tag, "version": tag.lstrip("vV"), "name": data.get("name") or tag,
            "notes": display_notes(body), "setup": assets.get(SETUP_NAME),
            "hash": parse_setup_hash(body), "page": data.get("html_url") or ""}


def check():
    """None, wenn das Programm aktuell ist. Sonst das Release als dict. Wirft UpdateError."""
    rel = latest_release()
    if not parse_version(rel["version"]):
        raise UpdateError("Der Release-Tag ist keine Versionsnummer (z. B. v2.7.0)")
    if not is_newer(rel["version"]):
        return None
    if not rel["setup"] or not rel["hash"]:
        raise UpdateError("Neues Release, aber der Installer oder die Prüfsumme fehlt – Update abgelehnt")
    return rel


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def download(rel, progress=lambda done, total: None) -> str:
    """Laedt den Installer, prueft SHA-256 und Programmkopf. Gibt den Pfad der Datei zurueck."""
    os.makedirs(UPDATE_DIR, exist_ok=True)
    expected = (rel.get("hash") or "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise UpdateError("Die Prüfsumme im Release ist ungültig – Update abgelehnt")
    part = os.path.join(UPDATE_DIR, SETUP_NAME + ".part")
    h, done = hashlib.sha256(), 0
    try:
        with _open(rel["setup"], timeout=30) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_SETUP:
                    raise UpdateError("Der Installer ist unerwartet groß – Update abgelehnt")
                h.update(chunk)
                f.write(chunk)
                progress(done, total)
        if h.hexdigest() != expected:
            raise UpdateError("Prüfsumme stimmt nicht – Download verworfen")
        if os.path.getsize(part) < MIN_SETUP:
            raise UpdateError("Der Installer ist zu klein – Update abgelehnt")
        with open(part, "rb") as f:
            if f.read(2) != b"MZ":
                raise UpdateError("Die Datei ist kein Programm – Update abgelehnt")
    except BaseException:
        _rm(part)
        raise
    dest = os.path.join(UPDATE_DIR, SETUP_NAME)
    os.replace(part, dest)
    return dest


def app_exe() -> str:
    """Pfad der installierten EXE. Nur wenn sie in einem Ordner namens RobloxAccountManager liegt,
    also ueber den Setup-Installer installiert wurde."""
    path = os.path.abspath(sys.executable)
    if os.path.basename(os.path.dirname(path)) != FOLDER:
        raise UpdateError("Das Programm wurde nicht über den Setup-Installer installiert – Update abgelehnt. "
                          "Bitte einmal den Installer aus dem Release nutzen.")
    return path


def batch_script(setup: str, exe: str) -> str:
    """Hilfsskript ohne Pipes und ohne Zusatzfenster: wartet, bis das Programm beendet ist,
    fuehrt den Installer still aus und startet das aktualisierte Programm."""
    return ("@echo off\r\n"
            "chcp 65001 >nul\r\n"
            f'set "SETUP={setup}"\r\n'
            f'set "APP={exe}"\r\n'
            "ping -n 4 127.0.0.1 >nul\r\n"
            # Der Grafik-Helfer (gleiche EXE mit --gfx-restore) läuft nach dem Beenden weiter und sperrt die Dateien.
            # Der Manager selbst ist hier schon zu, also alle Instanzen beenden. Ohne Pipe, ohne Zusatzfenster.
            f'taskkill /F /IM "{ntpath.basename(exe)}" >nul 2>nul\r\n'
            "ping -n 2 127.0.0.1 >nul\r\n"
            '"%SETUP%" /VERYSILENT /SUPPRESSMSGBOX /NORESTART /CLOSEAPPLICATIONS\r\n'
            'start "" "%APP%"\r\n'
            'del /Q "%SETUP%" >nul 2>nul\r\n'
            'del /Q "%~f0" >nul 2>nul\r\n')


def install(setup_path: str):
    """Startet den Installer still in einem Hilfsskript. Das Programm muss sich danach sofort beenden."""
    if not supported():
        raise UpdateError("Automatisches Update geht nur mit dem Programm unter Windows")
    if not os.path.isfile(setup_path):
        raise UpdateError("Installer fehlt")
    exe = app_exe()
    script = os.path.join(UPDATE_DIR, "apply_update.bat")
    with open(script, "w", encoding="utf-8", newline="") as f:
        f.write(batch_script(os.path.abspath(setup_path), exe))
    subprocess.Popen(["cmd", "/c", script], creationflags=CREATE_NO_WINDOW, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cleanup():
    """Abgebrochene Downloads entfernen."""
    if os.path.isdir(UPDATE_DIR):
        for name in os.listdir(UPDATE_DIR):
            if name.endswith(".part"):
                _rm(os.path.join(UPDATE_DIR, name))
