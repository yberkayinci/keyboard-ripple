"""Device backend interface.

A backend describes a keyboard's lighting hardware: where its zones are, where its keys are,
and how to push colours to it. Everything else (input, ripple rendering, idle handling) is
shared, so adding a keyboard means writing one subclass.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

RGB = tuple[int, int, int]
Point = tuple[float, float]
KeyId = tuple[int, bool]          # (scan code, extended / E0 prefix)


@dataclass(frozen=True)
class Zone:
    """One independently colourable lighting zone.

    `samples` are points (in key-width units) covered by the zone; a ripple lights the zone
    as soon as its ring touches any of them.
    """
    index: int
    samples: tuple[Point, ...]


class ZoneDevice(ABC):
    #: short identifier used in config files and on the command line
    id: str = ""
    #: human-readable name
    name: str = ""
    #: substrings of the Raw Input device path of the keyboard that should trigger ripples
    #: (normally the laptop's built-in keyboard)
    default_trigger_keyboards: tuple[str, ...] = ()
    #: hardware effects that can run on their own while idle, e.g. {"dance": ...}
    idle_effects: tuple[str, ...] = ()

    zones: tuple[Zone, ...] = ()
    keys: dict[KeyId, Point] = {}

    # ---- discovery / lifecycle -------------------------------------------------------
    @classmethod
    @abstractmethod
    def is_present(cls) -> bool:
        """True if this hardware is connected."""

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    # ---- output ----------------------------------------------------------------------
    @abstractmethod
    def set_zones(self, indices: list[int], rgb: RGB) -> None:
        """Set a solid colour on the given zones. Called every frame for changed zones."""

    def set_all(self, rgb: RGB) -> None:
        self.set_zones([z.index for z in self.zones], rgb)

    def start_idle_effect(self, name: str, speed: float) -> None:
        """Hand the lighting over to a built-in hardware effect."""
        raise NotImplementedError(f"{self.id} has no hardware effect {name!r}")

    def begin_mode_switch(self) -> None:
        """Hook called before infrequent, important commands (e.g. switching modes)."""

    def end_mode_switch(self) -> None:
        """Hook called after infrequent, important commands."""

    # ---- helpers ---------------------------------------------------------------------
    def key_position(self, key: KeyId) -> Point | None:
        return self.keys.get(key) or self.keys.get((key[0], not key[1]))

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()
