"""Lokale, verschluesselte Speicherung der Accounts (AccountData.dat) + Einstellungen."""
import base64, ctypes, json, os, sys
from ctypes import wintypes

try:
    from cryptography.fernet import Fernet, InvalidToken
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
except ImportError:  # pragma: no cover
    Fernet = None

APPDIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "RobloxAccountManager")
DATA_FILE = os.path.join(APPDIR, "AccountData.dat")
SETTINGS_FILE = os.path.join(APPDIR, "Settings.json")
LIBRARY_FILE = os.path.join(APPDIR, "Library.json")
BACKUP_DIR = os.path.join(APPDIR, "backups")

DEFAULT_SETTINGS = {
    "skip_open": True,
    "roblox_version": "auto",
    "roblox_custom_exe": "",
    "multi_roblox": False,
    "use_password": False,
    "default_place_id": "",
    "default_job_id": "",
    "default_launch_data": "",
    "launch_delay": 8,
    "encrypt": True,
    "apply_settings": False,
    "fps_cap": 0,
    "graphics_quality": 0,
    "fullscreen": False,
    "volume": 100,
    "theme": "Dunkel",
    "accent": "Türkis",
    "auto_check": False,
    "launch_jitter": 0,
    "clipboard_clear": 30,
    "confirm_delete": True,
    "keep_history": True,
    "geometry": "",
    "row_height": 34,
    "check_interval": 0,
    "dblclick_action": "Beitreten",
    "start_page": "accounts",
    "font_scale": 1.0,
    "card_w": 250,
    "toast_ms": 3200,
    "lock_minutes": 0,
    "confirm_cookie_copy": True,
    "http_timeout": 15,
    "rate_retries": 3,
    "proxy": "",
    "auto_backup": True,
    "backup_keep": 10,
    "log_enabled": True,
    "afk_autostart": False,
    "afk_key": "F15 (harmlos)",
    "afk_mode": "Hintergrund (empfohlen)",
    "afk_min": 5,
    "afk_max": 10,
    "update_check": True,
    "auto_update": False,
    "mouse_sensitivity": 0,
    "tutorial_seen": False,
    "key_search": "Ctrl+F",
    "key_new": "Ctrl+N",
    "key_check": "F5",
    "key_launch": "Return",
    "ui_motion": "normal",
    "start_maximized": False,
    "default_sort": "Name",
    "confirm_start_all": False,
    "notify_expired": True,
    "gfx": {"enabled": False, "active": {}, "custom": {}, "managed": [], "user_presets": {}},
}


class StorageError(Exception):
    pass


# ---- Windows DPAPI (nur Windows) -------------------------------------------------
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool, entropy: bytes | None = None) -> bytes:
    if sys.platform != "win32":
        raise StorageError("DPAPI nur unter Windows verfuegbar")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    buf = ctypes.create_string_buffer(data, len(data))
    inp = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    ent_ref, ebuf, eblob = None, None, None
    if entropy:
        ebuf = ctypes.create_string_buffer(entropy, len(entropy))
        eblob = _Blob(len(entropy), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
        ent_ref = ctypes.byref(eblob)
    out = _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(inp), None, ent_ref, None, None, 0x1, ctypes.byref(out)):   # 0x1 = UI_FORBIDDEN
        code = ctypes.get_last_error() & 0xFFFFFFFF
        raise StorageError(f"DPAPI fehlgeschlagen (Code {code:#x})")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def _kdf(password: str, salt: bytes) -> bytes:
    k = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=390000)
    return base64.urlsafe_b64encode(k.derive(password.encode()))


MIN_PASSWORD = 8
SECURE_MARK = "ram_enc"


def password_problem(pw: str) -> str | None:
    """Gibt eine Fehlermeldung zurueck, wenn das Passwort zu schwach ist, sonst None."""
    if len(pw or "") < MIN_PASSWORD:
        return f"Das Passwort braucht mindestens {MIN_PASSWORD} Zeichen."
    if pw.strip() != pw:
        return "Das Passwort darf nicht mit Leerzeichen beginnen oder enden."
    return None


