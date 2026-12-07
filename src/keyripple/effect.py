"""Ripple renderer: pure maths, no I/O, so it can be tested and reused with any zone device."""
from __future__ import annotations

import colorsys
import math
import random
from dataclasses import dataclass

from .config import Settings
from .devices.base import Point, RGB, Zone


@dataclass(frozen=True)
class Wave:
    x: float
    y: float
    t0: float
    color: RGB
    lifetime: float
    radius: float


class RippleRenderer:
    """Turns key presses into per-zone colours.

    Each press starts a ring at the key's position. A zone's colour is the hue-weighted mix of
    the rings currently passing over it; brightness rises with overlap but is capped below white,
    and waves shrink while typing fast so the keyboard never turns into one solid glow.
    """

    def __init__(self, zones: tuple[Zone, ...], settings: Settings, seed: float | None = None):
        self.zones = zones
        self.s = settings
        self.waves: list[Wave] = []
        self._recent: list[float] = []
        self._hue = random.random() if seed is None else seed
        self.reset()

    def reset(self) -> None:
        """Forget eased colours (e.g. after the hardware showed something else)."""
        bg = [float(c) for c in self.s.background]
        self._shown = [list(bg) for _ in self.zones]

    # ---- input -----------------------------------------------------------------------
    def press(self, pos: Point, t: float) -> Wave:
        s = self.s
        self._hue = (self._hue + s.hue_step) % 1.0
        color = tuple(int(c * 255) for c in colorsys.hsv_to_rgb(self._hue, 1.0, 1.0))
        self._recent = [p for p in self._recent if t - p < 1.0] + [t]
        scale = max(s.min_scale, min(1.0, s.busy_rate / len(self._recent)))
        wave = Wave(pos[0], pos[1], t, color, s.lifetime * scale, s.max_radius * scale)
        self.waves.append(wave)
        if len(self.waves) > s.max_waves:
            self.waves.pop(0)
        return wave

    def active(self, t: float) -> bool:
        self.waves = [w for w in self.waves if t - w.t0 < w.lifetime]
        return bool(self.waves)

    # ---- output ----------------------------------------------------------------------
    def target_colors(self, t: float) -> list[list[float]]:
        """Colour each zone should have at time t, before easing."""
        s = self.s
        self.active(t)
        out = []
        for zone in self.zones:
            weight = r = g = b = 0.0
            for w in self.waves:
                age = t - w.t0
                front = s.speed * age
                best = 0.0
                for sx, sy in zone.samples:
                    d = math.hypot(sx - w.x, (sy - w.y) * s.y_scale)
                    if d < w.radius:
                        best = max(best, math.exp(-((d - front) / s.ring_width) ** 2))
                if best <= 0.0:
                    continue
                k = best * (1 - age / w.lifetime) ** s.fade_pow
                weight += k
                r += w.color[0] * k
                g += w.color[1] * k
                b += w.color[2] * k
            if weight > 1e-3:
                level = s.max_level * min(1.0, weight) ** s.gamma
                mix = (r / weight, g / weight, b / weight)
                out.append([bg * (1 - level) + c * level for bg, c in zip(s.background, mix)])
            else:
                out.append([float(c) for c in s.background])
        return out

    def render(self, t: float, step: int = 8) -> list[RGB]:
        """Eased, quantised colour for every zone (quantising avoids sending tiny changes)."""
        s = self.s
        frame = []
        for cur, target in zip(self._shown, self.target_colors(t)):
            for ch in range(3):
                a = s.smooth_up if target[ch] > cur[ch] else s.smooth_down
                cur[ch] += (target[ch] - cur[ch]) * a
            frame.append(tuple(min(255, int(c + 0.5)) // step * step for c in cur))
        return frame
