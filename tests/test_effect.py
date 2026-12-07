import json
import queue
import tempfile
import unittest
from pathlib import Path

from keyripple.config import Settings
from keyripple.devices.base import ZoneDevice
from keyripple.devices.msi_24zone import Msi24Zone, ZONE_X
from keyripple.effect import RippleRenderer
from keyripple.engine import Engine
from keyripple.input_windows import KeyEvent

KEY_G = (0x22, False)


def lit(color, background, threshold=40):
    return max(abs(c - b) for c, b in zip(color, background)) > threshold


def first_lit_times(renderer, zones, background, until=1.0, dt=1 / 120):
    first, t = {}, 0.0
    while t < until:
        for i, c in enumerate(renderer.target_colors(t)):
            if i not in first and lit(c, background):
                first[i] = t
        t += dt
    return first


class GeometryTests(unittest.TestCase):
    def test_msi_has_24_zones_and_full_key_coverage(self):
        self.assertEqual(len(Msi24Zone.zones), 24)
        self.assertEqual(len(ZONE_X), 24)
        for scan in range(0x10, 0x1A):              # Q..P
            self.assertIsNotNone(Msi24Zone().key_position((scan, False)))

    def test_extended_flag_falls_back(self):
        dev = Msi24Zone()
        self.assertEqual(dev.key_position((0x22, True)), dev.key_position(KEY_G))


class RendererTests(unittest.TestCase):
    def setUp(self):
        self.s = Settings()
        self.zones = Msi24Zone.zones
        self.g = Msi24Zone().key_position(KEY_G)

    def test_idle_is_background(self):
        r = RippleRenderer(self.zones, self.s, seed=0)
        for c in r.target_colors(0.0):
            self.assertEqual(tuple(round(x) for x in c), self.s.background)

    def test_ripple_spreads_outward_from_the_key(self):
        r = RippleRenderer(self.zones, self.s, seed=0)
        r.press(self.g, 0.0)
        first = first_lit_times(r, self.zones, self.s.background)
        g_zone = 16                                   # G sits in bottom-row zone 17 (index 16)
        self.assertEqual(first[g_zone], min(first.values()))
        # zones further away along the row light later
        self.assertLess(first[17], first[18])
        self.assertLess(first[15], first[13])

    def test_wave_expires(self):
        r = RippleRenderer(self.zones, self.s, seed=0)
        r.press(self.g, 0.0)
        self.assertTrue(r.active(0.1))
        self.assertFalse(r.active(self.s.lifetime + 0.01))

    def test_overlap_never_turns_white(self):
        r = RippleRenderer(self.zones, self.s, seed=0)
        for i in range(30):                           # a burst of presses on one key
            r.press(self.g, i * 0.01)
        for c in r.target_colors(0.3):
            self.assertLess(min(c), 200, "overlapping waves should stay coloured, not white")

    def test_fast_typing_shrinks_waves(self):
        r = RippleRenderer(self.zones, self.s, seed=0)
        slow = r.press(self.g, 0.0)
        for i in range(1, 12):
            fast = r.press(self.g, 2.0 + i * 0.08)
        self.assertLess(fast.radius, slow.radius)
        self.assertLess(fast.lifetime, slow.lifetime)


class FakeDevice(ZoneDevice):
    id, name = "fake", "fake"
    zones = Msi24Zone.zones
    keys = Msi24Zone.keys
    idle_effects = ("dance",)

    def __init__(self):
        self.calls = []

    @classmethod
    def is_present(cls):
        return True

    def open(self):
        pass

    def close(self):
        pass

    def set_zones(self, indices, rgb):
        self.calls.append(("zones", tuple(indices), rgb))

    def set_all(self, rgb):
        self.calls.append(("all", rgb))

    def start_idle_effect(self, name, speed):
        self.calls.append(("idle", name, speed))


class EngineTests(unittest.TestCase):
    def make(self):
        dev, events = FakeDevice(), queue.Queue()
        engine = Engine(dev, Settings(), events)
        engine.go_idle()
        return engine, dev, events

    def test_external_keyboard_keeps_idle_effect(self):
        engine, dev, events = self.make()
        events.put(KeyEvent(KEY_G, 0.0, triggers=False))
        engine._drain_input()
        self.assertTrue(engine.idle)
        self.assertEqual(dev.calls, [("idle", "dance", 2.0)])

    def test_trigger_keyboard_switches_to_ripples(self):
        engine, dev, events = self.make()
        events.put(KeyEvent(KEY_G, 0.0, triggers=True))
        engine._drain_input()
        self.assertFalse(engine.idle)
        self.assertEqual(dev.calls[-1], ("all", Settings().background))


class ConfigTests(unittest.TestCase):
    def test_load_overrides_and_rejects_typos(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text(json.dumps({"speed": 20, "background": [1, 2, 3]}))
            s = Settings.load(p)
            self.assertEqual((s.speed, s.background), (20, (1, 2, 3)))
            p.write_text(json.dumps({"sped": 20}))
            with self.assertRaises(ValueError):
                Settings.load(p)


if __name__ == "__main__":
    unittest.main()
