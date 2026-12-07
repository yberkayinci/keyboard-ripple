"""MSI 24-zone RGB laptop keyboard (USB HID 1462:1603).

Tested on the MSI Vector 16 HX AI (A2XWHG). The same controller is used by other recent MSI
laptops advertised with a "24-Zone RGB" keyboard. Protocol: docs/protocol/msi-24-zone.md.
"""
from __future__ import annotations

from .base import KeyId, Point, RGB, Zone, ZoneDevice

VID, PID = 0x1462, 0x1603
REPORT_LENGTH = 64

REPORT_STATUS = 0x01            # read back after every command
REPORT_LIGHTING = 0x02
CMD_SELECT_ZONES = 0x01         # 32-byte bitmask follows, bit n = zone n
CMD_SET_EFFECT = 0x02           # effect applies to the currently selected zones

EFFECT_OFF, EFFECT_STEADY, EFFECT_DANCE = 0x00, 0x01, 0x05
EFFECTS = {"dance": EFFECT_DANCE}

# ---------------------------------------------------------------------------- geometry
# Coordinates come from the keyboard drawing in MSI Center (pixels); U pixels = one key width.
U = 48.0
_ROWS_TOP = (98, 140, 188)        # function row, number row, Q row
_ROWS_BOTTOM = (243, 293, 343)    # A row, Z row, bottom row
# Zones are vertical strips: 11 across the top half, 13 across the bottom half.
ZONE_X = (
    (85, 135), (137, 222), (222, 322), (325, 422), (425, 525), (527, 625), (627, 730), (730, 815),
    (822, 855), (862, 895), (902, 935),
    (85, 155), (155, 195), (195, 252), (252, 297), (297, 370), (370, 470), (470, 572), (572, 672),
    (672, 757), (757, 815), (818, 855), (857, 895), (895, 935),
)
ZONE_Y = {"top": (85, 210), "bottom": (218, 365)}


def _zones() -> tuple[Zone, ...]:
    zones = []
    for i, (x0, x1) in enumerate(ZONE_X):
        rows = _ROWS_TOP if i < 11 else _ROWS_BOTTOM
        xs = (x0 + (x1 - x0) * 0.25, x0 + (x1 - x0) * 0.75)
        zones.append(Zone(i, tuple((x / U, y / U) for x in xs for y in rows)))
    return tuple(zones)


# (scan code, extended) -> pixel position on the same drawing. US/ISO layouts share scan codes.
_KEY_PIXELS: dict[KeyId, tuple[float, float]] = {}


def _row(y: float, keys: list[tuple[int, bool, float]]) -> None:
    for scan, ext, x in keys:
        _KEY_PIXELS[(scan, ext)] = (x, y)


_row(98, [(0x01, False, 108)] + [(0x3B + i, False, 150 + i * 45.5) for i in range(10)]
     + [(0x57, False, 605), (0x58, False, 650), (0x37, True, 705), (0x52, True, 750), (0x53, True, 795)])
_row(140, [(0x29, False, 108), (0x02, False, 150), (0x03, False, 195), (0x04, False, 240), (0x05, False, 285),
           (0x06, False, 345), (0x07, False, 395), (0x08, False, 445), (0x09, False, 492), (0x0A, False, 543),
           (0x0B, False, 597), (0x0C, False, 650), (0x0D, False, 700), (0x0E, False, 775)])
_row(188, [(0x0F, False, 115), (0x10, False, 168), (0x11, False, 218), (0x12, False, 268), (0x13, False, 318),
           (0x14, False, 370), (0x15, False, 420), (0x16, False, 470), (0x17, False, 520), (0x18, False, 573),
           (0x19, False, 625), (0x1A, False, 665), (0x1B, False, 715), (0x2B, False, 775)])
_row(243, [(0x3A, False, 115), (0x1E, False, 180), (0x1F, False, 232), (0x20, False, 282), (0x21, False, 330),
           (0x22, False, 393), (0x23, False, 430), (0x24, False, 487), (0x25, False, 537), (0x26, False, 590),
           (0x27, False, 632), (0x28, False, 683), (0x1C, False, 745)])
_row(293, [(0x2A, False, 115), (0x2C, False, 205), (0x2D, False, 258), (0x2E, False, 308), (0x2F, False, 358),
           (0x30, False, 408), (0x31, False, 460), (0x32, False, 512), (0x33, False, 560), (0x34, False, 610),
           (0x35, False, 655), (0x36, False, 720), (0x36, True, 720), (0x48, True, 793)])
