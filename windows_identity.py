"""Set explicit Shell metadata on the actual Tk top-level window."""
import ctypes as C
from ctypes import wintypes as W
import uuid
import sys
import subprocess

APP_ID = "Liaowen.LittleFocus.Desktop"


class GUID(C.Structure):
    _fields_ = [("data", C.c_ubyte * 16)]

    @classmethod
    def parse(cls, value):
        return cls.from_buffer_copy(uuid.UUID(value).bytes_le)


class KEY(C.Structure):
    _fields_ = [("fmtid", GUID), ("pid", W.DWORD)]


class VALUE(C.Structure):
    _fields_ = [("vt", W.WORD), ("reserved", W.WORD * 3),
                ("value", C.c_void_p), ("extra", C.c_void_p)]


def configure(root, base):
    shell = C.WinDLL("shell32")
    user = C.WinDLL("user32")
    user.GetAncestor.argtypes = [W.HWND, W.UINT]
    user.GetAncestor.restype = W.HWND
    root.update_idletasks()
    hwnd = user.GetAncestor(root.winfo_id(), 2)
    iid = GUID.parse("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99")
    store = C.c_void_p()
    shell.SHGetPropertyStoreForWindow.argtypes = [W.HWND, C.POINTER(GUID), C.POINTER(C.c_void_p)]
    shell.SHGetPropertyStoreForWindow.restype = C.c_long
    result = shell.SHGetPropertyStoreForWindow(hwnd, C.byref(iid), C.byref(store))
    if result < 0:
        raise OSError(f"Window property store: {result:#x}")
    vtable = C.cast(store, C.POINTER(C.POINTER(C.c_void_p))).contents
    set_value = C.WINFUNCTYPE(C.c_long, C.c_void_p, C.POINTER(KEY), C.POINTER(VALUE))(vtable[6])
    get_value = C.WINFUNCTYPE(C.c_long, C.c_void_p, C.POINTER(KEY), C.POINTER(VALUE))(vtable[5])
    release = C.WINFUNCTYPE(W.ULONG, C.c_void_p)(vtable[2])
    fmtid = GUID.parse("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3")
    frozen = getattr(sys, "frozen", False)
    args = [sys.executable] if frozen else [sys.executable, str(base / "pomodoro.pyw")]
    icon = sys.executable if frozen else base / "timer-green.ico"
    values = {2: subprocess.list2cmdline(args), 3: f"{icon},0", 4: "小番茄", 5: APP_ID}
    try:
        for pid, text in values.items():
            key = KEY(fmtid, pid)
            buffer = C.create_unicode_buffer(text)
            value = VALUE(31, (W.WORD * 3)(), C.cast(buffer, C.c_void_p), None)
            result = set_value(store, C.byref(key), C.byref(value))
            if result < 0:
                raise OSError(f"Taskbar property {pid}: {result:#x}")
            actual = VALUE()
            result = get_value(store, C.byref(key), C.byref(actual))
            try:
                if result < 0 or actual.vt != 31 or C.wstring_at(actual.value) != text:
                    raise OSError(f"Taskbar property {pid} could not be verified")
            finally:
                C.windll.ole32.PropVariantClear(C.byref(actual))
    finally:
        release(store)

    def clear(event):
        if event.widget is not root:
            return
        pointer = C.c_void_p()
        if shell.SHGetPropertyStoreForWindow(hwnd, C.byref(iid), C.byref(pointer)) >= 0:
            try:
                for pid in values:
                    key = KEY(fmtid, pid)
                    set_value(pointer, C.byref(key), C.byref(VALUE()))
            finally:
                release(pointer)

    root.bind("<Destroy>", clear, add="+")
