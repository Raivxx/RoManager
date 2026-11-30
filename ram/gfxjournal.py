"""Die Roblox-Werte, die der Manager ändert, und ihre Wiederherstellung.

Der Manager schreibt vor einem Start Flags und das FPS-Limit in ClientAppSettings.json und - wenn es eingeschaltet
ist - die Roblox-Optionen in GlobalBasicSettings_*.xml. Roblox liest diese Werte beim Start. Ohne Zurücksetzen
würden sie auch für Roblox gelten, das man außerhalb des Managers startet.

Deshalb merkt sich der Manager vor jeder Änderung den ursprünglichen Wert in gfx_journal.json und stellt ihn
später wieder her:
- Flags und FPS-Limit: sobald der Start vorbei ist (Roblox liest sie nur beim Start ein).
- Roblox-Optionen: sobald kein Roblox mehr läuft, weil Roblox sie beim Beenden selbst speichert. Danach werden sie
  noch eine Weile nachgeprüft (VERIFY), falls Roblox sie verspätet schreibt.
- „Jetzt anwenden“ gilt bis zum nächsten Roblox-Start, höchstens ARM_LIMIT Sekunden.
Wird der Manager vorher geschlossen, übernimmt ein kleiner Helfer (main.py --gfx-restore) das Zurücksetzen.
Alle Zugriffe auf das Journal sind gesperrt, weil Manager und Helfer parallel laufen können.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

from . import browser
from .storage import APPDIR

JOURNAL = os.path.join(APPDIR, "gfx_journal.json")
FPS_KEY = "DFIntTaskSchedulerTargetFps"
GRACE = 60            # Sekunden nach dem letzten Start, bis die Flags zurückgesetzt werden
LAUNCH_LIMIT = 1800   # ein Start des Managers dauert höchstens so lange; danach gilt er als abgebrochen
ARM_LIMIT = 4 * 3600  # „Jetzt anwenden“ gilt höchstens so lange
POLL = 10             # Sekunden zwischen den Prüfungen
VERIFY = 120          # Sekunden nach dem Beenden, in denen die Roblox-Optionen noch einmal nachgeprüft werden
COUNT_RETRIES = 6     # so oft darf die Prüfung, ob Roblox läuft, in Folge fehlschlagen, bevor Roblox als beendet gilt
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_lock = threading.RLock()
_count_errors = 0    # Prüfungen in Folge, die fehlgeschlagen sind
_watch = None         # der Wächter-Thread, solange noch etwas zurückgestellt werden muss


# ---------- Journal ----------
def _empty():
    return {"flags": {}, "xml": {}, "hold_until": 0, "launching": 0, "launch_since": 0,
            "armed": False, "armed_until": 0, "migrated": 0, "xml_check_until": 0}


def _load():
    """Der Journal-Inhalt. Eine beschädigte Datei wird beiseitegelegt, damit nichts Altes überschrieben wird."""
    try:
        with open(JOURNAL, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    except ValueError:  # kaputtes JSON. Andere Lesefehler, zum Beispiel eine gesperrte Datei, werden später wiederholt
        try:
            os.replace(JOURNAL, JOURNAL + ".kaputt")
        except OSError:
            pass
        browser.log("Grafik-Journal war beschädigt und wurde beiseitegelegt")
        data = {}
    j = _empty()
    if isinstance(data, dict):
        j.update(data)
    for key in ("flags", "xml"):
        if not isinstance(j.get(key), dict):
            j[key] = {}
    return j


def _save(j):
    os.makedirs(os.path.dirname(JOURNAL), exist_ok=True)
    tmp = JOURNAL + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(j, f, indent=2, ensure_ascii=False)
    os.replace(tmp, JOURNAL)


def _lock_file(fh):
    try:
        if os.name == "nt":
            import msvcrt
            for _ in range(100):  # höchstens etwa 5 Sekunden warten
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    return
                except OSError:
                    time.sleep(0.05)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    except (ImportError, OSError):
        pass  # ohne Sperre weiter: lieber das als ein Hängenbleiben


def _unlock_file(fh):
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except (ImportError, OSError):
        pass


@contextmanager
def _xlock():
    """Sperrt das Journal für diesen Prozess und seine Threads. Manager und Helfer können gleichzeitig laufen."""
    with _lock:
        os.makedirs(os.path.dirname(JOURNAL), exist_ok=True)
        with open(JOURNAL + ".lock", "a+") as fh:
            _lock_file(fh)
            try:
                yield
            finally:
                _unlock_file(fh)


def read_json(path):
    """Inhalt einer JSON-Datei als dict. {} wenn es die Datei nicht gibt, None wenn sie kaputt ist.
    Andere Lesefehler (zum Beispiel eine gesperrte Datei) gehen weiter, damit später noch einmal versucht wird."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def xml_value(text, tag, name):
    """Der Wert eines Eintrags wie <int name="GraphicsQualityLevel">5</int>, oder None, wenn die Datei ihn nicht hat."""
    m = re.search(rf'<{tag} name="{name}">([^<]*)</{tag}>', text)
    return m.group(1) if m else None