_row(343, [(0x1D, False, 115), (0x5B, True, 207), (0x38, False, 255), (0x39, False, 385), (0x38, True, 530),
           (0x56, False, 612), (0x1D, True, 655), (0x6E, False, 612), (0x4B, True, 750), (0x50, True, 793),
           (0x4D, True, 836)])
for _scan, _ext, _x, _y in [  # numeric keypad: three narrow columns
        (0x37, False, 838, 98), (0x4E, False, 838, 133), (0x47, False, 838, 175),
        (0x35, True, 878, 98), (0x4A, False, 878, 133), (0x48, False, 878, 175),
        (0x45, False, 918, 133), (0x45, True, 918, 133), (0x49, False, 918, 175),
        (0x4B, False, 838, 228), (0x4F, False, 838, 268), (0x52, False, 858, 330),
        (0x4C, False, 878, 228), (0x50, False, 878, 268),
        (0x4D, False, 918, 228), (0x51, False, 918, 268), (0x53, False, 918, 300),
        (0x1C, True, 918, 345)]:
    _KEY_PIXELS[(_scan, _ext)] = (_x, _y)


class Msi24Zone(ZoneDevice):
    id = "msi-24zone"
    name = "MSI 24-zone RGB keyboard (1462:1603)"
    default_trigger_keyboards = ("ACPI#MSI",)      # the built-in keyboard (PS/2 over ACPI)
    idle_effects = tuple(EFFECTS)

    zones = _zones()
    keys: dict[KeyId, Point] = {k: (x / U, y / U) for k, (x, y) in _KEY_PIXELS.items()}

    def __init__(self):
        self._hid = None
        self.acknowledge = False   # read the status report after each command (slower, safer)

    @classmethod
    def is_present(cls) -> bool:
        from ..hid_windows import find_hid_paths
        return bool(find_hid_paths(VID, PID))

    def open(self) -> None:
        from ..hid_windows import HidDevice, find_hid_paths
        paths = find_hid_paths(VID, PID)
        if not paths:
            raise OSError(f"{self.name} not found")
        self._hid = HidDevice(paths[0], REPORT_LENGTH)

    def close(self) -> None:
        if self._hid:
            self._hid.close()
            self._hid = None

    # ---- protocol --------------------------------------------------------------------
    def _send(self, data: list[int]) -> None:
        if self._hid is None:
            raise OSError("device not open")
        self._hid.set_feature(data)
        if self.acknowledge:
            try:
                self._hid.get_feature(REPORT_STATUS)
            except OSError:
                pass            # the status read is advisory; MSI's own software ignores failures too

    def _select(self, indices) -> None:
        mask = [0] * 32
        for i in indices:
            mask[i >> 3] |= 1 << (i & 7)
        self._send([REPORT_LIGHTING, CMD_SELECT_ZONES] + mask)

    def _effect(self, effect: int, speed: float = 1.0, colors: tuple[RGB, ...] = (), mode: int = 1) -> None:
        s = int(round(speed, 1) * 100)
        # effect, speed (lo, hi), centre x, centre y, wavelength*10, colour mode, direction, colour stops
        # colour mode: 0 = colours given here, 1 = built-in rainbow / random
        data = [REPORT_LIGHTING, CMD_SET_EFFECT, effect, s & 0xFF, s >> 8, 0, 0, 10, mode, 1]
        for pos, rgb in zip((0, 100), colors):
            data += [pos, *rgb]
        self._send(data)

    # ---- ZoneDevice ------------------------------------------------------------------
    def set_zones(self, indices, rgb: RGB) -> None:
        self._select(indices)
        self._effect(EFFECT_STEADY, 1.0, (rgb, rgb), mode=0)

    def start_idle_effect(self, name: str, speed: float) -> None:
        if name not in EFFECTS:
            super().start_idle_effect(name, speed)
        everything = range(len(self.zones))
        self._select(everything)
        self._effect(EFFECT_OFF)
        self._select(everything)
        self._effect(EFFECTS[name], speed)

    def begin_mode_switch(self) -> None:
        self.acknowledge = True

    def end_mode_switch(self) -> None:
        self.acknowledge = False
