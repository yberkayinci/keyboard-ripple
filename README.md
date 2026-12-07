# KeyRipple

[![tests](https://github.com/yberkayinci/keyboard-ripple/actions/workflows/tests.yml/badge.svg)](https://github.com/yberkayinci/keyboard-ripple/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Windows 10/11](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-lightgrey)
![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Reactive ripple lighting for zone-based RGB keyboards.** Every key press sends a ring of colour
across the keyboard, starting at the key you hit. Overlapping waves blend into each other. Fast
typing keeps every ripple readable instead of flooding the board. When you stop typing, the
keyboard goes back to a built-in hardware animation.

Most laptop lighting suites only ship ambient presets (steady, breathing, wave, ...) and nothing
that reacts to typing, especially on zone keyboards that are not per-key RGB:

<p align="center"><img src="docs/images/vendor-effects.png" width="640" alt="Typical vendor lighting presets: no reactive effect"></p>

KeyRipple adds that reactive layer. It is a small, dependency-free Python program with a
pluggable hardware backend. The first backend drives the **24-zone keyboards in recent MSI
laptops**.

## Features

- **Ripple from the pressed key**: rings expand in both directions and across rows. A zone lights
  up the moment a ring touches it, which works well even on coarse zone layouts.
- **Overlap-aware colour mixing**: concurrent waves mix their hues. Brightness saturates below
  white, so a burst of key presses never turns into a glare.
- **Typing-speed adaptive**: above a configurable typing rate, waves get shorter and smaller,
  so each key stays distinct.
- **Per-keyboard triggering**: only the built-in keyboard starts ripples (via the Windows Raw
  Input API). An external USB or Bluetooth keyboard leaves the lighting alone.
- **Idle hand-off**: after a few seconds without typing, the keyboard switches to a hardware
  effect (e.g. *Dance*). The controller animates it on its own, and KeyRipple stops sending
  frames.
- **Efficient output**: only changed zones are sent, and zones that share a colour go out in one
  command. A full update of 24 zones takes about 18 ms.
- **Robust background service**: survives sleep/resume and controller re-enumeration, allows a
  single instance only, logs to a file, and starts at logon from Task Scheduler.
- **No third-party packages**: pure Python + `ctypes` (HID, SetupAPI, Raw Input).

## Supported hardware

| Backend | Controller | Tested on | Notes |
|---|---|---|---|
| `msi-24zone` | USB HID `1462:1603` | MSI Vector 16 HX AI (A2XWHG) | Laptops sold with a "24-Zone RGB" keyboard likely share this controller |

Other keyboards can be added with one class; see [Adding a device](#adding-a-device).
Per-key keyboards work too: give every key its own zone.

## How it works

```mermaid
flowchart LR
    A[Raw Input<br/>key-down + source device] -->|built-in keyboard only| B[RippleRenderer<br/>waves → per-zone colour]
    B --> C[Engine<br/>easing · frame diff · idle switching]
    C --> D[ZoneDevice backend]
    D -->|HID feature reports| E[(Keyboard lighting<br/>controller)]
```

1. **Input.** A hidden message-only window receives `WM_INPUT` for every keyboard. Each event
   carries the source device, so keys from an external keyboard (or software-injected keys) are
   ignored. Auto-repeat is filtered out.
2. **Geometry.** Each backend lists its zones as sets of sample points and its keys as
   positions, both in key-width units. The MSI backend's coordinates are taken from the vendor
   software's own keyboard drawing:

   <p align="center"><img src="docs/images/zone-map.svg" width="720" alt="MSI 24-zone layout"></p>

3. **Rendering.** A wave is a Gaussian ring, `exp(-((d - speed·age) / width)²)`, faded over its
   lifetime. Vertical distance is scaled because zone keyboards have very few rows. Each zone
   takes the strongest ring intensity over its sample points. Colours from all waves are mixed
   by intensity, and brightness follows `max_level · min(1, Σk)^γ`.
4. **Output.** Colours are eased per frame (fast attack, slower decay), quantised, diffed
   against what the controller already shows, and grouped by colour before they are sent.

The MSI wire protocol is documented in [docs/protocol/msi-24-zone.md](docs/protocol/msi-24-zone.md).

## Quick start

Requirements: Windows 10/11 and Python 3.10+ on `PATH`.

```powershell
git clone https://github.com/yberkayinci/keyboard-ripple.git
cd keyboard-ripple
$env:PYTHONPATH = 'src'

python -m keyripple --list-devices    # is your controller detected?
python -m keyripple --zone-test       # lights each zone in turn
python -m keyripple                   # run in the foreground (Ctrl+C to stop)
```

Or install it as a command: `pip install .` and then run `keyripple`.

### Run automatically at logon

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1      # install + start
powershell -ExecutionPolicy Bypass -File scripts\uninstall.ps1    # remove
```

The installer copies the package to `%LOCALAPPDATA%\Programs\KeyRipple` and creates a
`config.json` there. It registers a per-user Task Scheduler entry that starts KeyRipple with
`pythonw` (no console window) at every logon. No administrator rights are needed.

## Configuration

Settings live in a JSON file passed with `--config` (the installer creates one). Any field you
leave out keeps its default. Print every setting with `python -m keyripple --print-config`.

| Setting | Default | What it does |
|---|---|---|
| `speed` | `13.0` | Ring speed, in key widths per second |
| `ring_width` | `1.6` | Ring thickness |
| `lifetime` / `max_radius` | `0.8` s / `10` | How long and how far a wave travels while typing slowly |
| `background` | `[14, 0, 34]` | Base colour while ripples are active |
| `hue_step` | `0.035` | Hue change per key press. Small values give a smooth colour flow |
| `max_level` | `0.85` | Brightness ceiling for overlapping waves (anti-glare) |
| `busy_rate` / `min_scale` | `3.0` / `0.4` | Above `busy_rate` keys/s, waves shrink down to `min_scale` |
| `idle_seconds` | `3.0` | Inactivity before switching to the idle effect |
| `idle_effect` / `idle_effect_speed` | `"dance"` / `2.0` | Hardware effect while idle (`""` keeps the background colour). MSI speed: 3 slow, 2 medium, 1 fast |
| `trigger_keyboards` | `[]` | Device-path fragments of keyboards that start ripples. Empty uses the backend default (the built-in keyboard). `["*"]` means every keyboard |
| `device` | `""` | Force a backend instead of auto-detecting |

To find device paths for `trigger_keyboards`, run `python -m keyripple --list-keyboards`.

### Living alongside the vendor software

KeyRipple does not need the vendor app to be closed. On boot and resume, the vendor software may
briefly re-apply its own profile. KeyRipple takes over again within a few seconds. To make that
moment invisible, set the vendor profile to the same effect as `idle_effect` (for MSI Center:
*Mystic Light → Dance*, same speed).

## Adding a device

Write a `ZoneDevice` subclass and register it in
[`devices/__init__.py`](src/keyripple/devices/__init__.py):

```python
class MyKeyboard(ZoneDevice):
    id = "my-keyboard"
    name = "Vendor X 4-zone keyboard"
    default_trigger_keyboards = ("ACPI#",)           # path fragment of the built-in keyboard
    zones = (Zone(0, ((1.0, 1.0), (3.0, 3.0))), ...)  # sample points in key widths
    keys = {(0x1E, False): (1.75, 3.0), ...}          # (scan code, extended) -> position

    @classmethod
    def is_present(cls): ...                          # e.g. find_hid_paths(VID, PID)
    def open(self): ...
    def close(self): ...
    def set_zones(self, indices, rgb): ...            # called with changed zones each frame
    def start_idle_effect(self, name, speed): ...     # optional
```

`--zone-test` helps verify a new zone map. `hid_windows.py` provides SetupAPI discovery and
feature-report I/O. The MSI backend in
[`devices/msi_24zone.py`](src/keyripple/devices/msi_24zone.py) is a complete example.

## Project layout

```
src/keyripple/
  cli.py            command line, single instance, sleep/resume recovery
  engine.py         idle ↔ live switching, frame diffing
  effect.py         RippleRenderer (pure, no I/O)
  config.py         Settings + JSON loading
  input_windows.py  Raw Input listener with per-device filtering
  hid_windows.py    HID discovery and feature reports via ctypes
  devices/          hardware backends (base interface + MSI 24-zone)
docs/               protocol notes and images
scripts/            logon-task installer / uninstaller
tests/              unit tests (renderer, engine, config, geometry)
tools/              zone-map renderer for the docs
```

## Development

```powershell
$env:PYTHONPATH = 'src'
python -m unittest discover -s tests -v
python tools/render_zone_map.py       # regenerate docs/images/zone-map.svg
```

The renderer and engine are hardware-independent and fully covered by tests that use a fake device.

## Troubleshooting

- **Nothing lights up**: run `--list-devices`. If the controller is "not found", the backend
  does not support your model yet.
- **Ripples also react to my external keyboard** (or don't react at all): check
  `--list-keyboards` and set `trigger_keyboards`.
- **Running in the background**: see `keyripple.log` in the install folder. Only one instance
  can run at a time.

## Disclaimer

KeyRipple is an independent project and is not affiliated with, endorsed by, or supported by
Micro-Star International (MSI). MSI, Mystic Light and Vector are trademarks of their respective
owners. The protocol notes exist for interoperability. The software only sends lighting commands
that the vendor's own software uses, but you use it at your own risk.

## License

[MIT](LICENSE)
