"""Stand-in for HippOS's emulatorlauncher_xenia: writes Canary's config like HippOS does."""
import os
from pathlib import Path

XENIA_CONFIG_NAME = "xenia-canary.config.toml"
WINE_NO_INSTALLER_PROMPTS = "mscoree=d;mshtml=d"
_CUR = Path(os.environ["XM_USERDATA"]) / "emulators" / "xenia-canary" / "current"


def _write_xenia_config(ctx):
    _CUR.mkdir(parents=True, exist_ok=True)
    (_CUR / XENIA_CONFIG_NAME).write_text(
        '[GPU]\ngpu = "vulkan"\nvsync = true\n[Content]\nlicense_mask = 1\n'
        f'[Storage]\nstorage_root = "{_CUR}"\n')
    return _CUR, _CUR, _CUR
