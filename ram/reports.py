"""Berichte der Werkzeuge-Seite: Auswertungen der Konten und des Verlaufs, Speicherplatz, Diagnosepaket
und Backup-Prüfung. Die Funktionen lesen nur. Cookies, Passwörter und Proxy-Adressen stehen in keiner Ausgabe."""
import json
import os
import platform
import re
import time
import zipfile

from . import __version__, logic

DAY = 24 * 60 * 60
STALE_DAYS = 30
MAX_NAMES = 12  # Namen, die in einer Zeile stehen
MAX_ROWS = 15  # Konten in der Startstatistik
LOG_TAIL = 2 * 1024 * 1024  # vom Protokoll landet nur das Ende im Diagnosepaket
HISTORY_HEADER = ["Zeit", "Konten", "Spiel-ID", "Spiel", "Server-ID"]
VIEWS = "Konten, Spiele, Server, Verlauf, AFK-Modus, Grafik, Werkzeuge, Einstellungen"
_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>])")
_SECRET_RE = re.compile(r"_\|WARNING:.*?\|_[0-9A-Fa-f]+|\.ROBLOSECURITY=[^;\s]+")
_FORMULA_START = ("=", "+", "-", "@")


def md(text) -> str:
    """Text so setzen, dass Markdown ihn nicht als Auszeichnung liest (z. B. Benutzernamen mit „_“)."""
    return _MD_SPECIAL.sub(r"\\\1", str(text))


def _label(a) -> str:
    return str(a.get("username") or f"Konto {a.get('user_id')}")


def _group(a) -> str:
    return str(a.get("group") or "").strip() or "Default"  # so heißt die Gruppe auch in der Kontenliste


def _konten(n) -> str:
    return "1 Konto" if n == 1 else f"{n} Konten"


def _join(names) -> str:
    shown = ", ".join(md(n) for n in names[:MAX_NAMES])
    more = len(names) - MAX_NAMES
    return f"{shown} … und {more} weitere" if more > 0 else shown


def _int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _count(value) -> int:
    return len(value) if isinstance(value, list) else 0


def _stale(a, now) -> bool:
    try:
        return not a.get("last_used") or now - float(a["last_used"]) > STALE_DAYS * DAY
    except (TypeError, ValueError):
        return True


