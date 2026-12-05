"""Browser-Login: startet Chromium (eingebaut, wird einmalig geladen) mit frischem Profil.
Der Nutzer loggt sich selbst ein, danach wird das .ROBLOSECURITY-Cookie ueber das
Chrome DevTools Protocol gelesen. Das normale Browserprofil des Nutzers wird nie angefasst."""
import json, os, re, shutil, socket, subprocess, sys, tempfile, time, urllib.parse, urllib.request, zipfile

LOGIN_URL = "https://www.roblox.com/login"
LOGIN_PROMPT = "Bitte im Browser bei Roblox einloggen (ggf. Bestätigungscode eingeben)..."
FILL_PROMPT = "Anmeldedaten eingetragen – CAPTCHA oder Bestätigung bitte im Browser erledigen..."
SIGNUP_URL = "https://www.roblox.com/CreateAccount"
SIGNUP_PROMPT = ("Benutzername und Passwort eingetragen – bitte im Browser Geburtsdatum wählen, auf „Registrieren“ "
                 "klicken und das CAPTCHA lösen...")
SIGNUP_HINT = "Roblox zeigt gerade die Registrierung. Zum Einloggen im Browser auf „Anmelden“ klicken."
APPDIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "RobloxAccountManager")
LOG_FILE = os.path.join(APPDIR, "log.txt")
LOG_ENABLED = True
SNAP = "https://storage.googleapis.com/chromium-browser-snapshots/Win_x64"
CHROMIUM_DIR = os.path.join(APPDIR, "chromium")
CHROMIUM_EXE = os.path.join(CHROMIUM_DIR, "chrome-win", "chrome.exe")


class BrowserError(Exception):
    pass


class _LaunchFailed(Exception):
    pass


_SECRET_RE = re.compile(r"_\|WARNING:[^\s'\"]*|\.ROBLOSECURITY[=:]\s*\S+", re.I)


def redact(msg: str) -> str:
    """Entfernt Cookie-Werte aus Protokoll-Zeilen, bevor sie in die Datei geschrieben werden."""
    return _SECRET_RE.sub("[Cookie entfernt]", str(msg))


def log(msg: str):
    if not LOG_ENABLED:
        return
    try:
        os.makedirs(APPDIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + redact(msg) + "\n")
    except OSError:
        pass


def has_chromium() -> bool:
    return os.path.exists(CHROMIUM_EXE)


def ensure_chromium(progress=lambda text, pct=None: None, cancel=lambda: False) -> str:
    """Laedt Chromium einmalig herunter (mit Prozentanzeige) und gibt den Pfad zurueck."""
    if has_chromium():
        return CHROMIUM_EXE
    if sys.platform != "win32":
        raise BrowserError("Chromium-Download nur unter Windows.")
    zpath = os.path.join(CHROMIUM_DIR, "chromium.zip")
    try:
        progress("Suche neueste Chromium-Version...", None)
        rev = urllib.request.urlopen(f"{SNAP}/LAST_CHANGE", timeout=20).read().decode().strip()
        log(f"Chromium-Revision {rev}")
        os.makedirs(CHROMIUM_DIR, exist_ok=True)
        resp = urllib.request.urlopen(f"{SNAP}/{rev}/chrome-win.zip", timeout=60)
        total = int(resp.headers.get("Content-Length", 0))
        done, last = 0, 0.0
        with open(zpath, "wb") as f:
            while True:
                if cancel():
                    raise BrowserError("Abgebrochen")
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if time.time() - last > 0.1:
                    last = time.time()
                    mb = done / 1048576
                    if total:
                        progress(f"Chromium wird heruntergeladen: {mb:.0f} / {total / 1048576:.0f} MB", done * 100 / total)
                    else:
                        progress(f"Chromium wird heruntergeladen: {mb:.0f} MB", None)
        with zipfile.ZipFile(zpath) as z:
            names = z.namelist()
            for i, n in enumerate(names):
                if cancel():
                    raise BrowserError("Abgebrochen")
                z.extract(n, CHROMIUM_DIR)
                if i % 50 == 0:
                    progress(f"Chromium wird installiert: {i * 100 // len(names)}%", i * 100 / len(names))
        os.remove(zpath)
        progress("Chromium installiert", 100)
    except BrowserError:
        shutil.rmtree(CHROMIUM_DIR, ignore_errors=True)
        raise
    except Exception as e:
        log(f"Chromium-Download fehlgeschlagen: {e!r}")
        shutil.rmtree(CHROMIUM_DIR, ignore_errors=True)
        raise BrowserError(f"Chromium-Download fehlgeschlagen: {e}")
    if not has_chromium():
        raise BrowserError("chrome.exe nach dem Entpacken nicht gefunden.")
    return CHROMIUM_EXE


