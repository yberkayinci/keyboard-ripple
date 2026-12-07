"""Settings, with defaults tuned on a 24-zone keyboard. Any field can be overridden in a JSON file."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


@dataclass
class Settings:
    # ripple shape (distances in key widths)
    speed: float = 13.0             # ring speed, keys per second
    ring_width: float = 1.6         # ring thickness
    y_scale: float = 1.3            # >1 slows the ring vertically (zone keyboards have few rows)
    lifetime: float = 0.8           # seconds until a wave fades out (slow typing)
    max_radius: float = 10.0        # distance at which a wave is gone (slow typing)
    fade_pow: float = 0.8           # how quickly a ring dims as it travels

    # colour
    background: tuple[int, int, int] = (14, 0, 34)   # base colour while ripples are active
    hue_step: float = 0.035         # hue change per key press; small values flow, large ones strobe
    max_level: float = 0.85         # waves never cover more than this share of a zone's colour
    gamma: float = 1.2              # >1 keeps faint wave tails dark

    # fast typing: waves shrink so individual ripples stay readable
    busy_rate: float = 3.0          # keys per second above which waves shrink
    min_scale: float = 0.4          # smallest size a wave can shrink to
    max_waves: int = 40

    # output
    fps: int = 60
    smooth_up: float = 0.6          # per-frame easing towards a brighter colour (1 = instant)
    smooth_down: float = 0.4        # per-frame easing towards a darker colour

    # idle behaviour
    idle_seconds: float = 3.0       # after this long without a trigger key press, go idle
    idle_effect: str = "dance"      # hardware effect while idle ("" = keep the background colour)
    idle_effect_speed: float = 2.0  # device-specific; for MSI: 3.0 slow, 2.0 medium, 1.0 fast

    # input
    trigger_keyboards: list[str] = field(default_factory=list)
    """Device-path substrings of keyboards that start ripples. Empty = the device's default
    (the built-in keyboard). Use ["*"] to react to every keyboard."""

    device: str = ""                # backend id; empty = auto-detect

    @classmethod
    def load(cls, path: str | Path | None) -> "Settings":
        settings = cls()
        if path:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            known = {f.name for f in fields(cls)}
            unknown = set(data) - known
            if unknown:
                raise ValueError(f"unknown setting(s) in {path}: {', '.join(sorted(unknown))}")
            for key, value in data.items():
                if key == "background":
                    value = tuple(int(c) for c in value)
                setattr(settings, key, value)
        return settings

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)
