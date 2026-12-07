"""Supported lighting hardware. Register new backends in DEVICES."""
from __future__ import annotations

from .base import Zone, ZoneDevice
from .msi_24zone import Msi24Zone

DEVICES: dict[str, type[ZoneDevice]] = {
    Msi24Zone.id: Msi24Zone,
}


def detect(device_id: str | None = None) -> ZoneDevice:
    """Return the requested backend, or the first one whose hardware is present."""
    if device_id:
        if device_id not in DEVICES:
            raise ValueError(f"unknown device {device_id!r}; known: {', '.join(DEVICES)}")
        return DEVICES[device_id]()
    for cls in DEVICES.values():
        if cls.is_present():
            return cls()
    raise OSError("no supported keyboard lighting controller found")


__all__ = ["DEVICES", "Zone", "ZoneDevice", "detect"]
