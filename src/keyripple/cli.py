"""Command line entry point:  python -m keyripple [options]"""
from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
import time

from . import __version__
from .config import Settings
from .devices import DEVICES, detect

log = logging.getLogger("keyripple")
RETRY_SECONDS = 3.0


def _single_instance() -> bool:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    _single_instance.handle = k32.CreateMutexW(None, False, "Local\\KeyRipple")  # kept alive on the function
    return ctypes.get_last_error() != 183          # ERROR_ALREADY_EXISTS


def _setup_logging(path: str | None, verbose: bool) -> None:
    handlers: list[logging.Handler] = []
    if path:
        handlers.append(logging.FileHandler(path, encoding="utf-8"))
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, handlers=handlers or [logging.NullHandler()],
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")


def _zone_test(device, settings: Settings) -> None:
    """Light each zone in turn - handy when adding or checking a device's zone map."""
    with device:
        device.begin_mode_switch()
        for zone in device.zones:
            device.set_all((0, 0, 0))
            device.set_zones([zone.index], (255, 255, 255))
            print(f"zone {zone.index + 1}/{len(device.zones)}")
            time.sleep(0.6)
        device.set_all(settings.background)


def _run(settings: Settings) -> None:
    from .engine import Engine, Resumed
    from .input_windows import KeyboardListener

    device = detect(settings.device or None)
    triggers = settings.trigger_keyboards or list(device.default_trigger_keyboards) or ["*"]
    listener = KeyboardListener(triggers).start()
    log.info("keyripple %s on %s; trigger keyboards: %s", __version__, device.name, ", ".join(triggers))
    while True:
        engine = None
        try:
            device.open()
            engine = Engine(device, settings, listener.events)
            engine.run()
        except KeyboardInterrupt:
            if engine is not None and settings.idle_effect:
                device.begin_mode_switch()
                device.start_idle_effect(settings.idle_effect, settings.idle_effect_speed)
            break
        except Resumed:
            log.info("resumed from sleep, re-initialising")
        except OSError as e:
            log.warning("device unavailable (%s), retrying", e)
        finally:
            device.close()
        try:
            time.sleep(RETRY_SECONDS)   # also lets vendor software finish its own resume work first
        except KeyboardInterrupt:
            break


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="keyripple", description="Reactive ripple lighting for zone-based RGB keyboards.")
    p.add_argument("-c", "--config", help="JSON settings file (see config.example.json)")
    p.add_argument("--device", help=f"force a backend ({', '.join(DEVICES)})")
    p.add_argument("--log", help="write a log file (used when running in the background)")
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("--list-keyboards", action="store_true", help="print keyboard device paths and exit")
    p.add_argument("--list-devices", action="store_true", help="print supported backends and exit")
    p.add_argument("--zone-test", action="store_true", help="light each zone in turn and exit")
    p.add_argument("--print-config", action="store_true", help="print the effective settings and exit")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = p.parse_args(argv)

    if sys.stdout is None:                      # pythonw: no console attached
        sys.stdout = open(os.devnull, "w")
    _setup_logging(args.log, args.verbose)
    settings = Settings.load(args.config)
    if args.device:
        settings.device = args.device

    if args.print_config:
        print(settings.to_json())
        return 0
    if args.list_devices:
        for cls in DEVICES.values():
            print(f"{cls.id:12} {'present' if cls.is_present() else 'not found':10} {cls.name}")
        return 0
    if args.list_keyboards:
        from .input_windows import list_keyboards
        for path in list_keyboards():
            print(path)
        return 0
    if args.zone_test:
        _zone_test(detect(settings.device or None), settings)
        return 0

    if not _single_instance():
        log.info("already running")
        return 0
    try:
        _run(settings)
    except Exception:
        log.exception("fatal error")
        return 1
    return 0
