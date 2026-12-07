"""Keyboard input via the Windows Raw Input API.

Unlike a global keyboard hook, Raw Input reports which physical keyboard each key came from,
so ripples can follow the built-in keyboard only while an external (USB/Bluetooth) keyboard
leaves the lighting alone. Software-injected keys carry no device and never match.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import queue
import threading
import time
from dataclasses import dataclass

WM_INPUT, RID_INPUT, RIDI_DEVICENAME, RIM_TYPEKEYBOARD = 0x00FF, 0x10000003, 0x20000007, 1
RIDEV_INPUTSINK, RI_KEY_BREAK, RI_KEY_E0 = 0x100, 1, 2
HWND_MESSAGE = -3
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD), ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", wt.USHORT), ("Flags", wt.USHORT), ("Reserved", wt.USHORT),
                ("VKey", wt.USHORT), ("Message", wt.UINT), ("ExtraInformation", wt.ULONG)]


class RAWINPUT(ctypes.Structure):
    _fields_ = [("header", RAWINPUTHEADER), ("keyboard", RAWKEYBOARD), ("_pad", ctypes.c_byte * 16)]


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT), ("dwFlags", wt.DWORD), ("hwndTarget", wt.HWND)]


class RAWINPUTDEVICELIST(ctypes.Structure):
    _fields_ = [("hDevice", wt.HANDLE), ("dwType", wt.DWORD)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    u.DefWindowProcW.restype = LRESULT
    u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
    u.CreateWindowExW.restype = wt.HWND
    u.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT), wt.UINT]
    u.GetRawInputDeviceInfoW.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT)]
    u.GetRawInputDeviceList.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.UINT), wt.UINT]
    u.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
    return u


def device_name(handle) -> str:
    u = _user32()
    size = wt.UINT(0)
    u.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, None, ctypes.byref(size))
    buf = ctypes.create_unicode_buffer(size.value + 1)
    u.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, buf, ctypes.byref(size))
    return buf.value


def list_keyboards() -> list[str]:
    """Raw Input device paths of all keyboards (useful to configure trigger_keyboards)."""
    u = _user32()
    count = wt.UINT(0)
    u.GetRawInputDeviceList(None, ctypes.byref(count), ctypes.sizeof(RAWINPUTDEVICELIST))
    devices = (RAWINPUTDEVICELIST * count.value)()
    u.GetRawInputDeviceList(devices, ctypes.byref(count), ctypes.sizeof(RAWINPUTDEVICELIST))
    return [device_name(d.hDevice) for d in devices if d.dwType == RIM_TYPEKEYBOARD]


@dataclass(frozen=True)
class KeyEvent:
    key: tuple[int, bool]     # (scan code, extended)
    time: float               # time.perf_counter() at arrival
    triggers: bool            # came from one of the trigger keyboards


class KeyboardListener:
    """Background thread that puts a KeyEvent on `events` for every fresh key-down
    (auto-repeat is ignored)."""

    def __init__(self, trigger_keyboards: list[str] | tuple[str, ...]):
        self.events: "queue.Queue[KeyEvent]" = queue.Queue()
        self._patterns = [p.upper() for p in trigger_keyboards]
        self._held: set = set()
        self._is_trigger: dict = {}
        self._ready = threading.Event()
        self._error: Exception | None = None

    def _matches(self, handle) -> bool:
        if handle not in self._is_trigger:
            if "*" in self._patterns:
                self._is_trigger[handle] = bool(handle)
            else:
                name = device_name(handle).upper() if handle else ""
                self._is_trigger[handle] = bool(name) and any(p in name for p in self._patterns)
        return self._is_trigger[handle]

    def start(self) -> "KeyboardListener":
        threading.Thread(target=self._run, name="raw-input", daemon=True).start()
        self._ready.wait(5)
        if self._error:
            raise self._error
        return self

    def _run(self) -> None:
        u = _user32()

        @WNDPROC
        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_INPUT:
                ri = RAWINPUT()
                size = wt.UINT(ctypes.sizeof(ri))
                got = u.GetRawInputData(lparam, RID_INPUT, ctypes.byref(ri), ctypes.byref(size),
                                        ctypes.sizeof(RAWINPUTHEADER))
                if got not in (0, 0xFFFFFFFF) and ri.header.dwType == RIM_TYPEKEYBOARD:
                    kbd = ri.keyboard
                    key = (kbd.MakeCode, bool(kbd.Flags & RI_KEY_E0))
                    held = (ri.header.hDevice, key)
                    if kbd.Flags & RI_KEY_BREAK:
                        self._held.discard(held)
                    elif held not in self._held:
                        self._held.add(held)
                        self.events.put(KeyEvent(key, time.perf_counter(), self._matches(ri.header.hDevice)))
            return u.DefWindowProcW(hwnd, msg, wparam, lparam)

        try:
            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.GetModuleHandleW.restype = wt.HMODULE
            hinst = kernel32.GetModuleHandleW(None)
            wc = WNDCLASSW(lpfnWndProc=wndproc, hInstance=hinst, lpszClassName="KeyRippleRawInput")
            u.RegisterClassW(ctypes.byref(wc))
            hwnd = u.CreateWindowExW(0, "KeyRippleRawInput", "", 0, 0, 0, 0, 0,
                                     wt.HWND(HWND_MESSAGE), None, hinst, None)
            rid = RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK, hwnd)   # generic desktop / keyboard
            if not hwnd or not u.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid)):
                raise OSError(f"Raw Input registration failed (error {ctypes.get_last_error()})")
        except Exception as e:  # surfaced to start()
            self._error = e
            self._ready.set()
            return
        self._ready.set()
        msg = wt.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))
