"""ExoPanda-Cookies exportieren (NUR auf deinem eigenen PC, als dein eigener Windows-Benutzer).

ExoPanda verschluesselt jede .cookie-Datei mit Windows-DPAPI PLUS einer festen Zusatz-Zeichenkette (Entropie),
die nur ExoPanda kennt. Ohne diese Entropie kann niemand - auch dieser Manager nicht - die Dateien oeffnen.

Dieses Skript probiert gaengige Entropie-Varianten durch. Klappt eine, schreibt es eine Klartext-Datei
'exported_cookies.txt' (Format: UserID:Cookie), die du im Manager ueber 'Importieren' einlesen kannst.
Klappt keine, brauchst du den Entropie-Wert von ExoPanda (Entwickler/Discord) oder nutzt den Browser-Login.

Aufruf (im ExoPanda-Ordner, Python 3 noetig):  python exopanda_export.py
"""
import glob, os, re, sys

APPDATA_LOCAL = os.environ.get("LOCALAPPDATA", "")
DEFAULT_DIR = os.path.join(APPDATA_LOCAL, "ExoPanda", "Multi", "accounts")
COOKIE_RE = re.compile(r"_\|WARNING:.*?\|_[0-9A-Fa-f]{20,}")

# Haeufige Entropie-Kandidaten (Vermutungen - ExoPanda veroeffentlicht den echten Wert nicht).
GUESSES = ["", "ExoPanda", "exopanda", "ExoPandaMulti", "ExoPanda.Multi", "Multi", "ExoPandaAccounts",
           "ExoPandaCookies", "Cookie", "Cookies", "ROBLOSECURITY", "Panda", "ExoPandaEntropy"]


def dpapi_unprotect(blob: bytes, entropy: bytes | None):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def mk(b):
        buf = ctypes.create_string_buffer(b, len(b)) if b else None
        return Blob(len(b) if b else 0, ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)) if b else None), buf

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    inp, _b1 = mk(blob)
    ent, _b2 = mk(entropy or b"")
    out = Blob()
    ok = crypt32.CryptUnprotectData(ctypes.byref(inp), None, ctypes.byref(ent) if entropy else None,
                                    None, None, 0x1, ctypes.byref(out))
    if not ok:
        raise OSError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def entropy_variants(text):
    out = [None]
    for g in text:
        if g:
            out += [g.encode("utf-8"), g.encode("utf-16-le")]
    return out


def main():
    if sys.platform != "win32":
        print("Dieses Skript laeuft nur unter Windows (DPAPI).")
        return 1
    folder = sys.argv[1] if len(sys.argv) > 1 else (DEFAULT_DIR if os.path.isdir(DEFAULT_DIR) else ".")
    files = sorted(glob.glob(os.path.join(folder, "u*.cookie")) + glob.glob(os.path.join(folder, "*.cookie")))
    files = list(dict.fromkeys(files))
    if not files:
        print(f"Keine .cookie-Dateien in: {folder}")
        print("Tipp: python exopanda_export.py \"C:\\\\Users\\\\DEINNAME\\\\AppData\\\\Local\\\\ExoPanda\\\\Multi\\\\accounts\"")
        return 1

    # Entropie EINMAL anhand der ersten Datei bestimmen
    with open(files[0], "rb") as f:
        sample = f.read()
    extra = os.environ.get("EXO_ENTROPY")
    tries = entropy_variants(([extra] if extra else []) + GUESSES)
    working = None
    for ent in tries:
        try:
            data = dpapi_unprotect(sample, ent)
        except OSError:
            continue
        if COOKIE_RE.search(data.decode("utf-8", "ignore")):
            working = ent
            break
    if working is None:
        print("Konnte die ExoPanda-Entropie nicht erraten.")
        print("Setze sie selbst, falls bekannt:  set EXO_ENTROPY=DeinWert   und starte erneut.")
        print("Oder nutze im Manager den Browser-Login.")
        return 2

    out_path = os.path.join(folder, "exported_cookies.txt")
    n = 0
    with open(out_path, "w", encoding="utf-8") as out:
        for path in files:
            try:
                with open(path, "rb") as f:
                    data = dpapi_unprotect(f.read(), working)
            except OSError:
                continue
            m = COOKIE_RE.search(data.decode("utf-8", "ignore"))
            if not m:
                continue
            uid = re.search(r"u?(\d{5,})", os.path.basename(path))
            out.write((uid.group(1) + ":" if uid else "") + m.group(0) + "\n")
            n += 1
    print(f"Fertig: {n} Cookie(s) nach {out_path} geschrieben.")
    print("Jetzt im Manager: Accounts -> Importieren -> Dateien waehlen -> exported_cookies.txt")
    print("ACHTUNG: exported_cookies.txt ist UNVERSCHLUESSELT. Nach dem Import loeschen!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