def set_xml_value(text, tag, name, value):
    """Setzt den Wert eines vorhandenen Eintrags. Fehlt der Eintrag, passiert nichts."""
    pat = re.compile(rf'(<{tag} name="{name}">)[^<]*(</{tag}>)')
    return pat.sub(lambda m: f"{m.group(1)}{value}{m.group(2)}", text)


# ---------- Merken (vor jeder Änderung aufrufen) ----------
def remember_json(path, keys):
    """Merkt sich den Ausgangswert jedes Schlüssels, bevor der Manager ihn ändert. Beim zweiten Mal bleibt der erste Wert."""
    changed = False
    with _xlock():
        j = _load()
        data = read_json(path)
        if data is not None and keys:
            entry = j["flags"].get(path)
            if entry is None:
                entry = j["flags"][path] = {"existed": os.path.exists(path), "keys": {}}
                changed = True
            for key in keys:
                if key not in entry["keys"]:
                    entry["keys"][key] = {"had": key in data, "value": data.get(key)}
                    changed = True
            if changed:
                _save(j)
    if changed:
        start_watch()


def remember_xml(path, pairs):
    """Merkt sich die Ausgangswerte der Roblox-Optionen. Einträge, die die Datei nicht hat, werden nicht gemerkt."""
    changed = False
    with _xlock():
        j = _load()
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            text = None
        if text is not None:
            entry = j["xml"].setdefault(path, {})
            for tag, name in pairs:
                key = f"{tag}|{name}"
                if key not in entry:
                    value = xml_value(text, tag, name)
                    if value is not None:
                        entry[key] = value
                        changed = True
            if not entry:
                j["xml"].pop(path, None)
            if changed:
                _save(j)
    if changed:
        start_watch()


# ---------- Zurücksetzen ----------
def _restore_flags(j):
    for path, entry in list(j["flags"].items()):
        try:
            data = read_json(path)
        except OSError:
            continue  # gesperrt: beim nächsten Mal wieder versuchen
        if data is not None:
            before = dict(data)
            for key, orig in (entry.get("keys") or {}).items():
                if orig.get("had"):
                    data[key] = orig.get("value")
                else:
                    data.pop(key, None)
            if data != before:
                try:
                    if data or entry.get("existed"):
                        write_json(path, data)
                    elif os.path.exists(path):
                        os.remove(path)
                except OSError:
                    continue  # gesperrt: beim nächsten Mal wieder versuchen
        del j["flags"][path]


def _restore_xml(j):
    """Schreibt die gemerkten Roblox-Optionen zurück. Gibt (geänderte Dateien, Dateien mit Fehler) zurück.
    Fehlt eine Datei, wird sie vergessen; eine gesperrte Datei bleibt gemerkt und wird später noch einmal versucht."""
    changed = failed = 0
    for path, pairs in list(j["xml"].items()):
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            if not os.path.exists(path):
                del j["xml"][path]  # Datei ist weg: nichts mehr zurückzusetzen
            else:
                failed += 1  # gesperrt: beim nächsten Mal wieder versuchen
            continue
        new = text
        for key, value in pairs.items():
            tag, _sep, name = key.partition("|")
            new = set_xml_value(new, tag, name, value)
        if new != text:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new)
            except OSError:
                failed += 1  # gesperrt: beim nächsten Mal wieder versuchen
                continue
            changed += 1
    return changed, failed


def _pending(j):
    return bool(j["flags"] or j["xml"])