def write_secure_json(path: str, obj, encrypt: bool):
    """Schreibt eine JSON-Datei. Mit encrypt und Windows: DPAPI-verschluesselt, sonst Klartext-JSON."""
    if encrypt and sys.platform == "win32":
        raw = json.dumps(obj).encode("utf-8")
        out = {SECURE_MARK: "dpapi", "data": base64.b64encode(_dpapi(raw, True)).decode()}
    else:
        out = obj
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, path)


def read_secure_json(path: str):
    """Liest eine JSON-Datei, auch alte Klartext-Dateien. None, wenn sie nicht lesbar ist."""
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
    except (OSError, ValueError):
        return None
    if isinstance(obj, dict) and obj.get(SECURE_MARK) == "dpapi":
        if sys.platform != "win32":
            return None
        try:
            return json.loads(_dpapi(base64.b64decode(obj["data"]), False).decode("utf-8"))
        except (StorageError, KeyError, ValueError):
            return None   # z. B. andere Windows-Anmeldung: nicht lesbar, Standardwerte nehmen
    return obj


def read_backup(path, password) -> dict:
    """Liest und entschluesselt ein Backup, ohne etwas zu aendern. Wirft StorageError bei falschem Passwort oder kaputter Datei."""
    if not Fernet:
        raise StorageError("Paket 'cryptography' fehlt")
    if not password:
        raise StorageError("Passwort erforderlich")
    try:
        with open(path, encoding="utf-8") as f:
            env = json.load(f)
        raw = Fernet(_kdf(password, base64.b64decode(env["salt"]))).decrypt(env["data"].encode())
        data = json.loads(raw.decode())
    except InvalidToken:
        raise StorageError("Falsches Passwort")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise StorageError("Keine gueltige Backup-Datei")
    if not isinstance(data, dict) or not isinstance(data.get("accounts", []), list):
        raise StorageError("Keine gueltige Backup-Datei")
    return data


