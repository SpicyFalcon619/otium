"""Sign-ins and keys, locked with Windows' own protection (DPAPI).

Only programs that run as you, on this PC, can open what is locked here. Another account cannot, and neither can somebody who copies the
file. It is no protection from a program you run yourself; nothing on a PC is. Where there is no DPAPI (Linux), things stay readable.
"""
from __future__ import annotations

import base64
import os

MARK = "locked:"
OPEN: dict = {}                     # what was opened stays open while the app runs: the settings are read many times a second
SALT = b"Otium"                     # so that what another program locked is never taken for one of these


def _dpapi(name, data):
    """CryptProtectData or CryptUnprotectData: bytes in, bytes out. None when Windows says no."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]
    blob = lambda b: Blob(len(b), ctypes.cast(ctypes.create_string_buffer(b, len(b)), ctypes.POINTER(ctypes.c_char)))        # noqa: E731
    source, salt, out = blob(data), blob(SALT), Blob()
    fn = getattr(ctypes.WinDLL("crypt32", use_last_error=True), name)
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(source), None, ctypes.byref(salt), None, None, 1, ctypes.byref(out)):          # 1: never ask anything on the screen
        return None
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(out.data)


def lock(text: str) -> str:
    """The text, locked. As it is when Windows cannot lock it: a sign-in that works is better than none."""
    if text.startswith(MARK):
        return text
    shut = _dpapi("CryptProtectData", text.encode("utf-8"))
    if shut is None:
        return text
    out = MARK + base64.b64encode(shut).decode("ascii")
    OPEN[out] = text
    return out


def unlock(text):
    """What was locked, or None when it was locked on another PC or by somebody else. Anything that was never locked comes back as it is."""
    if not isinstance(text, str) or not text.startswith(MARK):
        return text
    if text not in OPEN:
        try:
            was = _dpapi("CryptUnprotectData", base64.b64decode(text[len(MARK):], validate=True))
            OPEN[text] = None if was is None else was.decode("utf-8")
        except ValueError:
            OPEN[text] = None
    return OPEN[text]
