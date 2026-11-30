"""Roblox-Web-API: Cookie pruefen, Auth-Ticket holen, Spiel starten, Multi-Instanz."""
import json, os, random, re, sys, time, urllib.error, urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


TIMEOUT = 15
RETRIES = 3


class RobloxError(Exception):
    pass


def _request(url, method="GET", cookie=None, headers=None, body=None, timeout=None):
    timeout = timeout or TIMEOUT
    h = {"User-Agent": UA}
    if cookie:
        h["Cookie"] = f".ROBLOSECURITY={cookie}"
    h.update(headers or {})
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    if body is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        return e
    except urllib.error.URLError as e:
        raise RobloxError(f"Netzwerkfehler: {e.reason}")


def clean_cookie(raw: str) -> str:
    raw = raw.strip().strip('"')
    m = re.search(r"\.ROBLOSECURITY=([^;\s]+)", raw)
    return m.group(1) if m else raw


def get_user(cookie: str) -> dict:
    for attempt in range(RETRIES + 1):
        r = _request("https://users.roblox.com/v1/users/authenticated", cookie=cookie)
        if r.status != 429:
            break
        time.sleep(2 * (attempt + 1))        # Rate-Limit: kurz warten, erneut versuchen
    if r.status == 429:
        raise RobloxError("Roblox bremst gerade (zu viele Anfragen) - bitte spaeter erneut versuchen")
    if r.status != 200:
        raise RobloxError(f"Cookie ungueltig oder abgelaufen (HTTP {r.status})")
    d = json.loads(r.read())
    return {"user_id": d["id"], "username": d["name"], "display_name": d.get("displayName", d["name"])}


def get_csrf(cookie: str) -> str:
    r = _request("https://auth.roblox.com/v2/logout", "POST", cookie=cookie)
    tok = r.headers.get("x-csrf-token")
    if not tok:
        raise RobloxError("Kein CSRF-Token erhalten (Cookie ungueltig?)")
    return tok


def get_auth_ticket(cookie: str, retries: int = 3) -> str:
    """Auth-Ticket holen; bei Rate-Limit (429) mit Wartezeit erneut versuchen."""
    r = None
    for attempt in range(retries):
        csrf = get_csrf(cookie)
        r = _request("https://auth.roblox.com/v1/authentication-ticket", "POST", cookie=cookie,
                     headers={"X-CSRF-TOKEN": csrf, "Referer": "https://www.roblox.com/games/1",
                              "Origin": "https://www.roblox.com"}, body={})
        t = r.headers.get("rbx-authentication-ticket")
        if t:
            return t
        if r.status != 429 or attempt == retries - 1:
            break
        time.sleep(2 * (attempt + 1))
    raise RobloxError(f"Auth-Ticket fehlgeschlagen (HTTP {r.status})")


_BARE_LINK_CODE = re.compile(r"\d{20,40}")          # alter Link-Code: nur Ziffern (privateServerLinkCode)
_BARE_SHARE_CODE = re.compile(r"[0-9a-fA-F]{32}")   # neuer Share-Code (enthaelt Buchstaben a-f)


def _strip_vip(text: str) -> str:
    """'vip:<Code>' (Schreibweise des Original-Managers) -> '<Code>'."""
    t = text.strip()
    return t[4:].strip() if t.lower().startswith("vip:") else t


def _is_private_input(text: str) -> bool:
    """Private-Server-Eingabe: alter Link, neuer Share-Link oder nur der nackte Code."""
    t = _strip_vip(text)
    return ("privateServerLinkCode=" in t
            or re.search(r"roblox\.com/share(?:-links)?\?.*code=", t) is not None
            or _BARE_LINK_CODE.fullmatch(t) is not None
            or _BARE_SHARE_CODE.fullmatch(t) is not None)


def _post_json(cookie, url, body):
    csrf = get_csrf(cookie)
    r = _request(url, "POST", cookie=cookie, body=body,
                 headers={"X-CSRF-TOKEN": csrf, "Referer": "https://www.roblox.com/", "Origin": "https://www.roblox.com"})
    return r.status, r.read().decode("utf-8", "replace")


