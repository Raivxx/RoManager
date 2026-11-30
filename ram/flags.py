"""Grafik-/Leistungs-Flags fuer den Roblox-Client (ClientAppSettings.json), Presets und Anwenden.

Wichtig: Roblox ignoriert Flags, die nicht auf seiner Erlaubnisliste stehen, und aendert diese Liste von Zeit zu Zeit.
Ein Eintrag hier ist ein Versuch - ob er wirkt, haengt von der aktuellen Roblox-Version ab."""
import glob, json, os

from . import gfxjournal

# type: bool | int | choice. build(value) -> {Flagname: Wert}.
# choice: choices = [(Anzeigename, Wert)], int: range = (min, max)
CATALOG = [
    dict(id="fps", group="Leistung", label="FPS-Limit", desc="Ziel-FPS (über 240 wird die 240-Grenze aufgehoben)", type="int",
         range=(10, 1000), default=144,
         build=lambda v: {"DFIntTaskSchedulerTargetFps": int(v), **({"FFlagTaskSchedulerLimitTargetFpsTo2402": False} if int(v) > 240 else {})}),
    dict(id="fps_counter", group="Leistung", label="FPS-Anzeige im Spiel", desc="Blendet den Debug-FPS-Zähler ein", type="bool",
         default=True, build=lambda v: {"FFlagDebugDisplayFPS": True}),
    dict(id="postfx", group="Leistung", label="Nachbearbeitung aus", desc="Schaltet Post-Processing-Effekte ab (mehr FPS)", type="bool",
         default=True, build=lambda v: {"FFlagDisablePostFx": True}),
    dict(id="gui_blur", group="Leistung", label="GUI-Unschärfe aus", desc="Entfernt den Weichzeichner hinter Menüs", type="bool",
         default=True, build=lambda v: {"FIntRobloxGuiBlurIntensity": 0}),
    dict(id="lod", group="Leistung", label="Niedrige Mesh-Details", desc="Wechselt früher auf grobe Modelle", type="bool",
         default=True, build=lambda v: {k: 0 for k in ("DFIntCSGLevelOfDetailSwitchingDistance", "DFIntCSGLevelOfDetailSwitchingDistanceL12",
                                                    "DFIntCSGLevelOfDetailSwitchingDistanceL23", "DFIntCSGLevelOfDetailSwitchingDistanceL34")}),
    dict(id="quality", group="Grafik", label="Qualitätsstufe erzwingen", desc="1 = niedrigste, 21 = höchste Stufe", type="int",
         range=(1, 21), default=5, build=lambda v: {"DFIntDebugFRMQualityLevelOverride": int(v)}),
    dict(id="shadows", group="Grafik", label="Schatten aus", desc="Schattenintensität auf 0", type="bool",
         default=True, build=lambda v: {"FIntRenderShadowIntensity": 0}),
    dict(id="grass", group="Grafik", label="Gras entfernen", desc="Setzt die Gras-Sichtweite auf 0", type="bool",
         default=True, build=lambda v: {"FIntFRMMinGrassDistance": 0, "FIntFRMMaxGrassDistance": 0}),
    dict(id="msaa", group="Grafik", label="Kantenglättung (MSAA)", desc="Mehr Samples = glattere Kanten, weniger FPS", type="choice",
         choices=[("Aus (1x)", 1), ("2x", 2), ("4x", 4), ("8x", 8)], default=4, build=lambda v: {"FIntDebugForceMSAASamples": int(v)}),
    dict(id="lighting", group="Grafik", label="Beleuchtungs-Technik", desc="Voxel = schnell, Future = schönste Beleuchtung", type="choice",
         choices=[("Voxel (schnell)", "voxel"), ("Future – Stufe 2", "f2"), ("Future – Stufe 3", "f3")], default="f3",
         build=lambda v: {"voxel": {"DFFlagDebugRenderForceTechnologyVoxel": True},
                          "f2": {"FFlagDebugForceFutureIsBrightPhase2": True},
                          "f3": {"FFlagDebugForceFutureIsBrightPhase3": True}}[v]),
    dict(id="sky_gray", group="Grafik", label="Grauer Himmel", desc="Ersetzt den Himmel durch Grau (weniger Ablenkung)", type="bool",
         default=True, build=lambda v: {"FFlagDebugSkyGray": True}),
    dict(id="texture", group="Texturen", label="Texturqualität erzwingen", desc="0 = niedrigste, 3 = höchste", type="choice",
         choices=[("Niedrigste", 0), ("Niedrig", 1), ("Mittel", 2), ("Hoch", 3)], default=2,
         build=lambda v: {"DFFlagTextureQualityOverrideEnabled": True, "DFIntTextureQualityOverride": int(v)}),
    dict(id="mips", group="Texturen", label="Mip-Stufen überspringen", desc="Höher = unschärfere, aber leichtere Texturen (0–8)", type="int",
         range=(0, 8), default=1, build=lambda v: {"FIntDebugTextureManagerSkipMips": int(v)}),
    dict(id="api", group="System", label="Grafik-API", desc="Renderer des Clients", type="choice",
         choices=[("Direct3D 11", "d3d11"), ("Vulkan", "vulkan"), ("OpenGL", "opengl")], default="d3d11",
         build=lambda v: {"d3d11": {"FFlagDebugGraphicsPreferD3D11": True}, "vulkan": {"FFlagDebugGraphicsPreferVulkan": True},
                          "opengl": {"FFlagDebugGraphicsPreferOpenGL": True}}[v]),
    dict(id="altenter", group="System", label="Alt+Enter-Vollbild reparieren", desc="Verhindert Probleme beim Umschalten", type="bool",
         default=True, build=lambda v: {"FFlagHandleAltEnterFullscreenManually": False}),
]
BY_ID = {e["id"]: e for e in CATALOG}
GROUPS = list(dict.fromkeys(e["group"] for e in CATALOG))