def _cell(value) -> str:
    """Tabellenzelle: Excel würde „=…“ oder „+…“ als Formel ausführen, daher davor ein Apostroph."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


# ---------- Konten ----------
def health_report(accounts, now=None) -> str:
    """Konten-Check: was man sich ansehen könnte. Ändert nichts."""
    if not accounts:
        return "Noch keine Konten vorhanden."
    now = time.time() if now is None else now
    findings = [
        ("Abgelaufen", [_label(a) for a in accounts if a.get("status") == "expired"]),
        ("Noch nicht geprüft", [_label(a) for a in accounts if not a.get("status")]),
        (f"Nie benutzt oder seit {STALE_DAYS} Tagen nicht", [_label(a) for a in accounts if _stale(a, now)]),
    ]
    same_cookie = {}
    for a in accounts:
        if a.get("cookie"):
            same_cookie.setdefault(a["cookie"], []).append(_label(a))
    head = [f"**{_konten(len(accounts))} ausgewertet.**", ""]
    found = [f"- **{title}** ({len(names)}): {_join(names)}" for title, names in findings if names]
    found += [f"- **Gleiches Cookie** bei {len(names)} Konten: {_join(names)}"
              for names in same_cookie.values() if len(names) > 1]
    if found:
        return "\n".join(head + found + ["", "Der Konten-Check ändert nichts. Die Liste zeigt nur, was du dir ansehen kannst."])
    return "\n".join(head + ["Alles in Ordnung."])


def group_report(accounts) -> str:
    """Gruppen mit Anzahl, gültigen und abgelaufenen Konten und der Robux-Summe."""
    if not accounts:
        return "Noch keine Konten vorhanden."
    groups = {}
    for a in accounts:
        g = groups.setdefault(_group(a), {"n": 0, "ok": 0, "expired": 0, "robux": 0})
        g["n"] += 1
        g["ok"] += a.get("status") == "ok"
        g["expired"] += a.get("status") == "expired"
        g["robux"] += _int(a.get("robux"))
    lines = [f"- **{md(name)}**: {_konten(g['n'])}, {g['ok']} gültig, {g['expired']} abgelaufen, "
             f"{logic.fmt_num(g['robux'])} Robux"
             for name, g in sorted(groups.items(), key=lambda kv: kv[0].lower())]
    return "\n".join(lines + ["", "Die Robux stammen aus der letzten Prüfung."])


def starts_report(history, accounts, now=None) -> str:
    """Wie oft jedes Konto im Verlauf vorkommt: in den letzten 7 und 30 Tagen."""
    if not history:
        return "Noch keine Starts im Verlauf."
    now = time.time() if now is None else now
    labels = {str(a.get("user_id")): _label(a) for a in accounts}
    week, month, recent = {}, {}, 0
    for h in history:
        age = now - _int(h.get("t"))
        if age <= 30 * DAY:
            recent += 1
        for uid in {str(u) for u in (h.get("users") or [])}:
            if age <= 30 * DAY:
                month[uid] = month.get(uid, 0) + 1
            if age <= 7 * DAY:
                week[uid] = week.get(uid, 0) + 1
    lines = [f"**{len(history)} Einträge im Verlauf**, davon {recent} in den letzten 30 Tagen.", ""]
    if not month:
        return "\n".join(lines + ["In den letzten 30 Tagen wurde kein Konto gestartet."])
    ranked = sorted(month, key=lambda uid: (-month[uid], labels.get(uid, f"Konto {uid}").lower()))
    for uid in ranked[:MAX_ROWS]:
        label = labels.get(uid, f"Konto {uid}")
        lines.append(f"- **{md(label)}**: {week.get(uid, 0)} in 7 Tagen, {month[uid]} in 30 Tagen")
    if len(ranked) > MAX_ROWS:
        lines.append(f"- … und {len(ranked) - MAX_ROWS} weitere Konten")
    return "\n".join(lines)


def history_rows(history, accounts) -> list:
    """Die Startliste als Tabelle (Kopfzeile zuerst). Ohne Cookies."""
    labels = {str(a.get("user_id")): _label(a) for a in accounts}
    rows = [list(HISTORY_HEADER)]
    for h in history:
        users = ", ".join(labels.get(str(u), f"Konto {u}") for u in (h.get("users") or []))
        rows.append([logic.fmt_time(h.get("t")), _cell(users), _cell(h.get("place")),
                     _cell(h.get("name")), _cell(h.get("job"))])
    return rows


def names_text(accounts) -> str:
    """Benutzernamen, eine Zeile pro Konto. Ohne Cookies."""
    return "\n".join(str(a["username"]) for a in accounts if a.get("username"))


def shortcuts_text(settings) -> str:
    """Die Kurzbefehle, so wie sie gerade eingestellt sind."""
    def key(name):
        value = str(settings.get(name) or "").strip()
        return md(value) if value else "nicht belegt"
    launch = str(settings.get("key_launch") or "").strip()
    start = "Enter" if launch in ("", "Return", "Enter") else f"Enter oder {md(launch)}"
    return "\n".join([
        f"- **Seiten wechseln**: Ctrl+1 bis Ctrl+8 ({VIEWS})",
        f"- **Schnellsuche**: {key('key_search')}",
        f"- **Neues Konto**: {key('key_new')}",
        f"- **Ausgewählte prüfen**: {key('key_check')} (in der Kontenliste)",
        f"- **Ausgewählte starten**: {start} (in der Kontenliste)",
        "- **Ausgewählte entfernen**: Entf (in der Kontenliste)",
    ])


# ---------- Speicher ----------
def human_size(n) -> str:
    size = float(n or 0)
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            text = f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            return text.replace(".", ",")
        size /= 1024
    return f"{size:.1f} GB".replace(".", ",")


def folder_size(path) -> int:
    total = 0
    if not path or not os.path.isdir(path):
        return 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def file_size(path) -> int:
    try:
        return os.path.getsize(path)
    except (OSError, TypeError):
        return 0


def storage_report(items) -> str:
    """items: Liste von (Bezeichnung, Bytes)."""
    lines = [f"- **{label}**: {human_size(size)}" for label, size in items]
    lines.append(f"- **Gesamt**: {human_size(sum(size for _, size in items))}")
    return "\n".join(lines)


# ---------- Diagnosepaket ----------
def diagnostic_info(accounts, settings, now=None) -> str:
    now = time.time() if now is None else now
    expired = sum(1 for a in accounts if a.get("status") == "expired")
    lines = [
        f"RoManager Manager {__version__}",
        f"Erstellt: {time.strftime('%d.%m.%Y %H:%M', time.localtime(now))}",
        f"System: {platform.platform()}",
        f"Python: {platform.python_version()}",
        f"Konten: {len(accounts)} (davon abgelaufen: {expired})",
        f"Gruppen: {len({_group(a) for a in accounts})}",
        f"Verlauf: {'an' if settings.get('keep_history', True) else 'aus'}",
        f"Roblox-Version: {settings.get('roblox_version', 'auto')}",
        "",
        "Nicht enthalten sind Cookies, Passwörter und Proxy-Adressen.",
        "Im Protokoll sind Kontonamen entfernt, und dein Benutzerordner ist durch ~ ersetzt.",
    ]
    return "\n".join(lines) + "\n"


def settings_for_diagnostic(settings) -> dict:
    data = {k: v for k, v in settings.items() if k not in ("gfx", "geometry")}
    if data.get("proxy"):
        data["proxy"] = "(gesetzt, nicht enthalten)"  # Zugangsdaten können in der Adresse stehen
    return data


def clean_log(text, secrets=(), home="") -> str:
    """Protokoll ohne Cookies, bekannte Kontonamen und Proxy-Adressen. Der Benutzerordner wird zu ~."""
    text = _SECRET_RE.sub("[Cookie entfernt]", text)
    if home and len(home) > 3:  # „/“ oder „C:\\“ dürfen nicht ersetzt werden
        text = text.replace(home, "~")
    for secret in sorted({str(s) for s in secrets if s and len(str(s)) >= 3}, key=len, reverse=True):
        text = text.replace(secret, "[entfernt]")
    return text


def write_diagnostic_zip(path, info_text, settings_data, log_path=None, secrets=(), home=""):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("info.txt", info_text)
        z.writestr("einstellungen.json", json.dumps(settings_data, indent=2, ensure_ascii=False))
        if log_path and os.path.isfile(log_path):
            size = os.path.getsize(log_path)
            with open(log_path, "rb") as f:
                if size > LOG_TAIL:
                    f.seek(size - LOG_TAIL)
                raw = f.read()
            z.writestr("protokoll.txt", clean_log(raw.decode("utf-8", errors="replace"), secrets, home))


# ---------- Backup prüfen ----------
def backup_report(data, known_ids) -> str:
    """data: das entschlüsselte Backup. known_ids: user_ids als Text, die schon im Manager sind."""
    accounts = [a for a in data.get("accounts") or [] if isinstance(a, dict)]
    lib = data.get("lib") if isinstance(data.get("lib"), dict) else {}
    new = sum(1 for a in accounts if str(a.get("user_id")) not in known_ids)
    return "\n".join([
        "**Das Backup ist in Ordnung.** Das Passwort stimmt.",
        "",
        f"- **Konten**: {len(accounts)} ({new} neu, {len(accounts) - new} schon vorhanden)",
        f"- **Spiele**: {_count(lib.get('games'))}",
        f"- **Profile**: {_count(lib.get('profiles'))}",
        f"- **Verlauf**: {_count(lib.get('history'))} Einträge",
        "",
        "Nichts wurde geändert.",
    ])