def _held(j, now):
    """Startet der Manager gerade oder ist sein Start erst kurz vorbei? Dann bleiben die Werte stehen."""
    if int(j.get("launching") or 0) > 0 and now - float(j.get("launch_since") or 0) < LAUNCH_LIMIT:
        return True
    return now < float(j.get("hold_until") or 0)


def _count(running):
    """Anzahl laufender Roblox-Clients, oder None, wenn die Prüfung gerade fehlschlägt. Nach COUNT_RETRIES Fehlern
    in Folge gilt Roblox als beendet, damit die Werte nicht für immer stehen bleiben."""
    global _count_errors
    try:
        n = running() if running is not None else _process_count()
    except (OSError, ValueError, subprocess.SubprocessError) as ex:
        _count_errors += 1
        if _count_errors == 1:
            browser.log(f"Roblox-Prozesse prüfen: {ex!r}")
        if _count_errors < COUNT_RETRIES:
            return None
        if _count_errors == COUNT_RETRIES:
            browser.log("Roblox-Prozesse lassen sich nicht prüfen, die Roblox-Optionen werden trotzdem zurückgesetzt")
        return 0
    _count_errors = 0
    return n


def _process_count():
    from . import roblox  # erst hier, damit der Helfer schlank bleibt
    return roblox.roblox_process_count()


def _step_xml(j, count, now):
    """Roblox-Optionen zurücksetzen, sobald kein Roblox mehr läuft. Roblox speichert sie beim Beenden selbst und kann sie
    danach noch einmal schreiben, deshalb wird VERIFY Sekunden lang nachgeprüft. Startet vorher wieder ein Roblox, endet
    die Prüfung: dann lädt Roblox die Werte selbst."""
    n = count()
    if n is None:  # die Prüfung ist gerade fehlgeschlagen: später noch einmal
        return
    if not j.get("xml_check_until"):
        if n == 0:
            changed, failed = _restore_xml(j)
            if not failed:
                j["xml_check_until"] = now + VERIFY
                browser.log(f"Roblox-Optionen zurückgesetzt (geändert: {changed})")
        return
    if n > 0:
        j["xml"], j["xml_check_until"] = {}, 0
        return
    changed, failed = _restore_xml(j)
    if changed:
        browser.log("Roblox-Optionen nach dem Beenden erneut geschrieben, wieder zurückgesetzt")
    if not failed and now >= float(j["xml_check_until"]):
        j["xml"], j["xml_check_until"] = {}, 0


def _step(j, running, now):
    """Eine Runde: was jetzt zurückgestellt werden darf, wird zurückgestellt. True, wenn nichts mehr offen ist."""
    counted = []

    def count():
        if not counted:
            counted.append(_count(running))
        return counted[0]

    if j.get("armed"):
        n = count()
        if n is None:
            return False
        if n > 0:  # Roblox ist gestartet: die Werte gelten für diesen Start
            j["armed"] = False
            j["hold_until"] = max(float(j.get("hold_until") or 0), now + GRACE)
        elif now >= float(j.get("armed_until") or 0):
            j["armed"] = False
        else:
            return False
    if _held(j, now):
        return False
    if j["flags"]:
        _restore_flags(j)
    if j["xml"]:
        _step_xml(j, count, now)
    return not _pending(j)


def settle(running=None, now=None):
    """Stellt zurück, was jetzt sicher zurückgestellt werden kann. True, wenn danach nichts mehr offen ist.
    running: liefert die Anzahl laufender Roblox-Clients (Standard: Windows-Prozessliste)."""
    now = time.time() if now is None else now
    with _xlock():
        j = _load()
        if not _pending(j):
            return True
        before = json.dumps(j, sort_keys=True)
        done = _step(j, running, now)
        if json.dumps(j, sort_keys=True) != before:
            _save(j)
        return done


# ---------- Zustand des Managers ----------
def launch_started():
    """Der Manager startet Roblox. Bis der Start vorbei ist, bleiben die Werte stehen. Eine „Jetzt anwenden“-Vorschau
    endet dabei: der Manager setzt die Werte für seinen Start ohnehin selbst und stellt sie danach zurück."""
    try:
        with _xlock():
            j = _load()
            n = int(j.get("launching") or 0)
            if n <= 0:
                j["launch_since"] = time.time()
            j["launching"] = n + 1
            j["armed"] = False
            j["xml_check_until"] = 0  # ein neuer Start beendet eine laufende Nachprüfung; die Ausgangswerte bleiben
            _save(j)
    except OSError as ex:
        browser.log(f"Grafik-Journal: {ex!r}")


