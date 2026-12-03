# UI run of the viewport's Move, Zoom and Rotate icons (bars.BLENDA4D_OT_view_nav): press on each icon and drag; the view
# must pan, zoom or orbit. B4D_STYLE=MODERN runs it in the Modern style (its header icons must sit in the same slots).
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 \
#       --python tools/tests/view_nav_ui.py
# Prints "B4D NAV ok ..." per check and "B4D NAV FAIL ..." for every check that does not hold; "B4D NAV slots" gives the row and
# the window pixels of the three slots (nav_full.png is the window).
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, OUT = ns["PLAN"], ns["shot"], ns["OUT"]
STYLE = os.environ.get("B4D_STYLE", "CLASSIC")
_k = {}


def win():
    return bpy.context.window_manager.windows[0]


def check(name, ok):
    print("B4D NAV", "ok" if ok else "FAIL", STYLE, name, flush=True)


def view():
    from blenda4d import build
    return build.biggest_view(win().screen)


def row():
    """The viewport's icon row (the tool header; the header holds the tabs)."""
    a = view()
    return max((r for r in a.regions if r.type in {"TOOL_HEADER", "HEADER"} and r.height > 1),
               key=lambda r: (r.type == "TOOL_HEADER", r.width))


def slot(k):
    r, pr = row(), bpy.context.preferences.system
    unit, pad = 20 * pr.ui_scale * pr.pixel_size, 8 * pr.ui_scale * pr.pixel_size
    return int(r.x + r.width - pad - (k + 0.5) * unit), int(r.y + r.height // 2)


def state():
    r3d = view().spaces.active.region_3d
    return tuple(r3d.view_location), tuple(r3d.view_rotation), r3d.view_distance


def drag(k):
    def go():
        x, y = slot(k)
        w = win()
        _k["before"] = state()
        w.event_simulate("MOUSEMOVE", "NOTHING", x=x, y=y)
        w.event_simulate("LEFTMOUSE", "PRESS", x=x, y=y)
        for i in range(1, 9):
            w.event_simulate("MOUSEMOVE", "NOTHING", x=x + 10 * i, y=y - 6 * i)
        w.event_simulate("LEFTMOUSE", "RELEASE", x=x + 80, y=y - 48)
    return go


def changed(what):
    def go():
        b, a = _k["before"], state()
        moved = {"PAN": b[0] != a[0], "ORBIT": b[1] != a[1], "ZOOM": abs(b[2] - a[2]) > 1e-4}
        check(what + " drag changes the view that way", moved[what])
        others = [k for k, v in moved.items() if v and k != what and not (what == "ORBIT" and k == "PAN")]
        check(what + " drag changes nothing else", not others)
    return go


def mark():
    """The header's right end, with a mark under each slot."""
    with bpy.context.temp_override(window=win()):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)
    _shot("nav_full")
    r = row()
    print("B4D NAV slots", STYLE, r.type, r.x, r.y, r.width, r.height, win().height, [slot(k) for k in (3, 2, 1)], flush=True)


def style():
    from blenda4d import style as st
    st.choose(STYLE)


W = [lambda: None] * 8
PLAN += [style] + W + [mark]
for k, what in ((3, "PAN"), (2, "ZOOM"), (1, "ORBIT")):
    PLAN += [drag(k)] + W[:4] + [changed(what)]
PLAN += [lambda: open(os.path.join(OUT, "nav_done.txt"), "w").write("ok"), lambda: bpy.ops.wm.quit_blender()]
