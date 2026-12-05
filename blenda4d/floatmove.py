# SPDX-License-Identifier: GPL-3.0-or-later
"""A floating panel moved and docked again by its own handle (Joseph, 5 December 2026: "One ≡ handle does everything:
float, move and re-dock by dragging onto an edge").

Drag a floating window's ≡ (or its ⠿) and the window follows the pointer. Over the main window, near the viewport's
edge or on a manager's tab row, the same light band as for a docked panel shows where it would go; let go there and it
docks there. Let go anywhere else and it stays where you put it.

Blender has no call that moves a window, so on macOS the window is moved through Cocoa (its NSWindow's frame origin).
Elsewhere the window stays put while you drag (its title bar still moves it) and a drop on an edge still docks it.

Coordinates: a Blender window's x, y, width and height are on the screen's scale (points on macOS), while its areas
and the pointer (event.mouse_x) are in its own pixels, two to a point on a Retina display. ratio() is that factor for a
window: screen = window origin + pointer / ratio."""
import ctypes
import ctypes.util
import sys

import bpy

_drag = {}                   # name, win, origin (x, y: where this module last put the window), start (screen x, y), ns


def ratio(win):
    """A window's pixels per screen unit (2 on a Retina display, else 1), from Blender's own numbers."""
    try:
        ext = max(a.x + a.width for a in win.screen.areas)
        return max(1.0, round(ext / max(1, win.width) * 2) / 2)
    except (ValueError, AttributeError, ReferenceError):
        return 1.0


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


def _pointer():
    """Where the pointer really is on the screen (points, Cocoa's bottom-left origin), or None. A real drag reads this
    rather than the event's window-relative position: while the window moves, events queued before a move still give
    the pointer relative to where the window was, so the window would lag or run off. Simulated events (the tests)
    don't move the real pointer, so they use the event."""
    if getattr(bpy.app, "use_event_simulate", False) or _lib() is None:
        return None
    try:
        p = _send(_lib().objc_getClass(b"NSEvent"), "mouseLocation", _Point)
        return p.x, p.y
    except (OSError, AttributeError, TypeError, ValueError):
        return None


def _put(ns, x, y):
    nw, k = ns
    _send(nw, "setFrameOrigin:", None, (_Point,), _Point(x / k, y / k))


def _screens():
    """The displays' visible frames (points, Cocoa's bottom-left origin): [(x, y, w, h)]."""
    lib = _lib()
    out = []
    try:
        arr = _send(lib.objc_getClass(b"NSScreen"), "screens")
        for i in range(_send(arr, "count", ctypes.c_ulong)):
            f = _send(_send(arr, "objectAtIndex:", ctypes.c_void_p, (ctypes.c_ulong,), i), "visibleFrame", _Rect)
            out.append((f.origin.x, f.origin.y, f.size.x, f.size.y))
    except (OSError, AttributeError, TypeError, ValueError):
        pass
    return out


def place(win, left, top, width, height, content=False):
    """Put a window's top-left corner at screen point (left, top) with its content about width x height (Blender's
    window units), on the display that point is on and kept inside it (Joseph's film: a floated panel opens where it
    was let go, never on another display). content: (left, top) is where the content's top-left goes (Undock: the panel
lies exactly where it was docked), else the title bar's. macOS only; elsewhere Blender places it."""
    ns = _ns_window(win)
    if ns is None:
        return False
    nw, k = ns
    x, y = left / k, top / k
    screens = _screens()
    if screens:
        def dist(s):
            sx, sy, sw, sh = s
            return max(sx - x, 0, x - sx - sw) + max(sy - y, 0, y - sy - sh)
        sx, sy, sw, sh = min(screens, key=dist)            # the display the point is on (or nearest to it)
    else:
        sx, sy, sw, sh = x - 1e5, y - 1e5, 2e5, 2e5
    try:
        frame = _send(nw, "frame", _Rect)
        content = _send(_send(nw, "contentView"), "frame", _Rect)
        bar = frame.size.y - content.size.y                # the title bar
        w = max(240.0, min(width / k, sw))
        h = max(160.0, min(height / k, sh - bar))
        _send(nw, "setContentSize:", None, (_Point,), _Point(w, h))
        left_pt = min(max(x, sx), sx + sw - w)
        top_pt = max(min(y + (bar if content else 0), sy + sh), sy + h + bar)
        _send(nw, "setFrameTopLeftPoint:", None, (_Point,), _Point(left_pt, top_pt))
        return True
    except (OSError, TypeError, ValueError):
        return False


# --- the drag -----------------------------------------------------------------------------------------------------
def begin(win, name, mx, my):
    _drag.clear()
    r = ratio(win)
    ns = _ns_window(win)
    real = _pointer() if ns is not None else None
    start = real if real is not None else (win.x + mx / r, win.y + my / r)
    _drag.update(name=name, win=win, r=r, origin=(win.x, win.y), start=start, ns=ns, real=real is not None, hit=None)
    win.cursor_modal_set("HAND")


def to(mx, my):
    """The pointer moved (mx, my: in the floating window as it was when the event came): the window follows, and over
    the main window the band shows where it would dock. Where it would dock, or None."""
    from . import dock, floating
    if not _drag:
        return None
    win, name = _drag["win"], _drag["name"]
    ox, oy = _drag["origin"]
    r = _drag["r"]
    real = _pointer() if _drag.get("real") else None
    sx, sy = real if real is not None else (ox + mx / r, oy + my / r)      # the pointer on the screen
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
            rm = ratio(main)
            hit = dock.drag_to(main, int(lx * rm), int(ly * rm))      # in the main window's pixels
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
