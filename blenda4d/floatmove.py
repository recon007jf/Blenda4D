# SPDX-License-Identifier: GPL-3.0-or-later
"""A floating panel moved and docked again by its own handle (Joseph, 5 December 2026: "One ≡ handle does everything:
float, move and re-dock by dragging onto an edge").

Drag a floating window's ≡ (or its ⠿) and the window follows the pointer. Over the main window, near the viewport's
edge or on a manager's tab row, the same light band as for a docked panel shows where it would go; let go there and it
docks there. Let go anywhere else and it stays where you put it.

Blender has no call that moves a window, so on macOS the window is moved through Cocoa (its NSWindow's frame origin).
Elsewhere the window stays put while you drag (its title bar still moves it) and a drop on an edge still docks it.

Coordinates: a Blender window's x, y is its bottom-left corner on the screen, in the units of the pointer's
window-relative position (event.mouse_x), so screen = window origin + pointer, the same on every window."""
import ctypes
import ctypes.util
import sys

import bpy

_drag = {}                   # name, win, origin (x, y: where this module last put the window), start (screen x, y), ns


# --- macOS: the window's NSWindow -------------------------------------------------------------------------------------
class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class _Rect(ctypes.Structure):
    _fields_ = [("origin", _Point), ("size", _Point)]


_objc = {}


def _lib():
    if sys.platform != "darwin":
        return None
    if "lib" not in _objc:
        try:
            lib = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
            ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AppKit.framework/AppKit")
            lib.objc_getClass.restype = ctypes.c_void_p
            lib.objc_getClass.argtypes = [ctypes.c_char_p]
            lib.sel_registerName.restype = ctypes.c_void_p
            lib.sel_registerName.argtypes = [ctypes.c_char_p]
            _objc["lib"] = lib
        except (OSError, AttributeError, TypeError):
            _objc["lib"] = None
    return _objc["lib"]


def _send(obj, sel, restype=ctypes.c_void_p, argtypes=(), *args):
    lib = _lib()
    name = "objc_msgSend"
    if restype is _Rect and getattr(sys, "platform", "") == "darwin" and __import__("platform").machine() == "x86_64":
        name = "objc_msgSend_stret"                        # Intel Macs return a rect through memory
    fn = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)((name, lib))
    return fn(obj, lib.sel_registerName(sel.encode()), *args)


def _ns_window(win):
    """The NSWindow showing this Blender window: the visible one whose content has its size and whose corner is where
    Blender says (in points, or in pixels on a Retina screen)."""
    lib = _lib()
    if lib is None:
        return None
    try:
        app = _send(lib.objc_getClass(b"NSApplication"), "sharedApplication")
        arr = _send(app, "windows")
        best, near = None, None
        for i in range(_send(arr, "count", ctypes.c_ulong)):
            nw = _send(arr, "objectAtIndex:", ctypes.c_void_p, (ctypes.c_ulong,), i)
            if not _send(nw, "isVisible", ctypes.c_bool):
                continue
            f = _send(nw, "frame", _Rect)
            content = _send(_send(nw, "contentView"), "frame", _Rect)
            sc = _send(nw, "backingScaleFactor", ctypes.c_double) or 1.0
            for k in (1.0, sc):
                if abs(content.size.x * k - win.width) <= 2 and abs(content.size.y * k - win.height) <= 2:
                    d = abs(f.origin.x * k - win.x) + abs(f.origin.y * k - win.y)
                    if near is None or d < near:
                        best, near = (nw, k), d
        return best
    except (OSError, AttributeError, TypeError, ValueError):
        return None


def _put(ns, x, y):
    nw, k = ns
    _send(nw, "setFrameOrigin:", None, (_Point,), _Point(x / k, y / k))


# --- the drag -----------------------------------------------------------------------------------------------------
def begin(win, name, mx, my):
    _drag.clear()
    _drag.update(name=name, win=win, origin=(win.x, win.y), start=(win.x + mx, win.y + my), ns=_ns_window(win), hit=None)
    win.cursor_modal_set("HAND")


def to(mx, my):
    """The pointer moved (mx, my: in the floating window as it was when the event came): the window follows, and over
    the main window the band shows where it would dock. Where it would dock, or None."""
    from . import dock, floating
    if not _drag:
        return None
    win, name = _drag["win"], _drag["name"]
    ox, oy = _drag["origin"]
    sx, sy = ox + mx, oy + my                              # the pointer on the screen
    if _drag["ns"] is not None:
        x0, y0 = _drag["start"]
        base = _drag.setdefault("base", (ox, oy))
        nx, ny = base[0] + sx - x0, base[1] + sy - y0
        try:
            _put(_drag["ns"], nx, ny)
            _drag["origin"] = (nx, ny)
        except (OSError, TypeError, ValueError):
            _drag["ns"] = None
    main = floating.main_window()
    hit = None
    if main is not None:
        lx, ly = sx - main.x, sy - main.y
        if 0 <= lx < main.width and 0 <= ly < main.height:
            if not dock._drag:
                dock.drag_begin(main, name)
            hit = dock.drag_to(main, lx, ly)
        elif dock._drag:
            dock.drag_end(main)
    _drag["hit"] = hit
    return hit


def end():
    """Let go: on a band, it docks there (its window closes); anywhere else it stays where it is now."""
    from . import dock, floating
    name, hit = _drag.get("name"), _drag.get("hit")
    win = _drag.get("win")
    _drag.clear()
    try:
        win.cursor_modal_restore()
    except (ReferenceError, AttributeError):
        pass
    main = floating.main_window()
    if main is not None and dock._drag:
        name2, hit = dock.drag_end(main)
    if main is None or not hit:
        return False
    if name in floating.PAGES:                             # a page of the Attribute Manager: home as its tab
        floating.dock(name)
        return True
    floating.close(name)

    def later(tries=[0]):
        from . import build
        m = floating.main_window()
        if m is None:
            return None
        if (build.busy() or floating.window_of(name) is not None) and tries[0] < 100:
            tries[0] += 1
            return 0.05
        dock.drop(m, name, hit)
        return None
    bpy.app.timers.register(later, first_interval=0.1)
    return True


def cancel():
    from . import dock, floating
    win = _drag.get("win")
    _drag.clear()
    try:
        win.cursor_modal_restore()
    except (ReferenceError, AttributeError):
        pass
    main = floating.main_window()
    if main is not None and dock._drag:
        dock.drag_end(main)


def moving():
    return bool(_drag)