def system_browsers() -> list:
    bases = [os.environ.get("PROGRAMFILES", r"C:\Program Files"),
             os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
             os.environ.get("LOCALAPPDATA", "")]
    rel = [r"Microsoft\Edge\Application\msedge.exe",
           r"Google\Chrome\Application\chrome.exe",
           r"BraveSoftware\Brave-Browser\Application\brave.exe"]
    found = [os.path.join(b, r) for r in rel for b in bases if b and os.path.exists(os.path.join(b, r))]
    for name in ("msedge", "chrome", "chromium", "google-chrome", "brave"):
        p = shutil.which(name)
        if p and p not in found:
            found.append(p)
    return found


def find_browser():
    return CHROMIUM_EXE if has_chromium() else (system_browsers() or [None])[0]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _cdp_tabs(port: int):
    try:
        return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=3).read())
    except Exception:
        return None


def _get_cookie(port: int):
    import websocket  # websocket-client
    for t in _cdp_tabs(port) or []:
        ws_url = t.get("webSocketDebuggerUrl")
        if t.get("type") != "page" or not ws_url:
            continue
        try:
            ws = websocket.create_connection(ws_url, timeout=5, suppress_origin=True)
            ws.send(json.dumps({"id": 1, "method": "Network.getCookies",
                                "params": {"urls": ["https://www.roblox.com"]}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == 1:
                    break
            ws.close()
            for c in msg.get("result", {}).get("cookies", []):
                if c["name"] == ".ROBLOSECURITY" and c["value"]:
                    return c["value"]
        except Exception as e:
            log(f"CDP-Fehler: {e!r}")
    return None


def _navigate(port: int, url: str):
    """Laesst den Tab ueber CDP die URL laden. Gibt errorText zurueck (None = ok)."""
    import websocket
    for t in _cdp_tabs(port) or []:
        ws_url = t.get("webSocketDebuggerUrl")
        if t.get("type") != "page" or not ws_url:
            continue
        try:
            ws = websocket.create_connection(ws_url, timeout=30, suppress_origin=True)
            ws.send(json.dumps({"id": 1, "method": "Page.navigate", "params": {"url": url}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == 1:
                    break
            ws.close()
            err = msg.get("result", {}).get("errorText") or (msg.get("error") or {}).get("message")
            log(f"Page.navigate -> {err or 'ok'}")
            return err
        except Exception as e:
            log(f"Navigate-Fehler: {e!r}")
            return repr(e)
    return "Kein Tab gefunden"


# Füllt das Roblox-Anmeldeformular aus und klickt auf „Anmelden“. Die Werte kommen als JSON-Argumente,
# nie als Teil des Protokolls. CAPTCHA und Bestätigungscode erledigt der Nutzer selbst im Browser.
_FILL_JS = """(function(u, p) {
  var a = document.querySelector('#login-username'), b = document.querySelector('#login-password');
  if (!a || !b) return false;
  var set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  set.call(a, u); a.dispatchEvent(new Event('input', {bubbles: true}));
  set.call(b, p); b.dispatchEvent(new Event('input', {bubbles: true}));
  var btn = document.querySelector('#login-button');
  if (btn) setTimeout(function () { btn.click(); }, 150);
  return true;
})(%s, %s)"""


# Füllt nur Benutzername und Passwort der Registrierung aus. Geburtsdatum, „Registrieren“ und CAPTCHA erledigt
# der Nutzer selbst: jedes neue Konto entsteht von Hand im Browser, das Programm klickt hier nichts an.
_SIGNUP_JS = """(function(u, p) {
  var a = document.querySelector('#signup-username'), b = document.querySelector('#signup-password');
  if (!a || !b) return false;
  var set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  set.call(a, u); a.dispatchEvent(new Event('input', {bubbles: true})); a.dispatchEvent(new Event('blur'));
  set.call(b, p); b.dispatchEvent(new Event('input', {bubbles: true})); b.dispatchEvent(new Event('blur'));
  return true;
})(%s, %s)"""


def _fill_login(port: int, user: str, password: str) -> bool:
    """Trägt Benutzername und Passwort in die Login-Seite ein. True, wenn das Formular gefunden wurde."""
    return _fill(port, _FILL_JS, user, password)


def _fill_signup(port: int, user: str, password: str) -> bool:
    """Trägt Benutzername und Passwort in die Registrierung ein. True, wenn das Formular gefunden wurde."""
    return _fill(port, _SIGNUP_JS, user, password)


def _fill(port: int, script: str, user: str, password: str) -> bool:
    import websocket
    for t in _cdp_tabs(port) or []:
        ws_url = t.get("webSocketDebuggerUrl")
        if t.get("type") != "page" or not ws_url or "roblox.com" not in str(t.get("url", "")):
            continue
        try:
            ws = websocket.create_connection(ws_url, timeout=15, suppress_origin=True)
            expr = script % (json.dumps(user), json.dumps(password))
            ws.send(json.dumps({"id": 7, "method": "Runtime.evaluate",
                                "params": {"expression": expr, "returnByValue": True}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == 7:
                    break
            ws.close()
            return bool(((msg.get("result") or {}).get("result") or {}).get("value"))
        except Exception as e:
            log(f"Ausfuellen fehlgeschlagen: {type(e).__name__}")  # keine Details: sie koennten Eingaben enthalten
            return False
    return False


def _page_info(port: int) -> str:
    """Adresse (ohne Abfrageteil) und Titel der ersten Seite, für das Protokoll. Nur die Tab-Liste, keine Cookies."""
    try:
        for t in _cdp_tabs(port) or []:
            if t.get("type") == "page":
                url = str(t.get("url", "")).split("?", 1)[0].split("#", 1)[0]
                return f"{url} ({str(t.get('title', ''))[:120]})"
    except Exception:
        pass
    return "unbekannt"


def _current_url(port: int) -> str:
    """Adresse des ersten Roblox-Tabs mit Abfrageteil. Nur fuer die Erkennung der Registrierung, nie im Protokoll."""
    for t in _cdp_tabs(port) or []:
        if t.get("type") == "page" and "roblox.com" in str(t.get("url", "")):
            return str(t["url"])
    return ""


def _is_signup_page(url: str) -> bool:
    """Roblox-Registrierung (CreateAccount oder Signup), nicht die Anmeldung. Abfrage und Fragment zaehlen nicht."""
    parts = urllib.parse.urlsplit(str(url or ""))
    host = (parts.hostname or "").lower()
    path = parts.path.lower()
    on_roblox = host == "roblox.com" or host.endswith(".roblox.com")
    return on_roblox and ("/createaccount" in path or "/signup" in path)


def _focus_window(pid: int) -> bool:
    """Holt das sichtbare Fenster des Browsers nach vorn, damit man gleich tippen kann. Nur unter Windows.
    Gibt True zurück, wenn ein Fenster gefunden und nach vorn geholt wurde."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def check(hwnd, _lparam):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and user32.IsWindowVisible(hwnd):
                found.append(hwnd)
                return False  # gefunden, Suche beenden
            return True

        user32.EnumWindows(check, 0)
        if not found:
            return False
        if user32.IsIconic(found[0]):
            user32.ShowWindow(found[0], 9)  # SW_RESTORE
        return bool(user32.SetForegroundWindow(found[0]))
    except Exception:
        return False


def _not_confirmed(accept, cookie):
    """Leer, wenn Roblox das Cookie bestaetigt. Sonst ein Satz mit dem Grund (ohne Cookie-Wert)."""
    if accept is None:
        return ""
    try:
        accept(cookie)
        return ""
    except Exception as e:  # noqa - abgelehnt, gedrosselt oder Netz weg: der Login laeuft noch, also weiter warten
        return str(e) or e.__class__.__name__


def _try_login(exe, timeout, cancel, progress, accept=None, fill=None, signup=False):
    port = _free_port()
    profile = tempfile.mkdtemp(prefix="ram_login_")
    args = [exe, f"--remote-debugging-port={port}", f"--user-data-dir={profile}", "--no-first-run",
            "--no-default-browser-check", "--remote-allow-origins=*", "--new-window", "--window-size=520,760",
            "--disable-background-networking", "--disable-component-update", "--disable-sync",
            "--disable-features=OptimizationGuideModelDownloading,Translate", "about:blank"]
    log("Starte Browser: " + exe)
    try:
        proc = subprocess.Popen(args)
    except OSError as e:
        shutil.rmtree(profile, ignore_errors=True)
        raise _LaunchFailed(f"{exe}: {e}")
    try:
        progress("Browser wird gestartet...", None)
        start = time.time()
        ready = False
        while time.time() - start < 25 and not ready:
            if cancel():
                raise BrowserError("Abgebrochen")
            if proc.poll() is not None:
                raise _LaunchFailed(f"{exe} beendete sich sofort (Code {proc.returncode})")
            ready = _cdp_tabs(port) is not None
            time.sleep(0.5)
        if not ready:
            raise _LaunchFailed(f"{exe}: Debug-Port antwortet nicht")
        progress("Roblox-Registrierung wird geladen..." if signup else "Roblox-Login wird geladen...", None)
        url, prompt = (SIGNUP_URL, SIGNUP_PROMPT) if signup else (LOGIN_URL, LOGIN_PROMPT)
        filler = _fill_signup if signup else _fill_login
        err = None
        for attempt in range(4):
            if cancel():
                raise BrowserError("Abgebrochen")
            err = _navigate(port, url)
            if not err:
                break
            time.sleep(3)
        if err:
            raise BrowserError(f"Die Roblox-Seite konnte nicht geladen werden: {err}\n"
                               "Pruefe Internet, Firewall, VPN oder Proxy.\nDetails: " + LOG_FILE)
        progress(prompt, None)
        if fill:
            # Die Seite baut das Formular per Skript auf: einige Sekunden lang erneut versuchen.
            for _ in range(20):
                if cancel():
                    raise BrowserError("Abgebrochen")
                if filler(port, fill[0], fill[1]):
                    log("Registrierung ausgefuellt" if signup else "Login-Formular ausgefuellt")
                    progress(SIGNUP_PROMPT if signup else FILL_PROMPT, None)
                    break
                time.sleep(0.75)
            else:
                log("Formular nicht gefunden, Nutzer fuellt es selbst aus")
        end = time.time() + timeout
        focused = False
        wait_started = time.time()
        shown = None  # Grund, warum Roblox das Cookie noch nicht bestaetigt; nur bei Aenderung protokollieren
        on_signup = False  # zeigt Roblox gerade die Registrierung? Hinweis nur beim Wechsel setzen
        while time.time() < end:
            if cancel():
                log(f"Abbruch durch den Nutzer. Letzte Seite: {_page_info(port)}")
                raise BrowserError("Abgebrochen")
            if proc.poll() is not None:
                log(f"Browser vor dem Login geschlossen. Letzte Seite: {_page_info(port)}")
                raise BrowserError("Browser wurde vor dem Login geschlossen.")
            # Der Browser wird nicht umgeleitet: was der Nutzer anklickt, bleibt. Bei der Registrierung nur ein Hinweis.
            on_page = False if signup else _is_signup_page(_current_url(port))
            if on_page != on_signup:
                on_signup = on_page
                if on_page:
                    log(f"Registrierungsseite angezeigt, Hinweis gesetzt. Letzte Seite: {_page_info(port)}")
                    progress(SIGNUP_HINT, None)
                else:
                    progress(LOGIN_PROMPT, None)
            c = _get_cookie(port)
            if c:
                # Das Cookie kann schon vor dem Ende des Logins auftauchen (z. B. vor einem Bestaetigungscode).
                # Dann bleibt der Browser offen, bis Roblox das Cookie annimmt.
                why = _not_confirmed(accept, c)
                if not why:
                    progress("Login bestätigt, Browser wird geschlossen...", None)
                    log(f"Cookie erhalten, von Roblox bestaetigt. Letzte Seite: {_page_info(port)}")
                    return c
                if why != shown:
                    shown = why
                    log(f"Cookie noch nicht bestaetigt ({why}). Browser bleibt offen.")
                    progress("Warte auf die Bestätigung durch Roblox...", None)
            # Das Anmeldefenster soll vorne stehen, damit der Nutzer sofort tippen kann. Nur in den ersten
            # Sekunden versuchen, danach nimmt das Programm dem Nutzer den Fokus nicht mehr weg.
            if not focused and time.time() - wait_started < 15:
                focused = _focus_window(proc.pid)
                if focused:
                    log("Browserfenster nach vorn geholt")
            time.sleep(2)
        log(f"Zeitueberschreitung beim Login. Letzte Seite: {_page_info(port)}")
        raise BrowserError("Zeitueberschreitung beim Login.")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except Exception:
                proc.kill()
        time.sleep(0.5)
        shutil.rmtree(profile, ignore_errors=True)


def login_via_browser(timeout=300, cancel=lambda: False, progress=lambda text, pct=None: None, accept=None,
                      fill=None, signup=False) -> str:
    """accept(cookie) wirft eine Ausnahme, solange Roblox das Cookie nicht bestaetigt. Erst dann ist der Login fertig.
    fill=(benutzername, passwort) fuellt das Login-Formular aus; CAPTCHA und Codes bleiben beim Nutzer.
    signup=True oeffnet stattdessen die Registrierung; abgeschickt wird sie nur vom Nutzer selbst."""
    candidates = []
    try:
        candidates.append(ensure_chromium(progress, cancel))
    except BrowserError as e:
        if str(e) == "Abgebrochen":
            raise
        log(f"Chromium nicht verfuegbar: {e}")
    candidates += [p for p in system_browsers() if p not in candidates]
    if not candidates:
        raise BrowserError("Kein Browser gefunden und Chromium konnte nicht geladen werden.\nDetails: " + LOG_FILE)
    for exe in candidates:
        try:
            return _try_login(exe, timeout, cancel, progress, accept, fill, signup)
        except _LaunchFailed as e:
            log(f"Start fehlgeschlagen: {e}")
    raise BrowserError("Der Browser konnte nicht gestartet werden.\nDetails in: " + LOG_FILE)
