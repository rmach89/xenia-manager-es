"""Settings shared with EmulationStation's per-game Advanced options.

For settings that EmulationStation also offers, Xenia Manager reads and
writes EmulationStation's own keys in batocera.conf / hippos.conf
(xbox360["<rom>"].xenia_vsync=True, or xbox360.xenia_vsync=True for all
games) instead of keeping a copy. Both places then show the same value and
the system's launcher applies it.

A Xenia build without a matching EmulationStation option still gets the
setting from Xenia Manager's profile, applied by the launch hook as before.
Keys and value formats come from the launchers themselves (Batocera:
batocera-launch emulators/xenia.py, xenia_edge.py; HippOS:
emulatorlauncher_xenia.py, emulatorlauncher_extras.py) and from the option
lists EmulationStation shows (*.emulator.yml), which store choices as text
(booleans as True/False).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from . import platform as P

CANARY, XENIA, EDGE, NETPLAY = "xenia-canary", "xenia", "xenia-edge", "xenia-netplay"
GLOBAL_SCOPE = None   # rom name None = every game (xbox360.<key>)


def _bool_enc(v: Any) -> str:
    return "True" if v else "False"


def _bool_dec(s: str) -> bool:
    return s.strip().lower() in ("1", "true", "on", "enabled", "yes")


def _int_dec(s: str) -> int:
    return int(float(s))


def _api_enc(v: Any) -> str:
    return {"vulkan": "Vulkan", "d3d12": "D3D12"}.get(str(v).lower(), str(v))


def _api_dec(s: str) -> str:
    return s.strip().lower()


@dataclass(frozen=True)
class Link:
    es_key: str
    builds: frozenset            # builds whose launcher reads this key
    enc: Callable[[Any], str] = str
    dec: Callable[[str], Any] = str
    xm_applies: bool = False     # no host launcher reads it: Xenia Manager applies it at launch


def _l(key: str, builds: set[str], kind: str = "str", xm_applies: bool = False) -> Link:
    enc, dec = {"bool": (_bool_enc, _bool_dec), "int": (str, _int_dec), "api": (_api_enc, _api_dec),
                "float": (lambda v: str(float(v)), lambda s: float(s)),
                "bool01": (lambda v: "1" if v else "0", _bool_dec),
                "str": (str, lambda s: s.strip())}[kind]
    return Link(key, frozenset(builds), enc, dec, xm_applies)


# Netplay's own options, added to EmulationStation's Advanced options by esmenu.py
_NETPLAY_OWN = {
    "Live.network_mode": [_l("xenia_netplay_network_mode", {"xenia-netplay"}, "int", xm_applies=True)],
    "Live.upnp": [_l("xenia_netplay_upnp", {"xenia-netplay"}, "bool01", xm_applies=True)],
}


# Batocera: Netplay's plugin builds on Batocera's Xenia Edge setup, so it reads Edge's keys.
_BC = {CANARY, XENIA}
_BE = {EDGE, NETPLAY}
BATOCERA: dict[str, list[Link]] = {
    "GPU.gpu": [_l("xenia_api", _BC, "api")],
    "Display.internal_display_resolution": [_l("xenia_resolution", _BC, "int"),
                                            _l("xenia_edge_resolution", _BE, "int")],
    "GPU.vsync": [_l("xenia_vsync", _BC, "bool"), _l("xenia_edge_vsync", _BE, "bool")],
    "GPU.framerate_limit": [_l("xenia_vsync_fps", _BC, "int"), _l("xenia_edge_vsync_fps", _BE, "int")],
    "Content.license_mask": [_l("xenia_license", _BC, "int"), _l("xenia_edge_license", _BE, "int")],
    "GPU.draw_resolution_scale_x+GPU.draw_resolution_scale_y": [_l("xenia_edge_resolution_scale", _BE, "int")],
    "GPU.render_target_path_d3d12": [_l("xenia_target_path", _BC)],
    "GPU.clear_memory_page_state": [_l("xenia_page_state", _BC, "bool")],
    "D3D12.d3d12_readback_resolve": [_l("xenia_readback_resolve", {XENIA}, "bool")],
    "Display.postprocess_scaling_and_sharpening": [_l("xenia_postprocess_scaling_and_sharpening", _BC),
                                                   _l("xenia_edge_postprocess_scaling_and_sharpening", _BE)],
    "Display.postprocess_antialiasing": [_l("xenia_postprocess_antialiasing", _BC),
                                         _l("xenia_edge_postprocess_antialiasing", _BE)],
    "Storage.mount_cache": [_l("xenia_cache", _BC, "bool")],
    "UI.show_achievement_notification": [_l("xenia_achievement", _BC, "bool"),
                                         _l("xenia_edge_achievement", _BE, "bool")],
    "XConfig.user_language": [_l("xenia_language", {XENIA}, "int"), _l("xenia_edge_language", _BE, "int")],
    "HID.vibration": [_l("xenia_edge_vibration", _BE, "bool")],
    "GPU.occlusion_query": [_l("xenia_edge_occlusion_query", _BE)],
    "HID.left_stick_deadzone_percentage": [_l("xenia_edge_deadzone_left", _BE, "float")],
    "HID.right_stick_deadzone_percentage": [_l("xenia_edge_deadzone_right", _BE, "float")],
    **_NETPLAY_OWN,
}

# HippOS: Edge's launcher reads the Canary keys for VSync, frame rate and API;
# Netplay's launcher builds on HippOS's Canary config writer.
_HC = {CANARY, NETPLAY}
HIPPOS: dict[str, list[Link]] = {
    "GPU.gpu": [_l("xenia_api", _HC | {EDGE}, "api")],
    "Display.internal_display_resolution": [_l("xenia_resolution", _HC, "int")],
    "GPU.vsync": [_l("xenia_vsync", _HC | {EDGE}, "bool")],
    "GPU.framerate_limit": [_l("xenia_vsync_fps", _HC | {EDGE}, "int")],
    "Content.license_mask": [_l("xenia_license", _HC, "int")],
    "GPU.render_target_path_d3d12": [_l("xenia_target_path", _HC)],
    "GPU.clear_memory_page_state": [_l("xenia_page_state", _HC, "bool")],
    "D3D12.d3d12_readback_resolve": [_l("xenia_readback_resolve", _HC, "bool")],
    "Display.postprocess_scaling_and_sharpening": [_l("xenia_postprocess_scaling_and_sharpening", _HC)],
    "Display.postprocess_antialiasing": [_l("xenia_postprocess_antialiasing", _HC)],
    "Storage.mount_cache": [_l("xenia_cache", _HC, "bool")],
    "UI.show_achievement_notification": [_l("xenia_achievement", _HC, "bool")],
    "XConfig.user_language": [_l("xenia_language", _HC, "int")],
    **_NETPLAY_OWN,
}

# Settings that make no sense for a build (it ignores or forces them): never applied there.
NOT_APPLICABLE: dict[str, set[str]] = {
    "GPU.gpu": {EDGE},                         # Edge is Vulkan only
    "GPU.render_target_path_d3d12": {EDGE},
    "D3D12.d3d12_readback_resolve": {EDGE},
    "Live.network_mode": {CANARY, EDGE, XENIA},   # Netplay only
    "Live.upnp": {CANARY, EDGE, XENIA},
}


def _table() -> dict[str, list[Link]]:
    return {"batocera": BATOCERA, "hippos": HIPPOS}.get(P.detect_os(), {})


def host_builds() -> set[str]:
    builds = {v.key for v in P.variants() if v.key != NETPLAY}
    return builds | {NETPLAY}


def links(dotted: str) -> list[Link]:
    return _table().get(dotted, [])


def is_shared(dotted: str) -> bool:
    """True when EmulationStation has an option for this setting on this OS
    (and its settings file is there to hold it)."""
    return bool(links(dotted)) and _conf() is not None


# EmulationStation keys only Batocera 44's launcher reads; on 42 to 43.1
# Xenia Manager applies the setting itself at launch.
BATOCERA_44_ONLY = {"xenia_postprocess_antialiasing", "xenia_postprocess_scaling_and_sharpening"}


def _launcher_reads(ln: Link) -> bool:
    if ln.xm_applies:
        return False
    if ln.es_key in BATOCERA_44_ONLY and P.detect_os() == "batocera" and not P.batocera_launch():
        return False
    return True


def handled_by_es(dotted: str, build: Optional[str]) -> bool:
    """True when the launcher for `build` already applies this setting from
    EmulationStation's key (or the setting doesn't apply to that build), so
    the launch hook must not override it."""
    if build in NOT_APPLICABLE.get(dotted, set()):
        return True
    if build is None or _conf() is None:
        return False
    return any(build in ln.builds and _launcher_reads(ln) for ln in links(dotted))


def xm_applied(rom_name: Optional[str], build: Optional[str], profile: dict[str, Any]) -> dict[str, Any]:
    """Options EmulationStation holds that no launcher reads for `build`
    (Netplay's own): Xenia Manager applies them. This game's EmulationStation
    value, else Xenia Manager's for the game, else EmulationStation's for all."""
    out: dict[str, Any] = {}
    for dotted, lns in _table().items():
        if not any(ln.xm_applies and build in ln.builds for ln in lns):
            continue
        v = read(dotted, rom_name, build) if rom_name else None
        if v is None:
            v = profile.get(dotted)
        if v is None:
            v = read(dotted, None, build)
        if v is not None:
            out[dotted] = v
    return out


def needs_profile_copy(dotted: str) -> bool:
    """A build on this system has no EmulationStation option for the setting,
    so Xenia Manager must keep its own copy for that build."""
    if not is_shared(dotted):
        return True
    covered = set().union(*(ln.builds for ln in links(dotted))) | NOT_APPLICABLE.get(dotted, set())
    return bool(host_builds() - covered)


# ---- reading / writing the conf file ---------------------------------------------

def _prefix(rom_name: Optional[str]) -> str:
    from .profiles import game_conf_name
    return "xbox360." if rom_name is None else f'xbox360["{game_conf_name(rom_name)}"].'


def _conf() -> Optional[Path]:
    from .profiles import _conf_file
    return _conf_file()


def _read_lines() -> list[str]:
    conf = _conf()
    if conf is None or not conf.is_file():
        return []
    return conf.read_text(encoding="utf-8", errors="replace").splitlines()


def _raw(lines: list[str], key: str) -> Optional[str]:
    for ln in lines:
        if ln.startswith(key + "="):
            val = ln[len(key) + 1:]        # game names may contain '='; split after the full key
            return val if val.strip() not in ("", "auto") else None
    return None


def read(dotted: str, rom_name: Optional[str], build: Optional[str] = None) -> Any:
    """Value EmulationStation holds for this game (or for all games), or None.
    Prefers the key read by `build`; otherwise the first key that has a value."""
    lines = _read_lines()
    ordered = sorted(links(dotted), key=lambda ln: build not in ln.builds)
    for ln in ordered:
        raw = _raw(lines, _prefix(rom_name) + ln.es_key)
        if raw is not None:
            try:
                return ln.dec(raw)
            except ValueError:
                return None
    return None


def write(dotted: str, rom_name: Optional[str], value: Any, _siblings: bool = True) -> bool:
    """Set (or with None, clear) every EmulationStation key for this setting.
    Lines are replaced in place, like EmulationStation does, so its own
    saves keep working. For a game on several discs, every disc gets it."""
    if _siblings and rom_name:
        from . import discs
        for other in discs.siblings(rom_name):
            write(dotted, other, value, _siblings=False)
    conf = _conf()
    if conf is None or not links(dotted):
        return False
    lines = _read_lines()
    pre = _prefix(rom_name)
    for ln in links(dotted):
        key = pre + ln.es_key
        new = None if value is None else f"{key}={ln.enc(value)}"
        idx = next((i for i, x in enumerate(lines) if x.startswith(key + "=")), None)
        if idx is None:
            if new:
                lines.append(new)
        elif new:
            lines[idx] = new
        else:
            del lines[idx]
    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return True


def all_for(rom_name: Optional[str], build: Optional[str] = None) -> dict[str, Any]:
    """Every shared setting EmulationStation holds for this scope."""
    out = {}
    for dotted in _table():
        v = read(dotted, rom_name, build)
        if v is not None:
            out[dotted] = v
    return out


def game_build(rom_name: Optional[str]) -> Optional[str]:
    """The Xenia build a game will start with (per-game choice, system choice,
    then the OS default)."""
    from . import profiles
    emu = (profiles.get_game_emulator(rom_name) if rom_name else None) or profiles.get_system_emulator()
    return emu or {"hippos": EDGE, "batocera": CANARY}.get(P.detect_os())