def resolve_private_input(cookie: str, place_id: str, text: str):
    """Wie beim Original: Link -> (placeId, linkCode).
    Alte Links: ...games/<id>/<name>?privateServerLinkCode=<code>
    Neue Links: https://www.roblox.com/share?code=<code>&type=Server (werden ueber die Share-Links-API aufgeloest)"""
    text = _strip_vip(text)
    place_id = str(place_id).strip()
    # 1) nackter Link-Code (nur Ziffern) -> Place-ID muss separat angegeben sein
    if _BARE_LINK_CODE.fullmatch(text):
        if not place_id.isdigit():
            raise RobloxError("Fuer den Private-Server-Code bitte auch die Place-ID eintragen")
        return place_id, text
    # 2) alter Link mit privateServerLinkCode=
    m = re.search(r"privateServerLinkCode=([^&#\s]+)", text)
    if m:
        pm = re.search(r"games/(\d+)", text)
        place = pm.group(1) if pm else place_id
        if not place.isdigit():
            raise RobloxError("Place-ID fehlt (nicht im Link enthalten)")
        return place, m.group(1)
    # 3) neuer Share-Link oder nackter Share-Code
    if _BARE_SHARE_CODE.fullmatch(text):
        share = text
    else:
        sm = re.search(r"[?&]code=([\w-]+)", text)
        if not sm:
            raise RobloxError("Private-Server-Link nicht erkannt")
        share = sm.group(1)
    return _resolve_share_code(cookie, share, place_id)


def _resolve_share_code(cookie: str, share: str, fallback_place: str = ""):
    """Share-Code -> (placeId, linkCode). Erst die Share-Links-API (wie das Original), sonst ueber die
    Weiterleitung von /share-links?code=...&type=Server."""
    status, body = _post_json(cookie, "https://apis.roblox.com/sharelinks/v1/resolve-link",
                              {"linkId": share, "linkType": "Server"})
    if status == 200:
        try:
            data = json.loads(body).get("privateServerInviteData") or {}
        except ValueError:
            data = {}
        st = data.get("status")
        if st and str(st).lower() != "valid":
            raise RobloxError(f"Share-Link ist nicht gueltig fuer den Serverbeitritt (Status: {st})")
        link = data.get("linkCode")
        place = data.get("placeId")
        if link and not place and data.get("universeId"):
            place = _root_place_of_universe(cookie, data["universeId"])
        if link and place:
            return str(place), str(link)
    # Rueckfall: die Share-Seite leitet auf games/<place>?privateServerLinkCode=<code> weiter
    for host in ("www.roblox.com", "web.roblox.com"):
        r = _request(f"https://{host}/share-links?code={share}&type=Server", cookie=cookie)
        try:
            final = r.geturl()
        except Exception:  # noqa
            final = ""
        pm, lm = re.search(r"games/(\d+)", final), re.search(r"privateServerLinkCode=([^&#\s]+)", final)
        if pm and lm:
            return pm.group(1), lm.group(1)
    raise RobloxError("Share-Link ungueltig oder abgelaufen")


def _root_place_of_universe(cookie: str, universe_id) -> str:
    r = _request(f"https://games.roblox.com/v1/games?universeIds={universe_id}", cookie=cookie)
    if r.status != 200:
        raise RobloxError(f"Start-Place konnte nicht ermittelt werden (HTTP {r.status})")
    rows = json.loads(r.read()).get("data") or []
    if not rows or not rows[0].get("rootPlaceId"):
        raise RobloxError("Start-Place des Spiels nicht gefunden")
    return str(rows[0]["rootPlaceId"])


DATA_KEY = "joinCode"   # Standard-Schluessel, wenn nur der nackte Code eingegeben wird (wie im Original-Manager)
_BARE_GAME_CODE = re.compile(r"[A-Za-z0-9]{4,16}")


def normalize_launch_data(text: str) -> str:
    """Inhalt des 'Data'-Feldes -> launchData. Nur der Code (z.B. 'nn1huu3u') wird zu 'joinCode=nn1huu3u',
    'Schluessel=Wert' bleibt unveraendert."""
    t = (text or "").strip()
    if t and "=" not in t and _BARE_GAME_CODE.fullmatch(t):
        return f"{DATA_KEY}={t}"
    return t


def parse_launch_data(text: str, place_id: str):
    """Spiel-eigene Server-Codes (z.B. 'ServerCode=ww4hz4pp') werden als launchData uebergeben.
    Erkennt: ...start?placeId=X&launchData=..., Links mit ?...code=..., oder direkt 'Key=Wert'.
    Gibt (placeId, launchData) oder None zurueck."""
    from urllib.parse import parse_qsl, unquote, urlsplit
    t = text.strip()
    place = str(place_id).strip()
    pm = re.search(r"games/(\d+)", t) or re.search(r"[?&]placeId=(\d+)", t, re.I)
    if pm:
        place = pm.group(1)
    m = re.search(r"launchData=([^&#\s]*)", t, re.I)
    if m:
        return place, unquote(m.group(1))
    if "://" in t or t.startswith("www."):
        q = urlsplit(t if "://" in t else "https://" + t).query
        pairs = [(k, v) for k, v in parse_qsl(q) if "code" in k.lower() and k.lower() not in ("code", "privateserverlinkcode")]
        if pairs:
            return place, "&".join(f"{k}={v}" for k, v in pairs)
        return None
    if "=" in t and " " not in t:
        return place, t
    if _BARE_GAME_CODE.fullmatch(t):        # nur der Code im Job-Feld -> als Data schicken
        return place, normalize_launch_data(t)
    return None


