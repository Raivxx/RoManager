"""Zusaetzliche Roblox-Web-API-Abfragen (Stats, Praesenz, Spiele, Server)."""
import json, urllib.parse

from .roblox import RobloxError, _post_json, _request

PRESENCE = {0: "Offline", 1: "Online", 2: "Im Spiel", 3: "Studio"}


def _get_json(url, cookie=None):
    r = _request(url, cookie=cookie)
    if r.status != 200:
        raise RobloxError(f"HTTP {r.status}")
    return json.loads(r.read())


def _safe(fn, default=None):
    try:
        return fn()
    except (RobloxError, ValueError, KeyError, TypeError):
        return default


def fetch_stats(cookie, uid) -> dict:
    """Robux, Premium, Freundeanzahl (je Wert None, wenn nicht abrufbar)."""
    return {
        "robux": _safe(lambda: _get_json(f"https://economy.roblox.com/v1/users/{uid}/currency", cookie)["robux"]),
        "premium": _safe(lambda: bool(_get_json(f"https://premiumfeatures.roblox.com/v1/users/{uid}/validate-membership", cookie))),
        "friends": _safe(lambda: _get_json(f"https://friends.roblox.com/v1/users/{uid}/friends/count", cookie)["count"]),
    }


def parse_presence(data: dict) -> dict:
    out = {}
    for p in data.get("userPresences", []):
        t = int(p.get("userPresenceType", 0))
        out[p["userId"]] = {"type": t, "label": PRESENCE.get(t, "?"), "where": p.get("lastLocation") or "",
                            "place": p.get("rootPlaceId") or p.get("placeId"), "job": p.get("gameId")}
    return out


def presence(cookie, user_ids) -> dict:
    status, body = _post_json(cookie, "https://presence.roblox.com/v1/presence/users", {"userIds": list(user_ids)})
    if status != 200:
        raise RobloxError(f"Praesenz-Abfrage fehlgeschlagen (HTTP {status})")
    return parse_presence(json.loads(body))


def headshot(uid, size=150):
    """PNG-Bytes des Avatar-Kopfs oder None."""
    d = _safe(lambda: _get_json(f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={uid}&size={size}x{size}&format=Png"))
    url = ((d or {}).get("data") or [{}])[0].get("imageUrl")
    if not url:
        return None
    r = _request(url)
    return r.read() if r.status == 200 else None


def game_info(place_id) -> dict:
    uni = _get_json(f"https://apis.roblox.com/universes/v1/places/{place_id}/universe").get("universeId")
    if not uni:
        raise RobloxError("Spiel nicht gefunden")
    rows = _get_json(f"https://games.roblox.com/v1/games?universeIds={uni}").get("data") or []
    if not rows:
        raise RobloxError("Spiel nicht gefunden")
    g = rows[0]
    return {"place": str(place_id), "name": g.get("name", "?"), "playing": g.get("playing", 0),
            "visits": g.get("visits", 0), "max": g.get("maxPlayers", 0), "favorites": g.get("favoritedCount", 0)}


def parse_servers(data: dict) -> list:
    return [{"id": s["id"], "playing": s.get("playing", 0), "max": s.get("maxPlayers", 0),
             "ping": s.get("ping"), "fps": round(s["fps"]) if s.get("fps") else None}
            for s in data.get("data", [])]


def public_servers(place_id, cookie=None, order="Desc", limit=100, cursor=None):
    q = {"sortOrder": order, "limit": limit, "excludeFullGames": "false"}
    if cursor:
        q["cursor"] = cursor
    d = _get_json(f"https://games.roblox.com/v1/games/{place_id}/servers/Public?" + urllib.parse.urlencode(q), cookie)
    return parse_servers(d), d.get("nextPageCursor")


def user_id_by_name(name):
    import urllib.request
    req_body = {"usernames": [name], "excludeBannedUsers": False}
    r = _request("https://users.roblox.com/v1/usernames/users", "POST", body=req_body)
    if r.status != 200:
        raise RobloxError(f"HTTP {r.status}")
    rows = json.loads(r.read()).get("data") or []
    if not rows:
        raise RobloxError("Benutzer nicht gefunden")
    return rows[0]["id"]


def refresh_account(acc: dict) -> dict:
    """Prueft Cookie und holt Stats. Setzt status ok/expired. Wirft nie."""
    import time
    from . import roblox
    try:
        acc.update(roblox.get_user(acc["cookie"]))
    except RobloxError:
        acc["status"] = "expired"
        acc["checked"] = int(time.time())
        return acc
    acc.update({k: v for k, v in fetch_stats(acc["cookie"], acc["user_id"]).items() if v is not None})
    acc["status"], acc["checked"] = "ok", int(time.time())
    return acc


def headshots_batch(user_ids, size=48) -> dict:
    """{user_id: PNG-Bytes} fuer runde Avatar-Koepfe (Batch-Abfrage, max. 100 IDs)."""
    ids = list(user_ids)[:100]
    if not ids:
        return {}
    d = _safe(lambda: _get_json("https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds=" + ",".join(map(str, ids)) +
                                f"&size={size}x{size}&format=Png&isCircular=true"), {}) or {}
    out = {}
    for row in d.get("data", []):
        url = row.get("imageUrl")
        if url and row.get("state") == "Completed":
            r = _request(url)
            if r.status == 200:
                out[row["targetId"]] = r.read()
    return out
