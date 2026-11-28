"""AFK-Modus: drueckt in zufaelligen Abstaenden eine harmlose Taste in allen Roblox-Fenstern (nur Windows).

Hintergrund-Modus: Die Taste wird per Windows-Nachricht an das Fenster geschickt, ohne den Fokus zu wechseln.
Vordergrund-Modus: Das Fenster wird kurz nach vorne geholt, die Taste gedrueckt, danach kehrt der Fokus zurueck.
Ob Roblox eine Taste als Aktivitaet wertet, haengt vom Spiel und der Roblox-Version ab."""
import random, sys, threading, time

WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
KEYS = {  # Anzeigename -> virtueller Tastencode. F15/F16 tun im Spiel meist nichts.
    "F15 (harmlos)": 0x7E,
    "F16 (harmlos)": 0x7F,
    "Shift": 0x10,
    "Strg": 0x11,
    "Leertaste (springt)": 0x20,
}
DEFAULT_KEY = "F15 (harmlos)"
MODES = ["Hintergrund (empfohlen)", "Vordergrund (kurz)"]


def roblox_windows() -> list:
    """Sichtbare Fenster aller laufenden RobloxPlayerBeta-Prozesse. Leer ausserhalb von Windows."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes
    from .roblox import roblox_pids
    pids = roblox_pids()
    if not pids:
        return []
    user32 = ctypes.windll.user32
    found = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True
    user32.EnumWindows(EnumProc(cb), 0)
    return found


def _press_window(hwnd, vk: int, mode: str):
    import ctypes
    user32 = ctypes.windll.user32
    sc = user32.MapVirtualKeyW(vk, 0)
    if mode.startswith("Hintergrund"):
        user32.PostMessageW(hwnd, WM_KEYDOWN, vk, 1 | (sc << 16))
        time.sleep(0.08)
        user32.PostMessageW(hwnd, WM_KEYUP, vk, 1 | (sc << 16) | (1 << 30) | (1 << 31))
        return
    prev = user32.GetForegroundWindow()
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)              # SW_RESTORE, nur wenn minimiert
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.15)
    user32.keybd_event(vk, sc, 0, 0)
    time.sleep(0.06)
    user32.keybd_event(vk, sc, 2, 0)            # KEYEVENTF_KEYUP
    if prev and prev != hwnd:
        user32.SetForegroundWindow(prev)


class AfkController:
    """Laeuft in einem eigenen Thread und greift nicht auf die Oberflaeche zu."""

    def __init__(self):
        self._stop = threading.Event()
        self._thread = None
        self.running = False
        self.count = 0          # Druecke (Runden) seit Programmstart
        self.windows = 0        # Fenster beim letzten Druck
        self.last = None        # Zeitpunkt des letzten Drucks
        self.next_at = None     # geplanter naechster Druck
        self.last_error = ""

    def start(self, cfg: dict):
        self.stop()
        ev = threading.Event()
        self._stop = ev
        self.running = True
        self._thread = threading.Thread(target=self._loop, args=(dict(cfg), ev), daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self.running = False
        self.next_at = None

    def press_now(self, cfg: dict) -> int:
        """Einmal sofort drucken. Gibt die Anzahl der erreichten Fenster zurueck."""
        return self._press(cfg)

    def _press(self, cfg: dict) -> int:
        if sys.platform != "win32":
            self.last_error = "Der AFK-Modus funktioniert nur unter Windows"
            return 0
        try:
            wins = roblox_windows()
            vk = KEYS.get(cfg.get("key"), KEYS[DEFAULT_KEY])
            for h in wins:
                _press_window(h, vk, cfg.get("mode", MODES[0]))
        except Exception as ex:  # noqa - Fehler nicht den Thread beenden lassen
            self.last_error = f"{ex!r}"
            return 0
        self.windows = len(wins)
        if wins:
            self.count += 1
            self.last = time.time()
            self.last_error = ""
        else:
            self.last_error = "Kein Roblox-Fenster gefunden"
        return len(wins)

    def _loop(self, cfg: dict, ev: threading.Event):
        lo = max(1, int(cfg.get("min", 5)))
        hi = max(lo, int(cfg.get("max", 10)))
        try:
            while not ev.is_set():
                wait = random.uniform(lo, hi) * 60
                self.next_at = time.time() + wait
                if ev.wait(wait):
                    break
                self._press(cfg)
        finally:
            if self._stop is ev:
                self.running = False
                self.next_at = None
