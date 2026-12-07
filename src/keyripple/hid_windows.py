"""Minimal Windows HID transport (feature reports) using only ctypes.

DLLs are loaded lazily so the rest of the package stays importable on any OS.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from functools import lru_cache

DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
GENERIC_READ_WRITE = 0xC0000000
FILE_SHARE_READ_WRITE = 0x03
OPEN_EXISTING = 3
INVALID_HANDLE = wt.HANDLE(-1).value


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wt.DWORD),
                ("Reserved", ctypes.c_size_t)]


@lru_cache(maxsize=1)
def _dlls():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    hid = ctypes.WinDLL("hid")
    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    k32.CreateFileW.restype = wt.HANDLE
    k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
    k32.CloseHandle.argtypes = [wt.HANDLE]
    hid.HidD_SetFeature.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
    hid.HidD_GetFeature.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
    hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
    setupapi.SetupDiGetClassDevsW.restype = wt.HANDLE
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD,
                                                     ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [wt.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                          ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD),
                                                          ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wt.HANDLE]
    return k32, hid, setupapi


def find_hid_paths(vid: int, pid: int) -> list[str]:
    """Device interface paths of all present HID collections with the given VID/PID."""
    _, hid, setupapi = _dlls()
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    info = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if info in (None, INVALID_HANDLE):
        return []
    needle = f"vid_{vid:04x}&pid_{pid:04x}"
    paths = []
    try:
        index = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA(cbSize=ctypes.sizeof(SP_DEVICE_INTERFACE_DATA))
            if not setupapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), index, ctypes.byref(iface)):
                break
            index += 1
            size = wt.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(iface), None, 0, ctypes.byref(size), None)
            buf = ctypes.create_string_buffer(size.value)
            # cbSize of SP_DEVICE_INTERFACE_DETAIL_DATA_W: 8 on 64-bit, 6 on 32-bit
            ctypes.c_uint32.from_buffer(buf).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(iface), buf, size, None, None):
                path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
                if needle in path.lower():
                    paths.append(path)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(info)
    return paths


class HidDevice:
    """A HID collection opened for feature-report I/O."""

    def __init__(self, path: str, report_length: int):
        k32, _, _ = _dlls()
        self.path = path
        self.report_length = report_length
        handle = k32.CreateFileW(path, GENERIC_READ_WRITE, FILE_SHARE_READ_WRITE, None, OPEN_EXISTING, 0, None)
        if handle in (None, INVALID_HANDLE):
            handle = k32.CreateFileW(path, 0, FILE_SHARE_READ_WRITE, None, OPEN_EXISTING, 0, None)
        if handle in (None, INVALID_HANDLE):
            raise OSError(f"cannot open HID device {path} (error {ctypes.get_last_error()})")
        self._handle = handle
        self._out = (ctypes.c_ubyte * report_length)()
        self._in = (ctypes.c_ubyte * report_length)()

    def set_feature(self, data: bytes | list[int]) -> None:
        _, hid, _ = _dlls()
        ctypes.memset(self._out, 0, self.report_length)
        for i, b in enumerate(data):
            self._out[i] = b
        if not hid.HidD_SetFeature(self._handle, self._out, self.report_length):
            raise OSError(f"HidD_SetFeature failed (error {ctypes.get_last_error()})")

    def get_feature(self, report_id: int) -> bytes:
        _, hid, _ = _dlls()
        ctypes.memset(self._in, 0, self.report_length)
        self._in[0] = report_id
        if not hid.HidD_GetFeature(self._handle, self._in, self.report_length):
            raise OSError(f"HidD_GetFeature failed (error {ctypes.get_last_error()})")
        return bytes(self._in)

    def close(self) -> None:
        if self._handle:
            _dlls()[0].CloseHandle(self._handle)
            self._handle = None
