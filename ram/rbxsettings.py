"""Roblox-Client-Einstellungen vor dem Start setzen: FPS-Limit, Grafikqualitaet, Vollbild, Lautstaerke."""
import glob, json, os

from . import flags, gfxjournal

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
        gfxjournal.remember_json(path, ["DFIntTaskSchedulerTargetFps"])  # Originalwert merken, bevor er geändert wird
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


def apply_graphics(quality: int, fullscreen: bool, volume: int, mouse: float = 0) -> bool:
    """quality 0 = Auto, 1-10. volume 0-100. Gibt False zurueck, wenn die Datei fehlt. Die Originalwerte merkt sich gfxjournal."""
    files = glob.glob(os.path.join(roblox_dir(), "GlobalBasicSettings_*.xml"))
    if not files:
        return False
    changes = [("token", "SavedQualityLevel", int(quality)), ("int", "GraphicsQualityLevel", int(quality)),
               ("bool", "Fullscreen", "true" if fullscreen else "false"),
               ("float", "MasterVolume", round(volume / 100, 2))]
    if mouse and mouse > 0:
        changes.append(("float", "MouseSensitivity", round(float(mouse), 3)))
    for path in files:
        gfxjournal.remember_xml(path, [(tag, name) for tag, name, _value in changes])
        with open(path, encoding="utf-8") as f:
            txt = f.read()
        for tag, name, value in changes:
            txt = gfxjournal.set_xml_value(txt, tag, name, value)
        with open(path, "w", encoding="utf-8") as f:
            f.write(txt)
    return True


def migrate_legacy(managed) -> int:
    """Einmal nach dem Update: entfernt Werte, die frühere Versionen ohne Zurücksetzen geschrieben haben.
    Ihr Ausgangswert ist unbekannt; danach fehlen sie, wie bei einer frischen Roblox-Installation."""
    return flags.drop_keys(roblox_dir(), list(managed or []) + [gfxjournal.FPS_KEY])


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
