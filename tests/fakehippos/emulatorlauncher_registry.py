"""Stand-in for HippOS's emulatorlauncher_registry."""
from dataclasses import dataclass
from typing import Callable

REGISTERED = {}


@dataclass(frozen=True)
class Emulator:
    name: str
    launch: Callable
    hotkeys: str = ""


def register(e):
    if e.name in REGISTERED:
        raise ValueError("registered twice")
    REGISTERED[e.name] = e
    return e
