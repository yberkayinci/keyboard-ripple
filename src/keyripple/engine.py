"""Main loop: switches between the idle hardware effect and live ripples, and streams frames."""
from __future__ import annotations

import logging
import queue
import time

from .config import Settings
from .devices.base import ZoneDevice
from .effect import RippleRenderer

log = logging.getLogger("keyripple")

RESUME_GAP = 5.0        # a frame gap longer than this means the PC slept


class Resumed(Exception):
    """The machine resumed from sleep: the controller must be reopened and re-initialised."""


class Engine:
    def __init__(self, device: ZoneDevice, settings: Settings, events: "queue.Queue"):
        self.device = device
        self.s = settings
        self.events = events
        self.renderer = RippleRenderer(device.zones, settings)
        self.idle = False
        self._sent: list | None = None
        self._last_press = 0.0

    # ---- modes -----------------------------------------------------------------------
    def go_idle(self) -> None:
        self.device.begin_mode_switch()
        try:
            if self.s.idle_effect:
                self.device.start_idle_effect(self.s.idle_effect, self.s.idle_effect_speed)
            else:
                self.device.set_all(self.s.background)
        finally:
            self.device.end_mode_switch()
        self.idle = True
        log.debug("idle")

    def go_live(self) -> None:
        self.renderer.reset()
        self.device.begin_mode_switch()
        try:
            self.device.set_all(self.s.background)
        finally:
            self.device.end_mode_switch()
        self._sent = [self.s.background] * len(self.device.zones)
        self.idle = False
        log.debug("live")

    # ---- loop ------------------------------------------------------------------------
    def _drain_input(self) -> None:
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                return
            if not ev.triggers:
                continue                        # e.g. an external keyboard: leave the lighting alone
            pos = self.device.key_position(ev.key)
            if pos is None:
                continue
            self._last_press = ev.time
            if self.idle:
                self.go_live()
            self.renderer.press(pos, ev.time)

    def _push_frame(self, now: float) -> None:
        frame = self.renderer.render(now)
        groups: dict = {}
        for i, color in enumerate(frame):
            if color != self._sent[i]:
                groups.setdefault(color, []).append(i)
        for color, indices in groups.items():   # one command per distinct colour
            self.device.set_zones(indices, color)
            for i in indices:
                self._sent[i] = color

    def run(self) -> None:
        """Runs until KeyboardInterrupt; raises Resumed or OSError for the caller to recover."""
        frame_time = 1.0 / self.s.fps
        self.go_idle()
        prev = time.perf_counter()
        while True:
            start = time.perf_counter()
            if start - prev > RESUME_GAP:
                raise Resumed()
            prev = start
            self._drain_input()
            now = time.perf_counter()
            if not self.idle:
                if not self.renderer.active(now) and now - self._last_press > self.s.idle_seconds:
                    self.go_idle()
                else:
                    self._push_frame(now)
            spare = frame_time - (time.perf_counter() - start)
            if spare > 0:
                time.sleep(spare)
