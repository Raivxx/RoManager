"""Import von Accounts aus Dateien/Ordnern: *.cookie, *.txt, *.csv, *.json (z. B. accounts.json + u<ID>.cookie).
Rein lokal, ohne Netzwerk - die Pruefung der Cookies passiert danach in der GUI."""
import json, os, re
from urllib.parse import unquote

COOKIE_RE = re.compile(r"_\|WARNING:.*?\|_[0-9A-Fa-f]{20,}")
EXTS = (".cookie", ".txt", ".csv", ".json", ".log", ".dat", ".acc", ".session", ".bin")
# Dateinamen ohne Endung, die trotzdem gelesen werden (manche Manager, z. B. ExoPanda: "accounts")
NO_EXT_NAMES = {"accounts", "account", "cookies", "data", "index", "session", "sessions"}
ID_KEYS = ("userid", "user_id", "id", "uid", "robloxid")
NAME_KEYS = ("username", "name", "user", "login", "robloxusername")
GROUP_KEYS = ("group", "groupname", "folder", "category")
NOTE_KEYS = ("notes", "note", "description", "alias", "comment", "comments")
MAX_BYTES = 2_000_000


def find_cookies(text: str) -> list:
    """Alle .ROBLOSECURITY-Cookies in einem Text (auch URL-kodiert, Netscape-Format, name:pw:cookie)."""
    texts = [text]
    if "%7C" in text or "%7c" in text:
        texts.append(unquote(text))
    found = []
    for t in texts:
        found += COOKIE_RE.findall(t)
    if not found:
        for t in texts:
            for m in re.finditer(r"\.ROBLOSECURITY[=\t ]+\"?([^;\s\"]{60,})", t):
                found.append(m.group(1))
    return list(dict.fromkeys(found))


def _key(d, names):
    low = {str(k).lower().replace(" ", "").replace("-", ""): k for k in d}
    for n in names:
        if n in low:
            return d[low[n]]
    return None


def _meta(d: dict) -> dict:
    uid, name = _key(d, ID_KEYS), _key(d, NAME_KEYS)
    out = {}
    try:
        uid = int(uid)
        if uid > 1000:
            out["user_id"] = uid
    except (TypeError, ValueError):
        pass
    if isinstance(name, str) and name.strip() and name.strip().lstrip(".").lower() != "roblosecurity":
        out["username"] = name.strip()
    g, n = _key(d, GROUP_KEYS), _key(d, NOTE_KEYS)
    if isinstance(g, str) and g.strip():
        out["group"] = g.strip()
    if isinstance(n, str) and n.strip():
        out["notes"] = n.strip()
    return out


def _walk(obj, entries, metas, source, ctx=None):
    if isinstance(obj, dict):
        meta = _meta(obj)
        has_cookie = False
        for v in obj.values():
            if isinstance(v, str):
                for c in find_cookies(v) if len(v) > 60 else []:
                    entries.append({"cookie": c, "source": source, **meta})
                    has_cookie = True
        if not has_cookie and "user_id" in meta:
            metas[meta["user_id"]] = meta
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _walk(v, entries, metas, source)
    elif isinstance(obj, list):
        for v in obj:
            if isinstance(v, str):
                for c in find_cookies(v) if len(v) > 60 else []:
                    entries.append({"cookie": c, "source": source})
            else:
                _walk(v, entries, metas, source)


def _uid_from_name(base):
    m = re.fullmatch(r"u?(\d{5,})(?:\.[a-z]+)?", base, re.I) or re.match(r"u(\d{5,})", base, re.I)
    return int(m.group(1)) if m else None


def parse_text(text: str, filename: str = "") -> tuple:
    """Gibt (entries, metas) zurueck. entries: Cookies (+ evtl. Name/ID/Gruppe/Notiz), metas: user_id -> Metadaten."""
    entries, metas = [], {}
    base = os.path.basename(filename)
    stripped = text.lstrip("\ufeff \t\r\n")
    if stripped.startswith(("{", "[")):
        try:
            _walk(json.loads(stripped), entries, metas, base)
            if entries or metas:
                uid = _uid_from_name(base)
                if uid and len(entries) == 1:
                    entries[0].setdefault("user_id", uid)
                return entries, metas
        except ValueError:
            pass
    cookies = find_cookies(text)
    uid = _uid_from_name(base) if len(cookies) == 1 else None
    for c in cookies:
        e = {"cookie": c, "source": base}
        if uid:
            e["user_id"] = uid
        entries.append(e)
    return entries, metas



def decode_bytes(b: bytes) -> str:
    """Bytes -> Text; erkennt UTF-8(BOM), UTF-16 (mit/ohne BOM)."""
    if b.startswith(b"\xef\xbb\xbf"):
        return b[3:].decode("utf-8", "ignore")
    if b.startswith((b"\xff\xfe", b"\xfe\xff")):
        return b.decode("utf-16", "ignore")
    head = b[:400]
    if b"\x00" in head:
        even, odd = head[0::2].count(0), head[1::2].count(0)
        return b.decode("utf-16-le" if odd >= even else "utf-16-be", "ignore")
    return b.decode("utf-8", "ignore")


def _b64_bytes(text: str):
    import base64, binascii
    t = re.sub(r"\s+", "", text)
    if len(t) < 40 or not re.fullmatch(r"[A-Za-z0-9+/_=-]+", t):
        return None
    t += "=" * (-len(t) % 4)
    for dec in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            return dec(t)
        except (binascii.Error, ValueError):
            continue
    return None