_GUID = r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
# Dieselben Muster wie das Original (Reihenfolge = Prioritaet)
_ACCESS_PATTERNS = [re.compile(p) for p in (
    r"Roblox\.GameLauncher\.joinPrivateGame\(\s*\d+\s*,\s*['\"]" + _GUID + r"['\"]",
    r"\"accessCode\"\s*:\s*\"" + _GUID + r"\"",
    r"accessCode=" + _GUID,
    r"accessCode\s*=\s*'" + _GUID + r"'",
)]
_ACCESS_RE = _ACCESS_PATTERNS[0]


def parse_access_code(body: str):
    import html
    for text in (body, html.unescape(body)):
        for pat in _ACCESS_PATTERNS:
            m = pat.search(text)
            if m:
                return m.group(1)
    return None


def get_access_code(cookie: str, place_id: str, link_code: str) -> str:
    """GET /games/<place>?privateServerLinkCode=<code> und accessCode aus der Seite lesen (wie das Original).
    Faellt auf web.roblox.com zurueck, falls www.roblox.com nichts liefert."""
    csrf = get_csrf(cookie)
    last = "Kein Zugang zum privaten Server (Link ungueltig, Server aus oder Einladungen gesperrt)"
    for host in ("www.roblox.com", "web.roblox.com"):
        r = _request(f"https://{host}/games/{place_id}?privateServerLinkCode={link_code}", cookie=cookie,
                     headers={"X-CSRF-TOKEN": csrf, "Referer": f"https://{host}/games/{place_id}"})
        if r.status != 200:
            last = f"Private Server nicht erreichbar (HTTP {r.status})"
            continue
        code = parse_access_code(r.read().decode("utf-8", "replace"))
        if code:
            return code
    raise RobloxError(last)


def invite_privacy_ok(cookie: str) -> bool:
    # Wie das Original: Einstellungs-API (JSON) zuerst, alte Seite als Rueckfall
    r = _request("https://accountsettings.roblox.com/v1/privacy", cookie=cookie)
    if r.status == 200:
        try:
            value = json.loads(r.read()).get("privateServerInvitePrivacy")
            if value:
                return str(value) == "AllUsers"
        except ValueError:
            pass
    r = _request("https://www.roblox.com/account/settings/private-server-invite-privacy", cookie=cookie,
                 headers={"Referer": "https://www.roblox.com/my/account"})
    return r.status != 200 or "AllUsers" in r.read().decode("utf-8", "replace")


