"""Stand-in for HippOS's emulatorlauncher_shared (records the launch)."""
import os
from dataclasses import dataclass
from pathlib import Path

LAUNCHES = []
EMULATORS_ROOT = Path(os.environ["XM_USERDATA"]) / "emulators"


@dataclass
class LaunchContext:
    system: str
    rom: Path
    emulator: str = "xenia-netplay"


@dataclass
class _Result:
    returncode: int = 0


def _build_game_env(conf, ctx):
    return {"SDL_GAMECONTROLLERCONFIG": "pad"}


def _load_effective_hippos_conf():
    return {}


def _require_emulator_bin(name):
    p = EMULATORS_ROOT / name / "bin" / name
    if not p.exists():
        raise FileNotFoundError(name)
    return p


def _run_game_command(ctx, cmd, env, cwd=None):
    LAUNCHES.append((cmd, env, cwd))
    return _Result(0)