DPAPI_HEADER = b"\x01\x00\x00\x00\xd0\x8c\x9d\xdf"
DPAPI_REASONS = {
    0x8009000B: "anderer Windows-Benutzer oder anderer PC – nur dort entschlüsselbar",
    0xD: "falscher/fehlender Zusatz-Schlüssel (Entropie) des erzeugenden Programms",
    0x80090005: "falscher/fehlender Zusatz-Schlüssel (Entropie) des erzeugenden Programms",
    0x5: "Zugriff verweigert",
}


def entropy_variants(keys) -> list:
    out = [None]
    for k in keys or []:
        k = (k or "").strip()
        if k:
            out += [k.encode("utf-8"), k.encode("utf-16-le")]
            b = _b64_bytes(k)
            if b:
                out.append(b)
    return list(dict.fromkeys(out))


def dpapi_reason(raw: bytes, keys=None) -> str:
    """Warum laesst sich ein DPAPI-Block nicht oeffnen? (nur Windows)"""
    try:
        from .storage import StorageError, _dpapi
    except ImportError:
        return "DPAPI nicht verfuegbar"
    last = ""
    for ent in entropy_variants(keys):
        try:
            _dpapi(raw, protect=False, entropy=ent)
            return "laesst sich entschluesseln, enthaelt aber kein Cookie"
        except StorageError as ex:
            last = str(ex)
    m = re.search(r"Code (0x[0-9a-f]+)", last)
    if m:
        code = int(m.group(1), 16)
        return f"DPAPI-Fehler {m.group(1)}: {DPAPI_REASONS.get(code, 'unbekannt')}"
    return last or "unbekannt"


def candidate_texts(raw: bytes, keys=None):
    """Moegliche Klartext-Varianten einer Datei: direkt, Base64, Hex, Windows-DPAPI (nur dein Benutzerkonto)."""
    text = decode_bytes(raw)
    yield text
    blobs = []
    b = _b64_bytes(text)
    if b:
        blobs.append(b)
        yield decode_bytes(b)
    t = re.sub(r"\s+", "", text)
    if len(t) >= 40 and len(t) % 2 == 0 and re.fullmatch(r"[0-9a-fA-F]+", t):
        blobs.append(bytes.fromhex(t))
        yield decode_bytes(blobs[-1])
    try:
        from .storage import _dpapi
        for blob in [raw] + blobs:
            for ent in entropy_variants(keys):
                try:
                    yield decode_bytes(_dpapi(blob, protect=False, entropy=ent))
                    break
                except Exception:  # noqa - kein DPAPI-Blob / falscher Schluessel / kein Windows
                    continue
    except ImportError:
        return


def describe_bytes(raw: bytes) -> str:
    """Nur Struktur-Infos (KEIN Inhalt) - zum Weitergeben bei Problemen."""
    head = raw[:400]
    if raw.startswith(DPAPI_HEADER):
        return f"{len(raw)} Bytes, Windows-DPAPI-verschluesselt"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in head:
        kind = "UTF-16-Text" if (head[1::2].count(0) > len(head) // 4 or head[0::2].count(0) > len(head) // 4) else "binaer"
    else:
        printable = sum(32 <= c < 127 or c in (9, 10, 13) for c in head) / max(len(head), 1)
        kind = "Text" if printable > 0.95 else "binaer/verschluesselt"
    return f"{len(raw)} Bytes, {kind}, Start-Bytes {raw[:6].hex()}"


def parse_bytes(raw: bytes, filename: str = "", keys=None) -> tuple:
    for text in candidate_texts(raw, keys):
        entries, metas = parse_text(text, filename)
        if entries or metas:
            return entries, metas
    return [], {}


def collect_files(paths) -> list:
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, _dirs, names in os.walk(p):
                for n in sorted(names):
                    low = n.lower()
                    if low.endswith(EXTS) or os.path.splitext(low)[0] in NO_EXT_NAMES or ("." not in n and re.fullmatch(r"u?\d{5,}", low)):
                        files.append(os.path.join(root, n))
        elif os.path.isfile(p):
            files.append(p)
    return files


def parse_paths(paths, keys=None) -> dict:
    """Liest Dateien/Ordner. Ergebnis: {entries, files, skipped}. Metadaten (z. B. aus accounts.json) werden
    ueber die User-ID den Cookies zugeordnet; doppelte Cookies fallen weg."""
    entries, metas, skipped, files, unknown = [], {}, [], collect_files(paths), []
    for f in files:
        try:
            if os.path.getsize(f) > MAX_BYTES:
                skipped.append(f"{os.path.basename(f)} (zu gross)")
                continue
            with open(f, "rb") as fh:
                raw = fh.read()
            e, m = parse_bytes(raw, f, keys)
            if not e and not m:
                info = describe_bytes(raw)
                if raw.startswith(DPAPI_HEADER):
                    info += " – " + dpapi_reason(raw, keys)
                unknown.append(f"{os.path.basename(f)}: {info}")
        except OSError as ex:
            skipped.append(f"{os.path.basename(f)} ({ex.strerror})")
            continue
        entries += e
        metas.update(m)
    seen, out = set(), []
    for e in entries:
        if e["cookie"] in seen:
            continue
        seen.add(e["cookie"])
        meta = metas.get(e.get("user_id"), {})
        for k, v in meta.items():
            e.setdefault(k, v)
        out.append(e)
    return {"entries": out, "files": len(files), "skipped": skipped, "unknown": unknown}