def set_invite_privacy_all(cookie: str):
    try:
        status, _ = _post_json(cookie, "https://accountsettings.roblox.com/v1/privacy",
                               {"privateServerInvitePrivacy": "AllUsers"})
        if status == 200:
            return
    except RobloxError:
        pass
    csrf = get_csrf(cookie)
    data = b"PrivateServerInvitePrivacy=AllUsers"
    req = urllib.request.Request("https://www.roblox.com/account/settings/private-server-invite-privacy", data=data,
                                 headers={"User-Agent": UA, "Cookie": f".ROBLOSECURITY={cookie}", "X-CSRF-TOKEN": csrf,
                                          "Referer": "https://www.roblox.com/my/account",
                                          "Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=15)
    except urllib.error.HTTPError as e:
        raise RobloxError(f"Einstellung konnte nicht geaendert werden (HTTP {e.code})")


def build_launch_uri(ticket, place_id, job_id="", access_code="", link_code="", launch_data=""):
    base = "https://assetgame.roblox.com/game/PlaceLauncher.ashx?request="
    bt = random.randint(10**11, 10**12 - 1)
    if access_code:
        url = f"{base}RequestPrivateGame&placeId={place_id}&accessCode={access_code}&linkCode={link_code}"
    elif job_id:
        url = f"{base}RequestGameJob&browserTrackerId={bt}&placeId={place_id}&gameId={job_id}&isPlayTogetherGame=false"
    else:
        url = f"{base}RequestGame&browserTrackerId={bt}&placeId={place_id}&isPlayTogetherGame=false"
    if launch_data:
        url += "&launchData=" + urllib.request.quote(launch_data, safe="")
    return ("roblox-player:1+launchmode:play+gameinfo:" + ticket +
            f"+launchtime:{int(time.time()*1000)}+placelauncherurl:" + urllib.request.quote(url, safe="") +
            f"+browsertrackerid:{bt}+robloxLocale:en_us+gameLocale:en_us+channel:+LaunchExp:InApp")


def latest_client_version() -> str:
    """Neueste Windows-Player-Version laut Roblox, z. B. version-0123abcd."""
    import json
    import urllib.request
    req = urllib.request.Request("https://clientsettings.roblox.com/v2/client-version/WindowsPlayer",
                                 headers={"User-Agent": "RobloxAccountManager"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError) as ex:
        raise RobloxError(f"Roblox-Version nicht abrufbar: {ex}")
    version = str(data.get("clientVersionUpload") or "")
    if not version:
        raise RobloxError("Roblox hat keine Version gemeldet")
    return version


def launch(cookie, place_id, job_id="", confirm=None, data="", exe=None):
    """job_id darf eine Job-ID ODER ein Private-Server-Link sein (wie beim Original-Account-Manager).
    confirm(text)->bool wird gefragt, falls Private-Server-Einladungen fuer den Account gesperrt sind."""
    place_id, job_id = str(place_id).strip(), (job_id or "").strip()
    access, link, launch_data = "", "", normalize_launch_data(data)
    if job_id and not _is_private_input(job_id):
        ld = parse_launch_data(job_id, place_id)
        if ld:
            place_id, launch_data = ld[0], launch_data or ld[1]
            job_id = ""
    if _is_private_input(job_id):
        place_id, link = resolve_private_input(cookie, place_id, job_id)
        job_id = ""
        if not invite_privacy_ok(cookie):
            if confirm and confirm("Private-Server-Einladungen sind fuer diesen Account eingeschraenkt.\n"
                                   "Auf 'Alle Nutzer' stellen, damit der Beitritt klappt?"):
                set_invite_privacy_all(cookie)
        access = get_access_code(cookie, place_id, link)
    if not place_id.isdigit():
        raise RobloxError("Place-ID fehlt oder ist ungueltig")
    uri = build_launch_uri(get_auth_ticket(cookie), place_id, job_id, access, link, launch_data)
    if sys.platform != "win32":
        raise RobloxError("Starten ist nur unter Windows moeglich")
    if exe:
        import subprocess
        subprocess.Popen([exe, uri], close_fds=True)  # feste Version: direkt den Player starten
        return
    os.startfile(uri)  # noqa


# ---- Multi-Roblox ----------------------------------------------------------------
# Zwei Dinge sind noetig (so macht es auch die EXE: "ROBLOX_singletonMutex" + "RobloxCookies.dat"):
#  1) Den Singleton-Mutex BESITZEN, bevor der erste Roblox-Client startet. Laeuft Roblox schon, gehoert der
#     Mutex Roblox, nicht uns -> der naechste Start beendet/ersetzt den laufenden Client.
#  2) RobloxCookies.dat gegen Schreiben sperren, sonst ueberschreibt der neue Client die Anmeldung des alten.
ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "ROBLOX_singletonMutex"
_mutex = None
_cookie_lock = None


def _k32():
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint,
                              ctypes.c_uint, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    k.ReleaseMutex.argtypes = [ctypes.c_void_p]
    return k


def _last_error() -> int:
    import ctypes
    return ctypes.get_last_error()


def _run_hidden(args):
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    # Windows schreibt Meldungen in der OEM-Codepage, zum Beispiel „ausgeführt“ mit ü. Eine Meldung, die die
    # Systemsprache nicht lesen kann, darf die Prüfung nicht abbrechen: ersetzen statt werfen.
    return subprocess.run(args, capture_output=True, text=True, errors="replace", creationflags=flags, timeout=15)


def roblox_process_count() -> int:
    """Anzahl laufender RobloxPlayerBeta.exe (0 ausserhalb von Windows)."""
    if sys.platform != "win32":
        return 0
    out = _run_hidden(["tasklist", "/FI", "IMAGENAME eq RobloxPlayerBeta.exe", "/FO", "CSV", "/NH"]).stdout
    return sum(1 for line in out.splitlines() if line.lower().startswith('"robloxplayerbeta.exe"'))


def kill_roblox() -> None:
    if sys.platform == "win32":
        _run_hidden(["taskkill", "/F", "/IM", "RobloxPlayerBeta.exe"])


def cookies_path() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "LocalStorage", "RobloxCookies.dat")


def _lock_cookies(k) -> bool:
    """RobloxCookies.dat nur zum Lesen offen halten (FILE_SHARE_READ): Roblox darf lesen, aber nichts ueberschreiben."""
    global _cookie_lock
    if _cookie_lock:
        return True
    path = cookies_path()
    if not os.path.exists(path):
        return False
    h = k.CreateFileW(path, 0x80000000, 0x1, None, 3, 0x80, None)  # GENERIC_READ, SHARE_READ, OPEN_EXISTING
    if not h or h == 0xFFFFFFFFFFFFFFFF or h == 0xFFFFFFFF:
        return False
    _cookie_lock = h
    return True


def multi_status() -> dict:
    return {"mutex": bool(_mutex), "cookies": bool(_cookie_lock)}


def enable_multi_roblox(kill_existing: bool = False) -> dict:
    """Aktiviert Multi Roblox. Gibt {ok, mutex, cookies, message} zurueck. ok=False, wenn der Mutex nicht uns gehoert
    (dann wuerde jeder weitere Start den laufenden Roblox-Client schliessen)."""
    global _mutex
    if sys.platform != "win32":
        return {"ok": False, "mutex": False, "cookies": False, "message": "Nur unter Windows moeglich"}
    k = _k32()
    if not _mutex:
        for attempt in range(2):
            h = k.CreateMutexW(None, True, MUTEX_NAME)
            if h and _last_error() != ERROR_ALREADY_EXISTS:
                _mutex = h
                break
            if h:
                k.CloseHandle(h)          # gehoert Roblox, nicht uns
            if attempt == 0 and kill_existing and roblox_process_count():
                kill_roblox()
                time.sleep(1.5)
                continue
            break
    if not _mutex:
        return {"ok": False, "mutex": False, "cookies": bool(_cookie_lock),
                "message": "Roblox laeuft bereits und haelt den Single-Instance-Schutz. Roblox komplett schliessen "
                           "(oder 'Roblox jetzt schliessen' waehlen), dann Multi Roblox erneut aktivieren."}
    cookies = _lock_cookies(k)
    msg = "Multi Roblox aktiv" + ("" if cookies else " (RobloxCookies.dat nicht gesperrt - Roblox einmal normal starten)")
    return {"ok": True, "mutex": True, "cookies": cookies, "message": msg}


def disable_multi_roblox():
    global _mutex, _cookie_lock
    if sys.platform != "win32":
        _mutex = _cookie_lock = None
        return
    k = _k32()
    if _mutex:
        k.ReleaseMutex(_mutex)
        k.CloseHandle(_mutex)
    if _cookie_lock:
        k.CloseHandle(_cookie_lock)
    _mutex = _cookie_lock = None


# ---- Fenster anordnen (Windows) ---------------------------------------------------------
def roblox_pids() -> set:
    if sys.platform != "win32":
        return set()
    out = _run_hidden(["tasklist", "/FI", "IMAGENAME eq RobloxPlayerBeta.exe", "/FO", "CSV", "/NH"]).stdout
    pids = set()
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].lower().strip('"') == "robloxplayerbeta.exe" and parts[1].isdigit():
            pids.add(int(parts[1]))
    return pids


def tile_grid(n: int, width: int, height: int, cols: int = 0) -> list:
    """Raster fuer n Fenster auf einem Bildschirm width x height -> Liste (x, y, w, h)."""
    import math
    if n <= 0:
        return []
    cols = cols or math.ceil(math.sqrt(n))
    cols = max(1, min(cols, n))
    rows = math.ceil(n / cols)
    w, h = width // cols, height // rows
    return [((i % cols) * w, (i // cols) * h, w, h) for i in range(n)]


def tile_roblox_windows(cols: int = 0) -> int:
    """Ordnet alle Roblox-Fenster als Raster an. Gibt die Anzahl angeordneter Fenster zurueck."""
    if sys.platform != "win32":
        return 0
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    pids, hwnds = roblox_pids(), []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            hwnds.append(hwnd)
        return True
    user32.EnumWindows(EnumProc(cb), 0)
    if not hwnds:
        return 0
    rect = wintypes.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)   # SPI_GETWORKAREA
    area = (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
    for hwnd, (x, y, w, h) in zip(hwnds, tile_grid(len(hwnds), area[2], area[3], cols)):
        user32.ShowWindow(hwnd, 9)                                      # SW_RESTORE
        user32.SetWindowPos(hwnd, 0, area[0] + x, area[1] + y, w, h, 0x0004)  # SWP_NOZORDER
    return len(hwnds)
