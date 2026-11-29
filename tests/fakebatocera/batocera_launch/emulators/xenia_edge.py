"""Stand-in for Batocera's native Xenia Edge emulator: writes its config and
returns the command shape the real one builds."""
from dataclasses import dataclass
from pathlib import Path
import os

from batocera_launch import Command


@dataclass
class XeniaEdge:
    rom: Path
    core: str = "xenia-netplay"

    @property
    def config_dir(self) -> Path:
        return Path(os.environ["XM_USERDATA"]) / "system" / "configs" / "Xenia"

    async def configure(self):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        (self.config_dir / "xenia-edge.config.toml").write_text(
            '[GPU]\ngpu = "vulkan"\nvsync = true\n[Content]\nlicense_mask = 1\n'
            f'[Storage]\nstorage_root = "{self.config_dir}"\n')
        return Command(["/usr/bin/xenia-edge/xenia_edge", "--logged_profile_slot_1_xuid=", self.rom],
                       env={"SDL_JOYSTICK_HIDAPI": "0"})
