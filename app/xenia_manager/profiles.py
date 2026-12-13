"""Per-game profiles.

A profile is a small JSON file holding Xenia config overrides, chosen patches
and (on Batocera) which Xenia build the game should use. The global profile
(`_global`) applies to every game; a game's own profile wins over it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Any, Optional

from . import platform as P

GLOBAL = "_global"


@dataclass
class Setting:
    key: str                  # dotted TOML key; "+"-joined for linked keys
    label: str
    kind: str                 # bool | choice
    choices: list[tuple[str, Any]] = field(default_factory=list)
    help: str = ""

    @property
    def keys(self) -> list[str]:
        return self.key.split("+")


def _c(*pairs: tuple[str, Any]) -> list[tuple[str, Any]]:
    return list(pairs)


RESOLUTIONS = ["640x480", "640x576", "720x480", "720x576", "800x600", "848x480", "1024x768",
               "1152x864", "1280x720", "1280x768", "1280x960", "1280x1024", "1360x768",
               "1440x900", "1680x1050", "1920x540", "1920x1080"]

CATALOG: list[Setting] = [
    Setting("GPU.gpu", "Graphics API", "choice", _c(("Vulkan", "vulkan"), ("D3D12", "d3d12")),
            "Xenia Edge is Vulkan only."),
    Setting("GPU.draw_resolution_scale_x+GPU.draw_resolution_scale_y", "Resolution scale", "choice",
            _c(("1x (native)", 1), ("2x", 2), ("3x", 3)), "Upscales the game. Needs a strong GPU."),
    Setting("Display.internal_display_resolution", "Internal display resolution", "choice",
            [(r, i) for i, r in enumerate(RESOLUTIONS)]),
    Setting("GPU.vsync", "VSync", "bool"),
    Setting("GPU.framerate_limit", "Frame rate limit", "choice",
            _c(("Off", 0), ("30", 30), ("50", 50), ("60", 60), ("120", 120), ("144", 144), ("165", 165))),
    Setting("Content.license_mask", "Xbox Live Arcade license", "choice",
            _c(("Full game", 1), ("All licenses", -1), ("Trial only", 0)),
            "This game only; the main screen's Xbox Live Arcade games sets every arcade game. "
            "Full game unlocks most; try All licenses if one still says Trial."),
    Setting("GPU.render_target_path_d3d12", "Render target path (D3D12)", "choice",
            _c(("Any", "any"), ("RTV", "rtv"), ("ROV", "rov"))),
    Setting("GPU.render_target_path_vulkan", "Render target path (Vulkan)", "choice",
            _c(("Any", "any"), ("FBO", "fbo"), ("FSI", "fsi"))),
    Setting("GPU.clear_memory_page_state", "Clear memory page state", "bool",
            help="Fixes missing models in some Team Ninja games."),
    Setting("GPU.gpu_allow_invalid_fetch_constants", "Allow invalid fetch constants", "bool",
            help="Gets some games past fetch-constant errors."),
    Setting("D3D12.d3d12_readback_resolve", "Readback resolve (D3D12)", "bool",
            help="Fixes some effects; costs performance."),
    Setting("Display.postprocess_scaling_and_sharpening", "Scaling / sharpening", "choice",
            _c(("Bilinear", "bilinear"), ("AMD CAS", "cas"), ("AMD FSR", "fsr"))),
    Setting("Display.postprocess_antialiasing", "Post-process anti-aliasing", "choice",
            _c(("None", "none"), ("FXAA", "fxaa"), ("FXAA extreme", "fxaa_extreme"))),
    Setting("APU.apu", "Audio backend", "choice",
            _c(("Any", "any"), ("SDL", "sdl"), ("XAudio2", "xaudio2"), ("None", "nop"))),
    Setting("APU.use_new_decoder", "New audio decoder", "bool", help="Can fix crackling or missing audio."),
    Setting("APU.use_dedicated_xma_thread", "Dedicated XMA thread", "bool",
            help="Xenia Netplay ignores Off and uses its own default: its Linux build won't start with it off."),
    Setting("Memory.protect_zero", "Protect zero page", "bool"),
    Setting("Storage.mount_cache", "Mount cache", "bool"),
    Setting("Storage.mount_scratch", "Mount scratch", "bool"),
    Setting("HID.vibration", "Controller vibration", "bool"),
    Setting("UI.show_achievement_notification", "Achievement pop-ups", "bool"),
    # ---- online play (Xenia Netplay) -------------------------------------------------
    Setting("Live.network_mode", "Netplay network mode", "choice",
            _c(("Xbox Live (online)", 2), ("System link (LAN)", 1), ("Offline", 0)),
            "Xenia Netplay only. Online play needs an Xbox Live-enabled gamer profile."),
    Setting("Live.upnp", "Automatic port forwarding (UPnP)", "bool",
            help="Xenia Netplay only. Opens the ports online play needs on your router, if it allows it."),
    # ---- controller ------------------------------------------------------------------
    Setting("HID.left_stick_deadzone_percentage", "Left stick deadzone", "choice",
            [(f"{p}%", p / 100) for p in (0, 5, 10, 15, 20, 25, 30)],
            "Ignores small stick movement near the centre. Raise it if the stick drifts."),
    Setting("HID.right_stick_deadzone_percentage", "Right stick deadzone", "choice",
            [(f"{p}%", p / 100) for p in (0, 5, 10, 15, 20, 25, 30)],
            "Ignores small stick movement near the centre. Raise it if the stick drifts."),
    Setting("HID.guide_button", "Guide button", "bool",
            help="Off stops the Guide button opening Xenia's menu, if it keeps interrupting games."),
    # ---- picture -----------------------------------------------------------------------
    Setting("Display.present_letterbox", "Keep aspect ratio", "bool",
            help="On keeps the picture's shape with black bars; Off stretches it to fill the screen."),
    Setting("GPU.anisotropic_override", "Texture sharpness (anisotropic filtering)", "choice",
            _c(("Game decides", -1), ("Off", 0), ("2x", 2), ("4x", 4), ("8x", 8), ("16x", 16)),
            "Sharper textures at an angle, e.g. floors and roads. Cheap on most GPUs."),
    # ---- game fixes ----------------------------------------------------------------------
    Setting("Kernel.apply_title_update", "Use title updates", "bool",
            help="Turn off if a title update stops a game working under emulation."),
    Setting("GPU.occlusion_query", "Occlusion query", "choice",
            _c(("Fake (safest)", "fake"), ("Fast", "fast"), ("Fast-Alt", "fast-alt"),
               ("Strict (most accurate)", "strict")),
            "How lens flares, culling and auto-exposure are worked out. Fake fixes hangs in some "
            "games (e.g. Wolfenstein: The New Order)."),
    Setting("GPU.readback_resolve", "Readback resolve", "choice",
            _c(("Off", "none"), ("Fast", "fast"), ("Full (accurate, slow)", "full")),
            "Fixes missing effects in some games; costs performance. Xenia Edge only has on/off: "
            "Fast and Full both turn it on."),
    Setting("XConfig.user_language", "Console language", "choice",
            _c(("English", 1), ("Japanese", 2), ("German", 3), ("French", 4), ("Spanish", 5),
               ("Italian", 6), ("Korean", 7), ("Chinese", 8), ("Portuguese", 9), ("Polish", 11),
               ("Russian", 12), ("Swedish", 13), ("Turkish", 14), ("Norwegian", 15), ("Dutch", 16))),
]

# Keys the launch hook must never override: they would break the host OS setup.
PROTECTED = {"Storage.content_root", "Storage.storage_root", "Storage.cache_root",
             "Display.fullscreen", "HID.hid"}

LICENSE_KEY = "Content.license_mask"

# The settings screens show the catalog in these sections, in this order.
SECTIONS: list[tuple[str, list[str]]] = [
    ("Picture", ["GPU.draw_resolution_scale_x+GPU.draw_resolution_scale_y", "Display.internal_display_resolution",
                 "Display.present_letterbox", "GPU.anisotropic_override",
                 "Display.postprocess_scaling_and_sharpening", "Display.postprocess_antialiasing"]),
    ("Performance", ["GPU.gpu", "GPU.vsync", "GPU.framerate_limit"]),
    ("Audio", ["APU.apu", "APU.use_new_decoder", "APU.use_dedicated_xma_thread"]),
    ("Controller", ["HID.vibration", "HID.left_stick_deadzone_percentage",
                    "HID.right_stick_deadzone_percentage", "HID.guide_button"]),
    ("Online play (Xenia Netplay)", ["Live.network_mode", "Live.upnp"]),
    ("Game", ["Content.license_mask", "Kernel.apply_title_update", "UI.show_achievement_notification",
              "XConfig.user_language"]),
    ("Game fixes (change only if a game needs it)", [
        "GPU.occlusion_query", "GPU.readback_resolve", "D3D12.d3d12_readback_resolve",
        "GPU.render_target_path_vulkan", "GPU.render_target_path_d3d12", "GPU.clear_memory_page_state",
        "GPU.gpu_allow_invalid_fetch_constants", "Memory.protect_zero", "Storage.mount_cache",
        "Storage.mount_scratch"]),
]


def sectioned() -> list[tuple[str, list["Setting"]]]:
    """The catalog grouped for the settings screens; anything not placed
    above goes in a final "Other" section so nothing is ever hidden."""
    by_key = {s.key: s for s in CATALOG}
    out, placed = [], set()
    for title, keys in SECTIONS:
        items = [by_key[k] for k in keys if k in by_key]
        placed |= {s.key for s in items}
        if items:
            out.append((title, items))
    rest = [s for s in CATALOG if s.key not in placed]
    if rest:
        out.append(("Other", rest))
    return out
# Settings kept off "Settings for all games": the arcade licence for every
# arcade game is set on the main screen ("Xbox Live Arcade games"); a game's
# own page can still change it for that game (shared with EmulationStation).
MAIN_SCREEN_ONLY = {LICENSE_KEY}


def fold_global_license() -> None:
    """A licence set under "Settings for all games" before 1.9.1 becomes the
    main screen's arcade setting (unless that's already set)."""
    glob = load(GLOBAL)
    if LICENSE_KEY not in glob.settings:
        return
    value = glob.settings.pop(LICENSE_KEY)
    if glob.arcade_license is None and value is not None:
        glob.arcade_license = value
    save(glob)
# Shown for Xbox Live Arcade games. Xenia treats non-disc games as trials
# unless license_mask grants a license; 1 is the full-game license, -1 grants
# every license bit (needed by a few titles, can upset disc games).
ARCADE_CHOICES: list[tuple[str, Optional[int]]] = [
    ("System default", None), ("Full game", 1), ("All licenses", -1), ("Trial only", 0)]


def license_label(value: Optional[int]) -> str:
    return next((lbl for lbl, v in ARCADE_CHOICES if v == value), str(value))


EMULATOR_LABELS = {"xenia-canary": "Xenia Canary", "xenia": "Xenia", "xenia-edge": "Xenia Edge",
                   "xenia-netplay": "Xenia Netplay"}
# kept for older callers; the real list depends on the OS (emulator_choices)
EMULATOR_CHOICES = [("System default", None)] + [(lbl, key) for key, lbl in EMULATOR_LABELS.items()]


def emulator_choices() -> list[tuple[str, Optional[str]]]:
    """Xenia builds the user can pick for a game on this OS: the ones the
    system actually has, plus Netplay once it's installed."""
    out: list[tuple[str, Optional[str]]] = [(f"System default ({EMULATOR_LABELS.get(_system_default(), '?')})"
                                             if _system_default() else "System default", None)]
    for v in P.variants():
        if v.key == "xenia-netplay":
            if P.netplay_paths().marker.exists() and P.netplay_in_launcher():
                out.append((EMULATOR_LABELS[v.key], v.key))
        elif v.installed or P.detect_os() == "unknown":
            out.append((EMULATOR_LABELS.get(v.key, v.label), v.key))
    return out


