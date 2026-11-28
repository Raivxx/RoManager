"""Automatische Updates ueber GitHub-Releases (nur fertige EXE, nur Windows).

Ablauf: neuestes Release lesen -> Version vergleichen -> EXE und SHA-256-Pruefsumme laden ->
Pruefsumme und Dateikopf pruefen -> beim Beenden ein Hilfsskript ersetzt die EXE und startet sie neu.
Accounts, Cookies und Einstellungen liegen im Datenordner und werden nicht angefasst.

Schutz: Der Download wird nur von GitHub-Adressen angenommen und nur installiert, wenn die SHA-256-Pruefsumme
des Releases stimmt. Das schuetzt vor Uebertragungsfehlern und Manipulation unterwegs - NICHT davor, dass jemand
mit Schreibzugriff auf das Repo ein boeses Release veroeffentlicht. Deshalb: 2FA am GitHub-Konto aktivieren."""
import hashlib, json, os, re, subprocess, sys, urllib.error, urllib.request
from urllib.parse import urlsplit

from . import __version__
from .storage import APPDIR

UPDATE_REPO = "lukasdergoat08/RobloxACCManger"
ASSET_NAME = "RobloxAccountManager.exe"
HASH_NAME = "RobloxAccountManager.exe.sha256"
MAX_BYTES = 150 * 1024 * 1024
MIN_BYTES = 500 * 1024
UPDATE_DIR = os.path.join(APPDIR, "update")
ALLOWED_HOSTS = {
    "api.github.com", "github.com", "objects.githubusercontent.com",
    "release-assets.githubusercontent.com", "github-releases.githubusercontent.com",
}
UA = "RobloxAccountManager-Updater"
CREATE_NO_WINDOW = 0x08000000  # kein Konsolenfenster, auch nicht fuer Kind-Programme


class UpdateError(Exception):
    pass


def parse_version(text):
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(text or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(remote, local=None):
    r, loc = parse_version(remote), parse_version(local or __version__)
    return bool(r and loc and r > loc)


def host_ok(url):
    p = urlsplit(url or "")
    return p.scheme == "https" and (p.hostname or "") in ALLOWED_HOSTS


def supported():
    """Automatische Updates gibt es nur fuer die fertige EXE unter Windows."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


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
    assets = {a.get("name"): a.get("browser_download_url") for a in data.get("assets") or []}
    return {"tag": tag, "version": tag.lstrip("vV"), "name": data.get("name") or tag,
            "notes": (data.get("body") or "").strip()[:1200], "exe": assets.get(ASSET_NAME),
            "hash": assets.get(HASH_NAME), "page": data.get("html_url") or ""}


def check():
    """None, wenn das Programm aktuell ist. Sonst das Release als dict. Wirft UpdateError."""
    rel = latest_release()
    if not parse_version(rel["version"]):
        raise UpdateError("Der Release-Tag ist keine Versionsnummer (z. B. v2.4.0)")
    if not is_newer(rel["version"]):
        return None
    if not rel["exe"] or not rel["hash"]:
        raise UpdateError("Neues Release, aber EXE oder Prüfsumme fehlen – Update abgelehnt")
    return rel


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def download(rel, progress=lambda done, total: None) -> str:
    """Laedt die EXE nach update/, prueft SHA-256 und Dateikopf. Gibt den Pfad der neuen EXE zurueck."""
    os.makedirs(UPDATE_DIR, exist_ok=True)
    with _open(rel["hash"]) as r:
        parts = r.read().decode("utf-8", "replace").split()
    expected = parts[0].lower() if parts else ""
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise UpdateError("Die Prüfsumme im Release ist ungültig – Update abgelehnt")
    part = os.path.join(UPDATE_DIR, "RobloxAccountManager.new.exe.part")
    h, done = hashlib.sha256(), 0
    try:
        with _open(rel["exe"], timeout=30) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_BYTES:
                    raise UpdateError("Die Datei ist unerwartet groß – Update abgelehnt")
                h.update(chunk)
                f.write(chunk)
                progress(done, total)
        if h.hexdigest() != expected:
            raise UpdateError("Prüfsumme stimmt nicht – Download verworfen")
        with open(part, "rb") as f:
            head = f.read(2)
        if head != b"MZ" or os.path.getsize(part) < MIN_BYTES:
            raise UpdateError("Die Datei ist keine gültige Programm-Datei – Update abgelehnt")
    except BaseException:
        _rm(part)
        raise
    dest = os.path.join(UPDATE_DIR, "RobloxAccountManager.new.exe")
    os.replace(part, dest)
    return dest


def batch_script(target: str, new_exe: str) -> str:
    """Hilfsskript ganz ohne Pipes und ohne Zusatzfenster: sichert die alte EXE, versucht das Ersetzen,
    bis sie nicht mehr gesperrt ist (max. ca. 3 Minuten), startet das Programm neu und loescht sich selbst."""
    return ("@echo off\r\n"
            "chcp 65001 >nul\r\n"
            f'set "TARGET={target}"\r\n'
            f'set "NEW={new_exe}"\r\n'
            "set /a TRIES=0\r\n"
            'copy /Y "%TARGET%" "%TARGET%.bak" >nul 2>nul\r\n'
            ":retry\r\n"
            "set /a TRIES+=1\r\n"
            'move /Y "%NEW%" "%TARGET%" >nul 2>nul\r\n'
            "if not errorlevel 1 goto started\r\n"
            "if %TRIES% GEQ 90 goto failed\r\n"
            "ping -n 2 127.0.0.1 >nul\r\n"
            "goto retry\r\n"
            ":started\r\n"
            'start "" "%TARGET%"\r\n'
            "goto end\r\n"
            ":failed\r\n"
            'del /Q "%NEW%" >nul 2>nul\r\n'
            ":end\r\n"
            'del /Q "%~f0" >nul 2>nul\r\n')


def install(new_exe: str):
    """Startet das Hilfsskript unsichtbar. Das aufrufende Programm muss sich danach sofort beenden."""
    if not supported():
        raise UpdateError("Automatisches Update geht nur mit der fertigen EXE unter Windows")
    if not os.path.exists(new_exe):
        raise UpdateError("Update-Datei fehlt")
    target = os.path.abspath(sys.executable)
    script = os.path.join(UPDATE_DIR, "apply_update.bat")
    with open(script, "w", encoding="utf-8", newline="") as f:
        f.write(batch_script(target, os.path.abspath(new_exe)))
    subprocess.Popen(["cmd", "/c", script], creationflags=CREATE_NO_WINDOW, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cleanup():
    """Reste entfernen: die .bak-Sicherung nach einem erfolgreichen Update und abgebrochene Downloads."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        _rm(os.path.abspath(sys.executable) + ".bak")
    if os.path.isdir(UPDATE_DIR):
        for name in os.listdir(UPDATE_DIR):
            if name.endswith(".part"):
                _rm(os.path.join(UPDATE_DIR, name))
