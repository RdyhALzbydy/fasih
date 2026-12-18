"""2.23: RHVoice's label maker reads its arguments and RHVOICE_* variables as narrow (code-page) strings on Windows, so a
path with letters outside the code page (an Arabic user name: C:\\Users\\رياض) reached it as question marks and the
labelling failed. short() gives such a path in Windows' 8.3 form, which is plain ASCII; where 8.3 names are switched
off, or elsewhere than Windows, the path is returned unchanged."""
import os


def short(p):
    if os.name != "nt" or not p or p.isascii():
        return p
    import ctypes
    from ctypes import wintypes
    f = ctypes.WinDLL("kernel32", use_last_error=True).GetShortPathNameW
    f.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
    f.restype = wintypes.DWORD
    # the longest existing part is shortened, and what does not exist yet (an output folder) is added back
    head, tail = os.path.abspath(p), []
    while head and not os.path.exists(head):
        head, t = os.path.split(head)
        if not t:
            break
        tail.insert(0, t)
    buf = ctypes.create_unicode_buffer(32768)
    n = f(head, buf, len(buf))
    if not n or n >= len(buf):
        return p
    return os.path.join(buf.value, *tail)