def launch_finished():
    """Der Start ist vorbei. Danach wird noch GRACE Sekunden gewartet, bis Roblox alles eingelesen hat."""
    try:
        with _xlock():
            j = _load()
            j["launching"] = max(0, int(j.get("launching") or 0) - 1)
            if j["launching"] == 0:
                j["hold_until"] = time.time() + GRACE
            _save(j)
    except OSError as ex:
        browser.log(f"Grafik-Journal: {ex!r}")
    start_watch()


def arm():
    """„Jetzt anwenden“: die Werte gelten für den nächsten Roblox-Start, höchstens ARM_LIMIT Sekunden lang."""
    try:
        with _xlock():
            j = _load()
            j["armed"] = True
            j["armed_until"] = time.time() + ARM_LIMIT
            j["xml_check_until"] = 0
            _save(j)
    except OSError as ex:
        browser.log(f"Grafik-Journal: {ex!r}")
        return
    start_watch()


def disarm():
    with _xlock():
        j = _load()
        if j["armed"]:
            j["armed"] = False
            _save(j)


def migrated():
    with _xlock():
        return bool(_load()["migrated"])


def mark_migrated():
    with _xlock():
        j = _load()
        j["migrated"] = 1
        _save(j)


# ---------- Hintergrund ----------
def start_watch():
    """Startet im Hintergrund den Wächter, solange noch Werte zurückgestellt werden müssen."""
    global _watch
    with _lock:
        if _watch is not None:
            return
        try:
            with _xlock():
                pending = _pending(_load())
        except OSError:
            return
        if pending:
            _watch = threading.Thread(target=_run_watch, name="gfx-waechter", daemon=True)
            _watch.start()


def _run_watch():
    global _watch
    errors = 0
    while True:
        time.sleep(POLL)  # erst warten: der Aufrufer setzt Start- oder Vormerk-Merker manchmal erst nach dem Schreiben
        with _lock:
            try:
                if settle():
                    _watch = None
                    return
                errors = 0
            except Exception as ex:  # noqa - der Wächter darf nicht still sterben, aber auch nicht endlos Fehler schreiben
                errors += 1
                browser.log(f"Grafik-Werte zurücksetzen: {ex!r}")
                if errors >= 5:
                    _watch = None
                    return


def wait_and_restore(limit=24 * 3600):
    """Für den Helfer nach dem Beenden des Managers: wartet, bis alles zurückgestellt ist, höchstens limit Sekunden.
    Lesefehler werden wiederholt; nach fünf Fehlern in Folge gibt der Helfer auf."""
    end = time.time() + limit
    errors = 0
    while True:
        try:
            if settle():
                return True
            errors = 0
        except (OSError, ValueError) as ex:
            errors += 1
            browser.log(f"Grafik-Werte zurücksetzen: {ex!r}")
            if errors >= 5:
                return False
        if time.time() >= end:
            return False
        time.sleep(POLL)


def on_exit():
    """Beim Schließen des Managers: was schon sicher ist, wird jetzt zurückgesetzt. Der Rest übernimmt ein Helfer,
    auch wenn das Journal gerade nicht gelesen werden kann."""
    try:
        done = settle()
    except Exception as ex:  # noqa - beim Beenden darf nichts schiefgehen, der Helfer versucht es erneut
        browser.log(f"Grafik-Werte beim Beenden: {ex!r}")
        done = False
    if not done:
        spawn_helper()


def spawn_helper():
    """Startet einen kleinen Hintergrundprozess, der nach dem Beenden des Managers weiter zurücksetzt."""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--gfx-restore"]
    else:
        cmd = [sys.executable, os.path.join(ROOT, "main.py"), "--gfx-restore"]
    extra = {}
    if os.name == "nt":  # losgelöst vom Manager und ohne Fenster
        extra["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True, **extra)
    except OSError as ex:
        browser.log(f"Helfer starten: {ex!r}")
        return False
    return True
