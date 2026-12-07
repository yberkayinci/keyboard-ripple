# MSI 24-zone keyboard lighting protocol

Lighting controller found on recent MSI laptops with a **"24-Zone RGB Gaming Keyboard"**
(tested: Vector 16 HX AI A2XWHG). It was worked out for interoperability, by studying the
vendor's lighting software. Everything KeyRipple sends (zone select, steady colour, dance, status
read) was verified on real hardware. Commands marked *reference* are listed for completeness and
are untested.

## Device

| Field | Value |
|---|---|
| USB VID / PID | `0x1462` / `0x1603` |
| HID usage page | vendor-defined, `0xFF00` (usage `0x01`) |
| Transfer | HID **feature reports**, 64 bytes including the report ID |
| Zones | 24, addressed by index 0-23 |

The controller is a separate HID device from the keyboard itself. Key input arrives through the
laptop's PS/2-over-ACPI keyboard (`ACPI\MSI0007`), not through this device.

## Command flow

Every command is a `SetFeature` on **report `0x02`**. The vendor software reads **report `0x01`**
with `GetFeature` after each command. The controller answers with an echo of the command. The
read is not required: writes without it work and are about twice as fast.

Colouring zones is always done in two steps:

1. **Select zones**: choose which zones the next effect applies to.
2. **Set effect**: apply an effect (with colours) to the selection.

### Select zones: `02 01 <mask[32]>`

| Byte | Meaning |
|---|---|
| 0 | `0x02` report ID |
| 1 | `0x01` select command |
| 2-33 | 256-bit mask; bit *n* (byte `2 + n/8`, bit `n % 8`) selects zone *n* |

### Set effect: `02 02 ...`

| Byte | Meaning |
|---|---|
| 0 | `0x02` report ID |
| 1 | `0x02` effect command |
| 2 | effect: `0` off, `1` steady, `5` dance; *reference:* `2` breathing, `3` colour cycle, `4` wave, `6` wheel, `7` bouncy ball |
| 3-4 | speed × 100, little-endian (e.g. `100` = 1.0) |
| 5, 6 | effect centre X / Y (wave and wheel) |
| 7 | wavelength × 10 |
| 8 | colour mode: `0` = colours below, `1` = rainbow / random |
| 9 | direction: `0` inward / clockwise, `1` outward / counter-clockwise |
| 10+ | colour stops, 4 bytes each: position (0-100), R, G, B |

**Steady colour** (what KeyRipple streams every frame):

```
02 01 <mask>                                   select the zones
02 02 01 64 00 00 00 0A 00 01 00 RR GG BB 64 RR GG BB
```

**Dance** (hardware animation used while idle): select all zones, send effect `0` (off), select all
zones again, then send effect `5`. The vendor software's speed presets for Dance are
3.0 (slow), 2.0 (medium) and 1.0 (fast).

```
02 02 05 C8 00 00 00 0A 01 01                  dance, speed 2.0, random colours
```

### Other commands (*reference*, untested)

| Command | Purpose |
|---|---|
| `01 B0 <level 0-4> 01` | set backlight brightness |
| `01 B1` + read `0x01` | get brightness (byte 2) |
| `01 A0` + read `0x01` | keyboard language (byte 2: 1 = US, 2 = JP) |
| `02 A0` | save current effect to the controller |
| `02 B0` | cancel / restore the saved effect |

## Throughput

Measured on the Vector 16 HX AI: a select + steady pair takes about 0.75 ms without the status read.
All 24 zones can be refreshed individually about 50 times per second. KeyRipple sends only
the zones that changed and groups zones that share a colour into one command, so a typical frame
costs far less.

## Zone layout

![Zone map](../images/zone-map.svg)

Zones are vertical strips. Indices 0-10 cover the upper half of the keyboard (function, number
and Q rows plus the top of the numeric keypad). Indices 11-23 cover the lower half. Exact
geometry is in [`msi_24zone.py`](../../src/keyripple/devices/msi_24zone.py).
