"""Stand-in for HippOS's emulatorlauncher_xenia: writes Canary's config like HippOS does."""
import os
from pathlib import Path

XENIA_CONFIG_NAME = "xenia-canary.config.toml"
WINE_NO_INSTALLER_PROMPTS = "mscoree=d;mshtml=d"
_CUR = Path(os.environ["XM_USERDATA"]) / "emulators" / "xenia-canary" / "current"


def _write_xenia_config(ctx):
    """Like HippOS: per-game options from hippos.conf (here just xenia_vsync)."""
    _CUR.mkdir(parents=True, exist_ok=True)
    vsync = "true"
    conf = Path(os.environ["XM_USERDATA"]) / "system" / "hippos.conf"
    if conf.is_file():
        for ln in conf.read_text().splitlines():
            if ln.startswith(f'xbox360["{Path(ctx.rom).name}"].xenia_vsync='):
                vsync = "true" if ln.split("=", 1)[1].lower() == "true" else "false"
    (_CUR / XENIA_CONFIG_NAME).write_text(
        f'[GPU]\ngpu = "vulkan"\nvsync = {vsync}\n[Content]\nlicense_mask = 1\n'
        f'[Storage]\nstorage_root = "{_CUR}"\n')
    return _CUR, _CUR, _CUR