# Presets: id -> Wert (nur enthaltene Eintraege sind aktiv)
PRESETS = {
    "Leistung": {"fps": 240, "postfx": True, "gui_blur": True, "lod": True, "shadows": True, "grass": True, "msaa": 1,
                 "texture": 1, "mips": 1, "lighting": "voxel"},
    "Ausgewogen": {"fps": 144, "gui_blur": True, "msaa": 2, "texture": 2, "lighting": "voxel"},
    "Qualität": {"fps": 144, "msaa": 8, "texture": 3, "lighting": "f3", "mips": 0},
    "Minimal (sehr schwache PCs)": {"fps": 60, "postfx": True, "gui_blur": True, "lod": True, "shadows": True, "grass": True,
                                    "msaa": 1, "texture": 0, "mips": 3, "lighting": "voxel", "quality": 1, "sky_gray": True},
    "Alles aus (Standard)": {},
}


def compute(active: dict, custom: dict | None = None) -> dict:
    """active: {Eintrags-ID: Wert}; custom: eigene Flags (ueberschreiben). Ergibt {Flagname: Wert}."""
    out = {}
    for eid, val in (active or {}).items():
        e = BY_ID.get(eid)
        if e is None:
            continue
        try:
            out.update(e["build"](val))
        except (KeyError, TypeError, ValueError):
            continue
    out.update(custom or {})
    return out


def parse_custom(text: str) -> dict:
    """JSON-Objekt {"Flag": Wert}. Wirft ValueError bei ungueltiger Eingabe."""
    text = (text or "").strip()
    if not text:
        return {}
    data = json.loads(text)
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, (bool, int, float, str)) for k, v in data.items()):
        raise ValueError("Erwartet ein JSON-Objekt wie {\"FlagName\": Wert}")
    return data


def settings_files(roblox_dir: str) -> list:
    return glob.glob(os.path.join(roblox_dir, "Versions", "*", "RobloxPlayerBeta.exe"))


def apply(flags: dict, managed_prev, roblox_dir: str) -> tuple:
    """Schreibt die Flags in alle Player-Versionen. Frueher gesetzte (managed_prev), jetzt nicht mehr gewollte Flags werden
    entfernt; fremde Flags bleiben unangetastet. Vorher merkt sich gfxjournal die Originalwerte, damit sie wieder
    zurueckgesetzt werden koennen. Gibt (Anzahl Versionen, neue managed-Liste) zurueck."""
    n = 0
    keys = sorted(set(flags) | set(managed_prev or []))
    for exe in settings_files(roblox_dir):
        folder = os.path.join(os.path.dirname(exe), "ClientSettings")
        path = os.path.join(folder, "ClientAppSettings.json")
        gfxjournal.remember_json(path, keys)
        data = {}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {}
        for k in managed_prev or []:
            if k not in flags:
                data.pop(k, None)
        data.update(flags)
        os.makedirs(folder, exist_ok=True)
        if data:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        elif os.path.exists(path):
            os.remove(path)
        n += 1
    return n, sorted(flags)


def drop_keys(roblox_dir: str, keys) -> int:
    """Entfernt Eintraege, ohne sie zu merken. Nur fuer die einmalige Umstellung: Werte, die fruehere Versionen
    geschrieben und nie zurueckgesetzt haben. Ihr Ausgangswert ist nicht bekannt. Gibt die Anzahl geaenderter Dateien zurueck."""
    changed = 0
    wanted = list(dict.fromkeys(keys))  # jeder Name nur einmal: stand er zweimal in der Liste, wäre er beim zweiten Mal schon weg
    for exe in settings_files(roblox_dir):
        path = os.path.join(os.path.dirname(exe), "ClientSettings", "ClientAppSettings.json")
        data = gfxjournal.read_json(path)
        if not data:
            continue  # fehlt oder ist kaputt: nichts anfassen
        hit = [k for k in wanted if k in data]
        if not hit:
            continue
        for k in hit:
            data.pop(k, None)
        try:
            if data:
                gfxjournal.write_json(path, data)
            else:
                os.remove(path)
        except OSError:
            continue
        changed += 1
    return changed
