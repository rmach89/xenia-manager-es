"""Xenia Netplay emulator for batocera-launch (native Linux build, no Wine).

Part of Xenia Manager (https://github.com/rmach89/xenia-manager-es), MIT.

The xenia_manager service links this file and its .dist-info folder into
Python's per-user site-packages (/userdata/system/.local/lib/pythonX.Y/
site-packages). batocera-launch finds emulators through the
"batocera_launch.emulators" entry point group, so "xenia-netplay" becomes a
normal Xbox 360 emulator with Batocera's controller, hotkey, bezel and
game-start hook handling. Nothing in /usr is changed.

Netplay's Linux build is a native Xenia like Xenia Edge, so this reuses
Batocera's Xenia Edge emulator: its Vulkan check, controller setup, hotkeys
and per-game Xenia options (from EmulationStation) build the base config;
then the Netplay program runs with its own config file.
"""

from __future__ import annotations

import logging
import sys

APP_DIR = "/userdata/system/xenia-manager"
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from batocera_common.dataclasses import cached_dataclass  # noqa: E402
from batocera_launch import BatoceraException, Command  # noqa: E402
from batocera_launch.emulators.xenia_edge import XeniaEdge  # noqa: E402

_logger = logging.getLogger(__name__)


@cached_dataclass
class XeniaNetplay(XeniaEdge):

    async def configure(self) -> Command:
        try:
            from xenia_manager import netplay
        except ImportError as e:
            raise BatoceraException("Xenia Manager is missing; reinstall it to use Xenia Netplay.") from e

        exe = netplay.exe_path()
        if exe is None or not netplay.installed():
            raise BatoceraException("Xenia Netplay (Linux) isn't installed. "
                                    "Install it from Xenia Manager > Xenia Netplay.")

        # Batocera's Xenia Edge setup: Vulkan check, controllers, per-game options
        command = await super().configure()

        base = self.config_dir / "xenia-edge.config.toml"
        cfg = netplay.prepare_config(str(self.rom), base_toml=base)
        args = [str(a) for a in command.args]
        # args = [xenia_edge, --logged_profile_slot_N_xuid=..., <rom>]
        command.args = [str(exe), f"--config={cfg}", *args[1:]]
        _logger.debug("Xenia Netplay command: %s", command.args)
        return command