def _system_default() -> Optional[str]:
    return {"hippos": "xenia-edge", "batocera": "xenia-canary"}.get(P.detect_os())


def _file(key: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", key)
    return P.PROFILES_DIR / f"{safe}.json"


@dataclass
class Profile:
    key: str
    name: str = ""
    settings: dict[str, Any] = field(default_factory=dict)        # dotted key -> value
    patches: dict[str, dict[str, bool]] = field(default_factory=dict)
    emulator: Optional[str] = None
    rom: Optional[str] = None
    arcade_license: Optional[int] = None   # global profile only: license for every arcade game
    # changed patch values: {file: {patch name: {address: TOML literal}}}
    patch_values: dict[str, dict[str, dict[str, str]]] = field(default_factory=dict)

    def to_json(self) -> dict:
        return {"key": self.key, "name": self.name, "settings": self.settings,
                "patches": self.patches, "emulator": self.emulator, "rom": self.rom,
                "arcade_license": self.arcade_license, "patch_values": self.patch_values}

    @property
    def is_empty(self) -> bool:
        return (not self.settings and not any(self.patches.values()) and not self.emulator
                and self.arcade_license is None and not any(self.patch_values.values()))


def load(key: str) -> Profile:
    try:
        data = json.loads(_file(key).read_text())
    except (OSError, ValueError):
        return Profile(key)
    return Profile(key, data.get("name", ""), data.get("settings", {}) or {},
                   data.get("patches", {}) or {}, data.get("emulator"), data.get("rom"),
                   data.get("arcade_license"), data.get("patch_values", {}) or {})


def save(profile: Profile) -> None:
    P.ensure_data_dirs()
    f = _file(profile.key)
    if profile.is_empty and profile.key != GLOBAL:
        f.unlink(missing_ok=True)
        return
    f.write_text(json.dumps(profile.to_json(), indent=2, sort_keys=True))


def delete(key: str) -> None:
    _file(key).unlink(missing_ok=True)


def all_profiles() -> list[Profile]:
    if not P.PROFILES_DIR.is_dir():
        return []
    return [load(f.stem) for f in sorted(P.PROFILES_DIR.glob("*.json"))]


def _scope(key: str, rom_name: Optional[str]) -> tuple[bool, Optional[str]]:
    """(usable, conf scope) for EmulationStation keys: all games for the
    global profile, the game's own keys when its ROM name is known."""
    if key == GLOBAL:
        return True, None
    return bool(rom_name), rom_name


def get_setting(key: str, dotted: str, rom_name: Optional[str] = None, build: Optional[str] = None) -> Any:
    """A setting's current value for a game (or all games), or None for default.
    Settings EmulationStation also offers come from EmulationStation's keys."""
    from . import essync
    ok, scope = _scope(key, rom_name)
    if ok and essync.is_shared(dotted):
        v = essync.read(dotted, scope, build)
        if v is not None:
            return v
    return load(key).settings.get(dotted)


def set_setting(key: str, dotted: str, value: Any, rom_name: Optional[str] = None,
                name: str = "", rom_path: Optional[str] = None) -> None:
    """Change a setting (None = back to default). Shared settings are written
    to EmulationStation's keys so its Advanced options show the same value;
    Xenia Manager keeps its own copy only for builds that lack the option."""
    from . import essync
    ok, scope = _scope(key, rom_name)
    shared = ok and essync.is_shared(dotted)
    if shared:
        essync.write(dotted, scope, value)
    prof = load(key)
    if not shared or essync.needs_profile_copy(dotted):
        if value is None:
            prof.settings.pop(dotted, None)
        else:
            prof.settings[dotted] = value
    else:
        prof.settings.pop(dotted, None)
    if name:
        prof.name = name
    if rom_path:
        prof.rom = rom_path
    save(prof)


def all_settings(key: str, rom_name: Optional[str] = None, build: Optional[str] = None) -> dict[str, Any]:
    """Everything set for a game or all games: Xenia Manager's own settings
    plus the shared ones EmulationStation holds."""
    from . import essync
    merged = dict(load(key).settings)
    ok, scope = _scope(key, rom_name)
    if ok:
        merged.update(essync.all_for(scope, build))
    return merged


def clear_settings(key: str, rom_name: Optional[str] = None) -> None:
    from . import essync
    ok, scope = _scope(key, rom_name)
    if ok:
        for dotted in list(essync.all_for(scope)):
            essync.write(dotted, scope, None)
    prof = load(key)
    prof.settings = {}
    save(prof)


def effective_settings(key: str, arcade: bool = False, build: Optional[str] = None,
                       rom_name: Optional[str] = None) -> dict[str, Any]:
    """What the launch hook applies on top of the launcher's own config.
    Settings the launcher already takes from EmulationStation's keys for this
    build are left to it."""
    from . import essync
    glob = load(GLOBAL)
    merged = dict(glob.settings)
    game_settings = load(key).settings if key != GLOBAL else {}
    merged.update(game_settings)
    def leave_to_launcher(k: str) -> bool:
        if not essync.handled_by_es(k, build):
            return False
        if build in essync.NOT_APPLICABLE.get(k, set()) or essync.needs_profile_copy(k):
            return True          # our copy is for other builds; this one reads EmulationStation's key
        # a value from before settings were shared (not moved, e.g. ROM unknown):
        # still applied unless EmulationStation now holds one for this game or all games
        return (essync.read(k, rom_name, build) if rom_name else None) is not None \
            or essync.read(k, None, build) is not None
    merged = {k: v for k, v in merged.items() if not leave_to_launcher(k)}
    if build:
        # options EmulationStation holds that no launcher reads (Netplay's own)
        merged.update(essync.xm_applied(rom_name, build, merged))
    if arcade and glob.arcade_license is not None:
        own = game_settings.get(LICENSE_KEY)
        if own is None and rom_name:
            own = essync.read(LICENSE_KEY, rom_name, build)
        if own is None:
            merged[LICENSE_KEY] = glob.arcade_license
    return to_build({k: v for k, v in merged.items() if k not in PROTECTED}, build)


# Settings a build names or types differently: (setting, build) -> (its key, value converter).
BUILD_KEYS: dict[tuple[str, str], tuple[str, Callable[[Any], Any]]] = {
    ("HID.guide_button", "xenia-edge"): ("UI.guide_button", lambda v: v),
    ("GPU.readback_resolve", "xenia-edge"): ("GPU.readback_resolve", lambda v: str(v) != "none"),
    # Edge reads the console language from [Console]; Canary and Netplay from
    # xconfig.settings (xconfigfile.py), and older builds from [XConfig]
    ("XConfig.user_language", "xenia-edge"): ("Console.user_language", lambda v: v),
}


LANGUAGE_KEY = "XConfig.user_language"


def console_language(key: str, rom_name: Optional[str] = None, build: Optional[str] = None) -> Optional[int]:
    """The console language for a game: its own, else the one for all games
    (from Xenia Manager or EmulationStation's options), None for default."""
    scopes = [(key, rom_name)] + ([(GLOBAL, None)] if key != GLOBAL else [])
    for k, r in scopes:
        v = get_setting(k, LANGUAGE_KEY, r, build)
        if v is not None:
            try:
                return int(v)
            except (TypeError, ValueError):
                return None
    return None


def to_build(settings: dict[str, Any], build: Optional[str]) -> dict[str, Any]:
    """Rename / convert settings for the build they're written to."""
    if not build:
        return settings
    out: dict[str, Any] = {}
    for k, v in settings.items():
        key, conv = BUILD_KEYS.get((k, build), (k, None))
        out[key] = conv(v) if conv else v
    return out


SYNC_MARKER = P.DATA_DIR / ".es-sync-v1"


def migrate_to_es() -> int:
    """One time (1.4.0): move shared settings from Xenia Manager's profiles
    into EmulationStation's keys. A value EmulationStation already has wins."""
    from . import essync
    if SYNC_MARKER.exists() or P.detect_os() not in ("batocera", "hippos"):
        return 0
    moved = 0
    for prof in all_profiles():
        rom_name = Path(prof.rom).name if prof.rom else None
        ok, scope = _scope(prof.key, rom_name)
        if not ok:
            continue
        changed = False
        for dotted in [d for d in prof.settings if essync.is_shared(d)]:
            if essync.read(dotted, scope) is None:
                essync.write(dotted, scope, prof.settings[dotted])
                moved += 1
            if not essync.needs_profile_copy(dotted):
                prof.settings.pop(dotted)
                changed = True
        if changed:
            save(prof)
    P.ensure_data_dirs()
    SYNC_MARKER.write_text("1")
    return moved


def export_profile(key: str, dest_dir: Path = P.EXPORT_DIR) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / f"profile-{key}.json"
    out.write_text(json.dumps(load(key).to_json(), indent=2, sort_keys=True))
    return out


# ---- per-game / system-wide Xenia build (batocera.conf or hippos.conf) ----------
# Both systems read the same keys:  xbox360["<rom file>"].emulator / .core
# and xbox360.emulator / .core; only the file and the core names differ.

BATOCERA_CONF = P.HOME / "batocera.conf"
HIPPOS_CONF = P.HOME / "hippos.conf"
_CORES = {
    "batocera": {"xenia-canary": "xenia-canary", "xenia": "xenia", "xenia-edge": "xenia-edge",
                 "xenia-netplay": "xenia-netplay"},
    "hippos": {"xenia-canary": "xenia_canary", "xenia-edge": "xenia_edge", "xenia-netplay": "xenia_netplay"},
}


def _conf_file() -> Optional[Path]:
    os_name = P.detect_os()
    if os_name == "batocera":
        return BATOCERA_CONF if BATOCERA_CONF.is_file() else None
    if os_name == "hippos":
        return HIPPOS_CONF          # HippOS creates it on demand; so do we
    return None


def game_conf_name(rom_name: str) -> str:
    """Name HippOS/Batocera use in xbox360["..."] keys (HippOS drops '=' and '#')."""
    return rom_name.replace("=", "").replace("#", "") if P.detect_os() == "hippos" else rom_name


def _set_keys(prefix: str, emulator: Optional[str]) -> bool:
    conf = _conf_file()
    if conf is None:
        return False
    lines = conf.read_text(encoding="utf-8", errors="replace").splitlines() if conf.is_file() else []
    kept = [ln for ln in lines if not ln.startswith((prefix + "emulator=", prefix + "core="))]
    core = _CORES.get(P.detect_os(), {}).get(emulator or "")
    if emulator and core:
        kept += [f"{prefix}emulator={emulator}", f"{prefix}core={core}"]
    if kept != lines:
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    return True


def set_game_emulator(rom_name: str, emulator: Optional[str]) -> bool:
    """Make EmulationStation start this game with the chosen Xenia build
    (every disc of it, for a game on several discs)."""
    from . import discs
    for other in discs.siblings(rom_name):
        _set_keys(f'xbox360["{game_conf_name(other)}"].', emulator)
    return _set_keys(f'xbox360["{game_conf_name(rom_name)}"].', emulator)


set_batocera_emulator = set_game_emulator   # name used before 1.2.4


def get_game_emulator(rom_name: str) -> Optional[str]:
    return _get_key(f'xbox360["{game_conf_name(rom_name)}"].emulator')


def _get_key(key: str) -> Optional[str]:
    conf = _conf_file()
    if conf is None or not conf.is_file():
        return None
    for ln in conf.read_text(encoding="utf-8", errors="replace").splitlines():
        if ln.startswith(key + "="):
            return ln[len(key) + 1:].strip() or None      # game names may contain '=' 
    return None


def get_system_emulator() -> Optional[str]:
    return _get_key("xbox360.emulator")


def set_system_emulator(emulator: Optional[str], only_if: Optional[str] = None) -> bool:
    """Default Xenia build for every Xbox 360 game (xbox360.emulator / .core)."""
    if only_if is not None and get_system_emulator() != only_if:
        return False
    return _set_keys("xbox360.", emulator)
