"""GUI-unabhaengige Hilfsfunktionen (Filter, Sortierung, Parser, Statistik) - gut testbar."""
import re, time

_COOKIE_RE = re.compile(r"_\|WARNING:.*?\|_[0-9A-Fa-f]+")


def extract_cookie(line: str):
    """Findet ein .ROBLOSECURITY-Cookie in einer Textzeile (auch 'name:pass:cookie' oder 'x=...;')."""
    m = _COOKIE_RE.search(line or "")
    if m:
        return m.group(0)
    m = re.search(r"\.ROBLOSECURITY=([^;\s]+)", line or "")
    return m.group(1).strip('"') if m else None


_NAME_RE = re.compile(r"[A-Za-z0-9_]{3,20}")


def signup_problem(username: str, password: str) -> str:
    """Prüft einen Wunsch-Benutzernamen und ein Passwort nach den Roblox-Regeln vor dem Öffnen des Browsers.
    Leer, wenn alles passt; sonst ein kurzer Satz. Ob der Name noch frei ist, sagt erst Roblox im Browser."""
    if not _NAME_RE.fullmatch(username or ""):
        return "Der Benutzername braucht 3 bis 20 Zeichen: nur Buchstaben, Zahlen und _"
    if username.startswith("_") or username.endswith("_") or username.count("_") > 1:
        return "Höchstens ein _ im Benutzernamen, nicht am Anfang oder Ende"
    if len(password or "") < 8:
        return "Das Passwort braucht mindestens 8 Zeichen"
    if username.lower() in password.lower():
        return "Das Passwort darf den Benutzernamen nicht enthalten"
    return ""


def fmt_num(n) -> str:
    return "–" if n is None else f"{int(n):,}".replace(",", ".")


def fmt_time(ts) -> str:
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(ts)) if ts else "–"


def parse_place_id(text: str):
    t = (text or "").strip()
    m = re.search(r"games/(\d+)", t) or re.search(r"[?&]placeId=(\d+)", t, re.I)
    if m:
        return m.group(1)
    return t if t.isdigit() else None


def groups_of(accs) -> list:
    return sorted({a.get("group", "") or "Default" for a in accs}, key=str.lower)


def account_matches(a, query="", flt="Alle") -> bool:
    if flt == "Favoriten" and not a.get("favorite"):
        return False
    if flt == "Abgelaufen" and a.get("status") != "expired":
        return False
    if flt not in ("Alle", "Favoriten", "Abgelaufen") and (a.get("group") or "Default") != flt:
        return False
    q = (query or "").lower().strip()
    if not q:
        return True
    hay = " ".join(str(a.get(k, "")) for k in ("username", "display_name", "notes", "group", "user_id")).lower()
    return all(part in hay for part in q.split())


def sort_accounts(accs, col, reverse=False, presence=None):
    presence = presence or {}

    def key(a):
        name = a["username"].lower()
        if col == "username":
            return name
        if col == "group":
            return ((a.get("group") or "").lower(), name)
        if col == "robux":
            return (a.get("robux") if a.get("robux") is not None else -1, name)
        if col == "prem":
            return (bool(a.get("premium")), name)
        if col == "last":
            return (a.get("last_used") or 0, name)
        if col == "fav":
            return (not a.get("favorite"), name)
        if col == "st":
            return ({"ok": 0, None: 1, "expired": 2}.get(a.get("status"), 1), name)
        if col == "act":
            return (-(presence.get(a["user_id"], {}).get("type", 0)), name)
        if col == "notes":
            return (a.get("notes", "").lower(), name)
        return name
    return sorted(accs, key=key, reverse=reverse)


def account_stats(accs) -> dict:
    return {
        "total": len(accs),
        "ok": sum(1 for a in accs if a.get("status") == "ok"),
        "expired": sum(1 for a in accs if a.get("status") == "expired"),
        "premium": sum(1 for a in accs if a.get("premium")),
        "robux": sum(a.get("robux") or 0 for a in accs),
        "groups": len(groups_of(accs)),
        "favorites": sum(1 for a in accs if a.get("favorite")),
    }
