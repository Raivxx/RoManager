"""Automatische Updates ueber GitHub-Releases.

Ein Release enthaelt ein ZIP mit dem kompletten Programmordner (RobloxAccountManager/...) und eine
SHA-256-Pruefsumme. Ablauf: neuestes Release lesen -> Version vergleichen -> ZIP laden und pruefen ->
beim Beenden ersetzt ein Hilfsskript den Programmordner (der alte bleibt als .bak erhalten) und startet
das neue Programm. Accounts, Cookies und Einstellungen liegen in %APPDATA% und bleiben unberuehrt.

Schutz: nur GitHub-Adressen, die Pruefsumme muss stimmen, das ZIP darf nur Dateien im Programmordner
enthalten (keine Pfadtricks). Das schuetzt vor Uebertragungsfehlern und Manipulation unterwegs, nicht davor,
dass jemand mit Schreibzugriff aufs Repo ein boeses Release hochlaedt - deshalb 2FA am GitHub-Konto."""
import hashlib, json, os, re, shutil, subprocess, sys, urllib.error, urllib.request, zipfile
from urllib.parse import urlsplit

from . import __version__
from .storage import APPDIR

UPDATE_REPO = "lukasdergoat08/RobloxACCManger"
ZIP_NAME = "RobloxAccountManager-win64.zip"
HASH_NAME = ZIP_NAME + ".sha256"
FOLDER = "RobloxAccountManager"
EXE_NAME = "RobloxAccountManager.exe"
MAX_ZIP = 400 * 1024 * 1024
MIN_ZIP = 5 * 1024 * 1024
MAX_FILES = 3000
MAX_UNPACKED = 1024 * 1024 * 1024
UPDATE_DIR = os.path.join(APPDIR, "update")
ALLOWED_HOSTS = {
    "api.github.com", "github.com", "objects.githubusercontent.com",
    "release-assets.githubusercontent.com", "github-releases.githubusercontent.com",
}
UA = "RobloxAccountManager-Updater"
CREATE_NO_WINDOW = 0x08000000  # kein Konsolenfenster, auch nicht fuer Kind-Programme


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
    assets = {a.get("name"): a.get("browser_download_url") for a in data.get("assets") or []}
    return {"tag": tag, "version": tag.lstrip("vV"), "name": data.get("name") or tag,
            "notes": (data.get("body") or "").strip()[:1200], "zip": assets.get(ZIP_NAME),
            "hash": assets.get(HASH_NAME), "page": data.get("html_url") or ""}


def check():
    """None, wenn das Programm aktuell ist. Sonst das Release als dict. Wirft UpdateError."""
    rel = latest_release()
    if not parse_version(rel["version"]):
        raise UpdateError("Der Release-Tag ist keine Versionsnummer (z. B. v2.7.0)")
    if not is_newer(rel["version"]):
        return None
    if not rel["zip"] or not rel["hash"]:
        raise UpdateError("Neues Release, aber das Programm-Paket oder die Prüfsumme fehlt – Update abgelehnt")
    return rel


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _new_dir():
    return os.path.join(UPDATE_DIR, "new")


def check_zip_members(names):
    """Prueft die Eintraege des ZIPs: nur Dateien unter RobloxAccountManager/, keine Pfadtricks."""
    if not names or len(names) > MAX_FILES:
        raise UpdateError("Das Update-Paket hat einen ungültigen Umfang – Update abgelehnt")
    for raw in names:
        name = raw.replace("\\", "/")
        if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
            raise UpdateError("Das Update-Paket enthält unsichere Pfade – Update abgelehnt")
        if name != FOLDER + "/" and not name.startswith(FOLDER + "/"):
            raise UpdateError("Das Update-Paket hat einen unerwarteten Aufbau – Update abgelehnt")


def extract(zip_path) -> str:
    """Entpackt das geprüfte ZIP nach update/new und gibt den Programmordner zurück."""
    new = _new_dir()
    shutil.rmtree(new, ignore_errors=True)
    os.makedirs(new, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path) as z:
            infos = z.infolist()
            check_zip_members([i.filename for i in infos])
            if sum(i.file_size for i in infos) > MAX_UNPACKED:
                raise UpdateError("Das Update-Paket ist unerwartet groß – Update abgelehnt")
            z.extractall(new)
    except zipfile.BadZipFile:
        raise UpdateError("Das Update-Paket ist beschädigt – Update abgelehnt")
    folder = os.path.join(new, FOLDER)
    if not os.path.isfile(os.path.join(folder, EXE_NAME)):
        raise UpdateError(f"{EXE_NAME} fehlt im Update-Paket")
    return folder