class Store:
    """Dateiformat: JSON-Huelle {mode, salt, data}.
    mode: plain | dpapi | password"""

    def __init__(self, data_file=DATA_FILE, settings_file=SETTINGS_FILE, library_file=LIBRARY_FILE):
        self.data_file, self.settings_file, self.library_file = data_file, settings_file, library_file
        self.lib = {"games": [], "profiles": [], "history": []}
        os.makedirs(os.path.dirname(self.data_file), exist_ok=True)
        self.settings = dict(DEFAULT_SETTINGS)
        self.accounts: list[dict] = []
        self.password: str | None = None
        self._load_settings()
        self._load_library()

    # -- Einstellungen
    def _load_settings(self):
        obj = read_secure_json(self.settings_file) if os.path.exists(self.settings_file) else None
        if isinstance(obj, dict):
            self.settings.update(obj)

    def save_settings(self):
        write_secure_json(self.settings_file, self.settings, bool(self.settings.get("encrypt", True)))

    # -- Accounts
    def needs_password(self) -> bool:
        if not os.path.exists(self.data_file):
            return False
        with open(self.data_file, encoding="utf-8") as f:
            return json.load(f).get("mode") == "password"

    def load(self, password: str | None = None):
        self.password = password
        if not os.path.exists(self.data_file):
            self.accounts = []
            return
        with open(self.data_file, encoding="utf-8") as f:
            env = json.load(f)
        mode, blob = env["mode"], env["data"].encode()
        if mode == "plain":
            raw = base64.b64decode(blob)
        elif mode == "dpapi":
            raw = _dpapi(base64.b64decode(blob), protect=False)
        elif mode == "password":
            if not password:
                raise StorageError("Passwort erforderlich")
            try:
                raw = Fernet(_kdf(password, base64.b64decode(env["salt"]))).decrypt(blob)
            except InvalidToken:
                raise StorageError("Falsches Passwort")
        else:
            raise StorageError(f"Unbekannter Modus {mode}")
        self.accounts = json.loads(raw.decode())

    def save(self):
        raw = json.dumps(self.accounts).encode()
        env = {}
        if self.settings.get("use_password") and self.password and Fernet:
            salt = os.urandom(16)
            env = {"mode": "password", "salt": base64.b64encode(salt).decode(),
                   "data": Fernet(_kdf(self.password, salt)).encrypt(raw).decode()}
        elif self.settings.get("encrypt", True) and sys.platform == "win32":
            env = {"mode": "dpapi", "data": base64.b64encode(_dpapi(raw, True)).decode()}
        else:
            env = {"mode": "plain", "data": base64.b64encode(raw).decode()}
        self._rotate_backup()
        tmp = self.data_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(env, f)
        os.replace(tmp, self.data_file)

    # -- Hilfsfunktionen
    def find(self, user_id):
        return next((a for a in self.accounts if a["user_id"] == user_id), None)

    def upsert(self, acc: dict):
        old = self.find(acc["user_id"])
        if old:
            old.update(acc)
        else:
            acc.setdefault("group", "Default")
            acc.setdefault("notes", "")
            acc.setdefault("last_used", 0)
            self.accounts.append(acc)
        self.save()

    def bulk_upsert(self, accs: list) -> tuple:
        """Viele Accounts auf einmal einfuegen/aktualisieren, nur einmal speichern. Gibt (neu, aktualisiert) zurueck."""
        new = upd = 0
        for acc in accs:
            old = self.find(acc["user_id"])
            if old:
                old.update(acc)
                upd += 1
            else:
                acc.setdefault("group", "Default")
                acc.setdefault("notes", "")
                acc.setdefault("last_used", 0)
                self.accounts.append(acc)
                new += 1
        self.save()
        return new, upd

    def remove(self, user_id):
        self.accounts = [a for a in self.accounts if a["user_id"] != user_id]
        self.save()


    # -- Automatische Sicherung (max. 1 pro Stunde, die letzten 10 bleiben)
    def _rotate_backup(self):
        """Stuendliche Sicherung (nur wenn die letzte mind. 1 h alt ist) + Aufraeumen auf backup_keep - immer."""
        import glob, shutil, time
        if not os.path.exists(self.data_file) or not self.settings.get("auto_backup", True):
            return
        folder = os.path.join(os.path.dirname(self.data_file), "backups")
        os.makedirs(folder, exist_ok=True)
        files = sorted(glob.glob(os.path.join(folder, "AccountData_*.dat")))
        if not files or time.time() - os.path.getmtime(files[-1]) >= 3600:
            shutil.copy2(self.data_file, os.path.join(folder, time.strftime("AccountData_%Y%m%d_%H%M%S.dat")))
            files = sorted(glob.glob(os.path.join(folder, "AccountData_*.dat")))
        keep = max(1, int(self.settings.get("backup_keep", 10)))
        for old in files[:-keep]:
            try:
                os.remove(old)
            except OSError:
                pass

    # -- Bibliothek: Spiele, Profile, Verlauf (keine Cookies)
    def _load_library(self):
        obj = read_secure_json(self.library_file) if os.path.exists(self.library_file) else None
        if isinstance(obj, dict):
            self.lib.update(obj)

    def save_library(self):
        write_secure_json(self.library_file, self.lib, bool(self.settings.get("encrypt", True)))

    def add_history(self, users, place, job="", name=""):
        import time
        if not self.settings.get("keep_history", True):
            return
        self.lib["history"].insert(0, {"t": int(time.time()), "users": list(users), "place": str(place), "job": job, "name": name})
        del self.lib["history"][200:]
        self.save_library()

    # -- Verschluesseltes Backup (Export/Import mit eigenem Passwort)
    def export_backup(self, path, password, accounts=None):
        if not Fernet:
            raise StorageError("Paket 'cryptography' fehlt")
        if not password:
            raise StorageError("Passwort erforderlich")
        raw = json.dumps({"accounts": accounts if accounts is not None else self.accounts, "lib": self.lib}).encode()
        salt = os.urandom(16)
        env = {"ram_backup": 1, "salt": base64.b64encode(salt).decode(), "data": Fernet(_kdf(password, salt)).encrypt(raw).decode()}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(env, f)

    def import_backup(self, path, password) -> int:
        """Fuehrt Accounts, Spiele und Profile zusammen. Gibt Anzahl neuer Accounts zurueck."""
        data = read_backup(path, password)
        new = 0
        for a in data.get("accounts", []):
            if not self.find(a["user_id"]):
                new += 1
            self.upsert(a)
        for key, ident in (("games", "place"), ("profiles", "name")):
            have = {x.get(ident) for x in self.lib[key]}
            self.lib[key] += [x for x in (data.get("lib") or {}).get(key, []) if x.get(ident) not in have]
        self.save_library()
        return new
