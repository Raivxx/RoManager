"""Roblox-Client-Einstellungen vor dem Start setzen: FPS-Limit, Grafikqualitaet, Vollbild, Lautstaerke."""
import glob, json, os, re

from . import flags

QUALITY_LABELS = ["Auto"] + [str(i) for i in range(1, 11)]


def roblox_dir() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox")


def apply_fps(fps: int) -> int:
    """fps: 0 = unbegrenzt. Schreibt ClientAppSettings.json in alle Player-Versionen. Gibt Anzahl zurueck."""
    value = 9999 if fps <= 0 else int(fps)
    n = 0
    for exe in glob.glob(os.path.join(roblox_dir(), "Versions", "*", "RobloxPlayerBeta.exe")):
        folder = os.path.join(os.path.dirname(exe), "ClientSettings")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "ClientAppSettings.json")
        data = {}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {}
        data["DFIntTaskSchedulerTargetFps"] = value
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        n += 1
    return n


def _set_xml(text: str, tag: str, name: str, value) -> str:
    pat = re.compile(rf'(<{tag} name="{name}">)[^<]*(</{tag}>)')
    return pat.sub(lambda m: f"{m.group(1)}{value}{m.group(2)}", text)


def apply_graphics(quality: int, fullscreen: bool, volume: int, mouse: float = 0) -> bool:
    """quality 0 = Auto, 1-10. volume 0-100. Gibt False zurueck, wenn die Datei fehlt."""
    files = glob.glob(os.path.join(roblox_dir(), "GlobalBasicSettings_*.xml"))
    if not files:
        return False
    for path in files:
        with open(path, encoding="utf-8") as f:
            txt = f.read()
        txt = _set_xml(txt, "token", "SavedQualityLevel", int(quality))
        txt = _set_xml(txt, "int", "GraphicsQualityLevel", int(quality))
        txt = _set_xml(txt, "bool", "Fullscreen", "true" if fullscreen else "false")
        txt = _set_xml(txt, "float", "MasterVolume", round(volume / 100, 2))
        if mouse and mouse > 0:
            txt = _set_xml(txt, "float", "MouseSensitivity", round(float(mouse), 3))
        with open(path, "w", encoding="utf-8") as f:
            f.write(txt)
    return True


def gfx_active(settings: dict, account: dict | None = None):
    """Welche Grafik-Eintraege gelten fuer diesen Start? (aktiv-dict, aktiv-bool)"""
    gfx = settings.get("gfx") or {}
    name = (account or {}).get("gfx_preset")
    if name:
        if name in flags.PRESETS:
            return dict(flags.PRESETS[name]), True
        if name in gfx.get("user_presets", {}):
            return dict(gfx["user_presets"][name]), True
    return dict(gfx.get("active", {})), bool(gfx.get("enabled"))


def apply_for(settings: dict, account: dict | None = None) -> list:
    """Wendet die Einstellungen vor dem Start eines Accounts an. Gibt Hinweistexte zurueck."""
    notes = []
    gfx = settings.setdefault("gfx", {})
    active, use_gfx = gfx_active(settings, account)
    if use_gfx:
        n, managed = flags.apply(flags.compute(active, gfx.get("custom")), gfx.get("managed"), roblox_dir())
        gfx["managed"] = managed
        if n == 0:
            notes.append("Grafik-Flags: Roblox-Player-Ordner nicht gefunden (Roblox einmal starten).")
    acc_fps = (account or {}).get("fps")
    if acc_fps is not None:
        fps = acc_fps
    elif settings.get("apply_settings") and not (use_gfx and "fps" in active):
        fps = settings.get("fps_cap", 0)
    else:
        fps = None
    if fps is not None and apply_fps(int(fps)) == 0:
        notes.append("FPS-Limit: Roblox-Player-Ordner nicht gefunden (Roblox einmal starten).")
    if settings.get("apply_settings"):
        if not apply_graphics(settings.get("graphics_quality", 0), settings.get("fullscreen", False),
                              settings.get("volume", 100), settings.get("mouse_sensitivity", 0)):
            notes.append("Grafik: GlobalBasicSettings fehlt (Roblox einmal normal starten).")
    return notes