def download(rel, progress=lambda done, total: None) -> str:
    """Laedt das ZIP, prueft SHA-256 und Dateikopf, entpackt es und gibt den neuen Programmordner zurueck."""
    os.makedirs(UPDATE_DIR, exist_ok=True)
    with _open(rel["hash"]) as r:
        parts = r.read().decode("utf-8", "replace").split()
    expected = parts[0].lower() if parts else ""
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise UpdateError("Die Prüfsumme im Release ist ungültig – Update abgelehnt")
    part = os.path.join(UPDATE_DIR, ZIP_NAME + ".part")
    h, done = hashlib.sha256(), 0
    try:
        with _open(rel["zip"], timeout=30) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_ZIP:
                    raise UpdateError("Das Paket ist unerwartet groß – Update abgelehnt")
                h.update(chunk)
                f.write(chunk)
                progress(done, total)
        if h.hexdigest() != expected:
            raise UpdateError("Prüfsumme stimmt nicht – Download verworfen")
        if os.path.getsize(part) < MIN_ZIP:
            raise UpdateError("Das Paket ist zu klein – Update abgelehnt")
        with open(part, "rb") as f:
            if f.read(2) != b"PK":
                raise UpdateError("Das Paket ist kein ZIP – Update abgelehnt")
    except BaseException:
        _rm(part)
        raise
    zip_path = os.path.join(UPDATE_DIR, ZIP_NAME)
    os.replace(part, zip_path)
    return extract(zip_path)


def app_dir() -> str:
    """Der Ordner des laufenden Programms. Ersetzt wird nur ein Ordner namens RobloxAccountManager."""
    path = os.path.dirname(os.path.abspath(sys.executable))
    if os.path.basename(path) != FOLDER:
        raise UpdateError(f"Das Programm liegt nicht in einem Ordner „{FOLDER}“ – Update abgelehnt. "
                          "Bitte den Setup-Installer nutzen.")
    return path


def batch_script(app: str, new_folder: str, update_dir: str) -> str:
    """Hilfsskript ohne Pipes und ohne Zusatzfenster. Benennt den Programmordner um, bis er nicht mehr
    gesperrt ist (ca. 3 Minuten), setzt den neuen Ordner an seine Stelle und startet das Programm."""
    return ("@echo off\r\n"
            "chcp 65001 >nul\r\n"
            f'set "APP={app}"\r\n'
            f'set "NEW={new_folder}"\r\n'
            f'set "UPD={update_dir}"\r\n'
            "set /a TRIES=0\r\n"
            ":retry\r\n"
            "set /a TRIES+=1\r\n"
            'if exist "%APP%.bak" rmdir /S /Q "%APP%.bak" >nul 2>nul\r\n'
            'move "%APP%" "%APP%.bak" >nul 2>nul\r\n'
            "if errorlevel 1 goto wait\r\n"
            'move "%NEW%" "%APP%" >nul 2>nul\r\n'
            "if errorlevel 1 goto restore\r\n"
            'start "" "%APP%\\RobloxAccountManager.exe"\r\n'
            "goto cleanup\r\n"
            ":restore\r\n"
            'move "%APP%.bak" "%APP%" >nul 2>nul\r\n'
            "goto cleanup\r\n"
            ":wait\r\n"
            "if %TRIES% GEQ 90 goto cleanup\r\n"
            "ping -n 2 127.0.0.1 >nul\r\n"
            "goto retry\r\n"
            ":cleanup\r\n"
            'rmdir /S /Q "%UPD%\\new" >nul 2>nul\r\n'
            'del /Q "%~f0" >nul 2>nul\r\n')


def install(new_folder: str):
    """Startet das Hilfsskript unsichtbar. Das aufrufende Programm muss sich danach sofort beenden."""
    if not supported():
        raise UpdateError("Automatisches Update geht nur mit dem Programm unter Windows")
    if not os.path.isfile(os.path.join(new_folder, EXE_NAME)):
        raise UpdateError("Update-Dateien fehlen")
    app = app_dir()
    script = os.path.join(UPDATE_DIR, "apply_update.bat")
    with open(script, "w", encoding="utf-8", newline="") as f:
        f.write(batch_script(app, os.path.abspath(new_folder), os.path.abspath(UPDATE_DIR)))
    subprocess.Popen(["cmd", "/c", script], creationflags=CREATE_NO_WINDOW, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cleanup():
    """Reste entfernen: alter Programmordner (.bak) nach einem Update, abgebrochene Downloads, altes Entpack-Verzeichnis."""
    if supported():
        try:
            app = app_dir()
        except UpdateError:
            app = None
        if app and os.path.isdir(app + ".bak"):
            shutil.rmtree(app + ".bak", ignore_errors=True)
    if os.path.isdir(UPDATE_DIR):
        for name in os.listdir(UPDATE_DIR):
            if name.endswith(".part"):
                _rm(os.path.join(UPDATE_DIR, name))
        shutil.rmtree(_new_dir(), ignore_errors=True)
